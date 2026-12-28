"""Synthetic tests for bounded evidence contracts (F-025). Stdlib only."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
import evidence_contracts as ec  # noqa: E402


EXAMPLE_ROOT = str(Path(ROOT.anchor) / "example" / "repository")
EXAMPLE_STORE = str(Path(ROOT.anchor) / "example" / "evidence")


def make_request(root: str | Path = EXAMPLE_ROOT, store: str | Path = EXAMPLE_STORE) -> dict:
    return {
        "version": 1,
        "request_id": "human-edit-check",
        "project": "sample-project",
        "mode": "AUDIT",
        "target": {"kind": "local", "identity": str(root), "evidence_root": str(store)},
        "identities": dict.fromkeys(ec.IDENTITY_DOMAINS),
        "executor": "deterministic",
        "routing": {"direct_source_sufficient": False, "deterministic_unavailable_reason": None},
        "provenance_required": list(ec.PROVENANCE),
        "probes": [{"id": "identity", "type": "local.identity", "params": {}}],
        "constraints": {
            "timeout_seconds": 5,
            "max_output_bytes": 8192,
            "max_artifact_bytes": 1048576,
            "max_rows": 100,
            "source_mutation": False,
            "remote_mutation": False,
            "runtime_mutation": False,
            "database_mutation": False,
            "git_mutation": False,
            "worker_analysis": False,
        },
    }


def make_result() -> dict:
    return {
        "version": 1,
        "request_id": "human-edit-check",
        "status": "complete",
        "target_identity": EXAMPLE_ROOT,
        "observed_at": "2026-10-13T12:00:00Z",
        "identities": make_request()["identities"],
        "probes": [
            {
                "probe_id": "identity",
                "status": "complete",
                "observation_type": "identity",
                "value": None,
                "artifact_refs": ["identity"],
                "tool_identity": "git",
                "command_fingerprint": "a" * 64,
            }
        ],
        "artifacts": [
            {
                "id": "identity",
                "reference": str(Path(EXAMPLE_STORE) / "identity.json"),
                "sha256": "b" * 64,
                "bytes": 10,
            }
        ],
        "errors": [],
    }


class EvidenceTests(unittest.TestCase):
    def reject(self, kind: str, data: dict) -> None:
        with self.assertRaises(ValueError):
            ec.validate(kind, data)

    def test_request_result_and_registry_validate(self):
        ec.validate_pair(make_request(), make_result())
        read_only_req = make_request()
        read_only_req["mode"] = "READ_ONLY"
        ec.validate_pair(read_only_req, make_result())
        self.assertEqual(15, len(ec.catalog()))
        self.assertIn("READ_ONLY", ec.REQUEST_MODES)
        self.assertIn("READ_ONLY", ec.DEFAULT_MODES)
        self.assertIn("AUDIT", ec.DEFAULT_MODES)

        with tempfile.TemporaryDirectory() as td:
            reg = Path(td) / "registry.toml"
            lines = [
                'version = 1',
                'status = "ACTIVE"',
                'default_mode = "READ_ONLY"',
                '[policy]',
                'source_mutation = false',
                'remote_mutation = false',
                'runtime_mutation = false',
                'database_mutation = false',
                'git_mutation = false',
                'worker_analysis = false',
                'prefer_deterministic = true',
                'pointer_first = true',
            ]
            for probe in ec.DEFAULT_REGISTRY["probes"]:
                lines.extend([
                    '[[probes]]',
                    f'id = "{probe["id"]}"',
                    'preferred_executor = "deterministic"',
                    f'fallback_allowed = {str(probe["fallback_allowed"]).lower()}',
                    'mutates_source = false',
                    'remote_mutation = false',
                    'runtime_mutation = false',
                    'database_mutation = false',
                    'git_mutation = false',
                    f'implementation = "{probe["implementation"]}"',
                    'provenance = ["target_identity", "observed_at", "probe_identity", "command_or_tool", "artifact_hash", "cardinality"]',
                ])
            reg.write_text("\n".join(lines) + "\n", encoding="utf-8")
            self.assertEqual(15, len(ec.catalog(reg)))
            reg.write_text(reg.read_text(encoding="utf-8").replace('default_mode = "READ_ONLY"', 'default_mode = "WRITE"'), encoding="utf-8")
            with self.assertRaises(ValueError):
                ec.catalog(reg)

    def test_every_mutation_permission_is_forbidden(self):
        for field in (
            "source_mutation",
            "remote_mutation",
            "runtime_mutation",
            "database_mutation",
            "git_mutation",
            "worker_analysis",
        ):
            with self.subTest(field=field):
                data = make_request()
                data["constraints"][field] = True
                self.reject("evidence-request", data)

    def test_result_rejects_analysis_and_free_form_values(self):
        for field in ("analysis", "inference", "recommendation", "root_cause", "next_action", "functional_verdict", "risk"):
            for where in ("root", "probe", "artifact", "error"):
                with self.subTest(field=field, where=where):
                    data = make_result()
                    if where == "root":
                        data[field] = "conclusion"
                    elif where == "probe":
                        data["probes"][0][field] = "conclusion"
                    elif where == "artifact":
                        data["artifacts"][0][field] = "conclusion"
                    else:
                        data["status"] = "partial"
                        data["errors"] = [{"probe_id": "identity", "code": "DENIED", field: "conclusion"}]
                    self.reject("evidence-result", data)
        for value in ("Root cause is X", {"analysis": "X"}, ["recommendation: edit X"]):
            data = make_result()
            data["probes"][0]["value"] = value
            self.reject("evidence-result", data)

    def test_required_identities_cannot_be_omitted_or_conflated(self):
        for domain in make_request()["identities"]:
            data = make_request()
            del data["identities"][domain]
            self.reject("evidence-request", data)
        data = make_result()
        data["identities"]["runtime"] = {
            "domain": "local_head",
            "reference": "a" * 40,
            "observed_at": data["observed_at"],
            "freshness": "REVISION_BOUND",
        }
        self.reject("evidence-result", data)

    def test_provenance_hashes_and_time_required(self):
        data = make_result()
        data["observed_at"] = "yesterday"
        self.reject("evidence-result", data)
        data = make_result()
        data["artifacts"][0]["sha256"] = "unknown"
        self.reject("evidence-result", data)
        data = make_request()
        data["provenance_required"] = []
        self.reject("evidence-request", data)

    def test_coverage_unique_ids_artifact_pointers_and_bindings(self):
        for mutation in ("request", "target", "probe", "artifact", "duplicate", "complete"):
            data = make_result()
            if mutation == "request":
                data["request_id"] = "wrong"
            if mutation == "target":
                data["target_identity"] = "/other"
            if mutation == "probe":
                data["probes"][0]["probe_id"] = "other"
            if mutation == "artifact":
                data["probes"][0]["artifact_refs"] = ["missing"]
            if mutation == "duplicate":
                data["probes"] *= 2
            if mutation == "complete":
                data["errors"] = [{"probe_id": None, "code": "LIMIT"}]
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                ec.validate_pair(make_request(), data)

    def test_deterministic_first_and_closed_probe_params(self):
        data = make_request()
        data["executor"] = "fallback"
        self.reject("evidence-request", data)
        data = make_request()
        data["probes"][0] = {"id": "read", "type": "local.read", "params": {"path": "src/a"}}
        data["executor"] = "fallback"
        self.reject("evidence-request", data)
        data["routing"]["deterministic_unavailable_reason"] = "direct adapter unavailable"
        ec.validate("evidence-request", data)
        data["probes"][0]["params"]["command"] = "rm -rf /"
        self.reject("evidence-request", data)
        data = make_request()
        data["probes"][0]["type"] = "local.write"
        self.reject("evidence-request", data)

    def test_sql_dml_ddl_and_effectful_selects_fail_closed(self):
        forbidden = [
            "DELETE FROM x",
            "UPDATE x SET a=1",
            "CREATE TABLE x(a INT)",
            "DROP TABLE x",
            "SELECT 1; DELETE FROM x",
            "SELECT x INTO OUTFILE /tmp/x",
            "SELECT SLEEP(2)",
            "SELECT * FROM x FOR UPDATE",
            "SELECT 1 -- comment",
            "WITH x AS (DELETE FROM y) SELECT * FROM x",
        ]
        for query in forbidden:
            data = make_request()
            data["target"]["kind"] = "database"
            data["probes"] = [{"id": "sql", "type": "sql.select", "params": {"query": query, "connection_profile": "readonly"}}]
            with self.subTest(query=query):
                self.reject("evidence-request", data)
        data["probes"][0]["params"]["query"] = "SELECT COUNT(*) FROM inventory"
        ec.validate("evidence-request", data)
        with self.assertRaises(ValueError):
            ec.run_local(data)

    def test_contract_only_capabilities_do_not_execute(self):
        for typ, params in [
            ("test.run", {"profile": "approved"}),
            ("remote.read", {"path": "etc/file"}),
            ("dataset.count", {"artifact": "evidence"}),
        ]:
            data = make_request()
            data["probes"] = [{"id": "external", "type": typ, "params": params}]
            ec.validate("evidence-request", data)
            with self.subTest(typ=typ), self.assertRaises(ValueError):
                ec.run_local(data)

    def test_checkpoint_compact_and_required_domains(self):
        data = {
            "version": 1,
            "project": "sample-project",
            "status": "VERIFYING",
            "updated_at": "2026-10-13T12:00:00Z",
            "focus": "validate",
            "confirmed": [],
            "pending": [],
            "last_transition": "human edit",
            "do_not_repeat": [],
            "next_action": "review evidence",
            "identities": make_request()["identities"],
            "evidence_refs": [],
            "authority": "projects/sample-project/context.md",
        }
        ec.validate("resume-state", data)
        self.assertEqual(set(data["identities"]), set(ec.IDENTITY_DOMAINS))
        data["pending"] = ["x" * 512] * 16
        self.reject("resume-state", data)

    def test_local_e2e_observes_human_edit_without_source_mutation(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            repo = base / "source"
            repo.mkdir()

            def git(*args):
                return subprocess.check_output(
                    ["git", "-c", "gc.auto=0", "-c", "maintenance.auto=false", "-C", str(repo), *args],
                    stderr=subprocess.DEVNULL,
                )

            git("init")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.invalid")
            (repo / "source.txt").write_text("old\n", encoding="utf-8", newline="\n")
            git("add", "source.txt")
            git("commit", "-m", "baseline")
            (repo / "source.txt").write_text("human edit\n", encoding="utf-8", newline="\n")
            git("add", "source.txt")
            (repo / "source.txt").write_text("human edit\nunstaged\n", encoding="utf-8", newline="\n")
            (repo / "new.txt").write_text("untracked\n", encoding="utf-8", newline="\n")

            req = make_request(repo, base / "evidence")
            req["probes"] = [
                {"id": "identity", "type": "local.identity", "params": {}},
                {"id": "diff", "type": "local.diff", "params": {"layer": "worktree", "path": "source.txt"}},
                {"id": "read", "type": "local.read", "params": {"path": "source.txt", "start": 1, "end": 1}},
                {"id": "hash", "type": "local.hash", "params": {"path": "source.txt"}},
                {"id": "search", "type": "local.search", "params": {"path": "source.txt", "literal": "unstaged"}},
            ]
            before = {str(p.relative_to(repo)): p.read_bytes() for p in repo.rglob("*") if p.is_file()}
            res = ec.run_local(req)
            ec.validate_pair(req, res)
            after = {str(p.relative_to(repo)): p.read_bytes() for p in repo.rglob("*") if p.is_file()}
            self.assertEqual(before, after)
            self.assertIsNone(res["identities"]["origin"])
            self.assertIsNone(res["identities"]["runtime"])
            self.assertNotEqual(
                res["identities"]["local_index"]["reference"],
                res["identities"]["local_worktree"]["reference"],
            )
            self.assertIn(b"+unstaged", Path(res["artifacts"][1]["reference"]).read_bytes())
            self.assertEqual(b"human edit\n", Path(res["artifacts"][2]["reference"]).read_bytes())
            for artifact in res["artifacts"]:
                self.assertEqual(artifact["sha256"], ec.digest(Path(artifact["reference"]).read_bytes()))
            baseline = res["identities"]
            (repo / "new.txt").write_text("later edit\n", encoding="utf-8")
            self.assertNotEqual(
                baseline["local_worktree"]["reference"],
                ec.local_identity(repo, 1048576, 5)["local_worktree"]["reference"],
            )
            req["identities"] = baseline
            with self.assertRaises(ValueError):
                ec.run_local(req)

    def test_source_escape_symlinks_and_output_budget_rejected(self):
        for path in ("../secret", "/etc/passwd", ".git/config"):
            data = make_request()
            data["probes"] = [{"id": "read", "type": "local.read", "params": {"path": path}}]
            self.reject("evidence-request", data)
        with tempfile.TemporaryDirectory() as td:
            root = (Path(td) / "root").resolve()
            root.mkdir()
            try:
                (root / "link").symlink_to("/etc/passwd")
            except (OSError, NotImplementedError):
                pass
            else:
                with self.assertRaises(ValueError):
                    ec.source_path(root, "link")
        req = make_request()
        req["constraints"]["max_output_bytes"] = 1
        with self.assertRaises(ValueError):
            ec.validate_pair(req, make_result())


if __name__ == "__main__":
    unittest.main()
