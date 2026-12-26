"""Send private request bodies and credentials only to the configured endpoint."""
from ipaddress import ip_address
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def is_loopback(url):
    """Whether an address stays on this computer."""
    try:
        host = urlsplit(url).hostname or ""
        return host == "localhost" or ip_address(host).is_loopback
    except ValueError:
        return False


def open_direct(request, timeout):
    # The proxy of the system would get a request for this computer, with its body in clear text. Other addresses may need it.
    url = request if isinstance(request, str) else request.full_url
    send = build_opener(NoRedirect(), *([ProxyHandler({})] if is_loopback(url) else [])).open
    return send(request, timeout=timeout)
