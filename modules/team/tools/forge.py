"""Authenticated GitHub and GitLab REST operations used by the team workflow."""

import json
import os
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

from team_common import Blocked, LOGIN, OID


def object_id(value):
    return type(value) is int and value > 0


def commit_id(value):
    return isinstance(value, str) and OID.fullmatch(value) is not None and bool(value.strip("0"))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


class Forge:
    def __init__(self, config):
        self.config = config
        self.github = config.provider == "github"
        if self.github:
            self.project = "/repos/" + quote(config.repository, safe="/")
        else:
            self.project = "/projects/" + quote(config.repository, safe="")
        self.requests = self.project + ("/pulls" if self.github else "/merge_requests")

    def api(self, endpoint, payload=None):
        token = os.environ.get(self.config.token_env)
        if not token or any(ord(char) < 33 or ord(char) > 126 for char in token):
            raise Blocked(f"Set {self.config.token_env} to a valid provider credential.")
        headers = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode()
        url = self.config.api_url.rstrip("/") + endpoint
        try:
            request = Request(url, data=data, headers=headers)
            with build_opener(NoRedirect).open(request, timeout=15) as response:
                limit = 2_000_000
                raw = response.read(limit + 1)
            if len(raw) > limit:
                raise Blocked("Provider response exceeded the size limit.")
            result = json.loads(raw)
        except (URLError, OSError, UnicodeError, json.JSONDecodeError) as exc:
            if payload is not None:
                raise Blocked("Draft creation could not be confirmed. Check the provider before retrying.") from exc
            raise Blocked("Provider access or response verification failed.") from exc
        if not isinstance(result, dict):
            raise Blocked("Provider returned an unexpected response.")
        return result

    def human_login(self, user):
        if not isinstance(user, dict) or not object_id(user.get("id")):
            raise Blocked("Provider identity is missing.")
        if self.github:
            login = user.get("login")
            active = user.get("type") == "User"
        else:
            login = user.get("username")
            active = (user.get("state") == "active" and user.get("bot") is not True
                      and user.get("locked") is not True)
        if not active or not isinstance(login, str) or not LOGIN.fullmatch(login):
            raise Blocked("An active provider user account is required.")
        return login

    def contributor(self):
        user = self.api("/user")
        login = self.human_login(user)
        project = self.api(self.project)
        path_key = "full_name" if self.github else "path_with_namespace"
        clone_key = "clone_url" if self.github else "http_url_to_repo"
        ssh_key = "ssh_url" if self.github else "ssh_url_to_repo"
        urls = (project.get(clone_key), project.get(ssh_key))
        if (not object_id(project.get("id")) or project.get(path_key) != self.config.repository
                or project.get("archived") is not False or project.get("disabled") is True
                or self.config.fetch_url not in urls or self.config.push_url not in urls):
            raise Blocked("The configured repository or Git URLs do not match the provider.")
        if self.github:
            permissions = project.get("permissions")
            allowed = isinstance(permissions, dict) and permissions.get("push") is True
            rights = next((name for name in ("admin", "maintain") if allowed and permissions.get(name) is True), "write")
        else:
            member = self.api(f"{self.project}/members/all/{user['id']}")
            level = member.get("access_level")
            allowed = (member.get("id") == user["id"] and type(level) is int and level >= 30
                       and member.get("state") == "active"
                       and member.get("membership_state", "active") == "active")
            rights = "owner" if allowed and level >= 50 else "maintainer" if allowed and level >= 40 else "developer"
        if not allowed:
            raise Blocked("Provider write access could not be verified.")
        # The role says what the account may do. A token can hold fewer rights, and the provider does not say so here.
        return {"login": login, "project_id": project["id"], "provider_role": rights,
                "role": "developer" if rights in ("write", "developer") else "maintainer"}

    def branch_head(self, branch):
        endpoint = "/branches/" if self.github else "/repository/branches/"
        result = self.api(self.project + endpoint + quote(branch, safe=""))
        commit = result.get("commit")
        sha = commit.get("sha" if self.github else "id") if isinstance(commit, dict) else None
        if result.get("name") != branch or not commit_id(sha):
            raise Blocked("The live branch commit could not be verified.")
        return sha

    def create_draft(self, source, title, body):
        target = self.config.target_branch
        if self.github:
            payload = {"head": source, "base": target, "title": title, "body": body, "draft": True}
        else:
            payload = {"source_branch": source, "target_branch": target,
                       "title": "Draft: " + title, "description": body}
        return self.api(self.requests, payload)

    def read_request(self, number):
        return self.api(f"{self.requests}/{number}")

    def review_comment(self, number, comment_id):
        if self.github:
            comment = self.api(f"{self.project}/issues/comments/{comment_id}")
            issue_url = self.config.api_url.rstrip("/") + f"{self.project}/issues/{number}"
            if comment.get("issue_url") != issue_url:
                raise Blocked("Approval comment belongs to another request.")
            author = comment.get("user")
        else:
            comment = self.api(f"{self.requests}/{number}/notes/{comment_id}")
            if comment.get("noteable_iid") != number or comment.get("system") is not False:
                raise Blocked("Approval note does not belong to this request.")
            author = comment.get("author")
        if comment.get("id") != comment_id:
            raise Blocked("Provider returned a different approval comment.")
        return self.human_login(author), comment.get("body")
