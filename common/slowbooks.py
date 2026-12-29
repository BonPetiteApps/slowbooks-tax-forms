"""Reads SlowBooks Pro's API with a token. GET requests only: nothing here can
change your books.

The token is asked for at a hidden prompt, used, and never written anywhere. It is
sent only to the URL you give: redirects and proxies are not followed, and
plain http is refused unless the URL is on this computer.
"""
import getpass
import ipaddress
import json
import re
import socket
import sys
import urllib.error
import urllib.request
from decimal import Decimal
from urllib.parse import urlencode, urlsplit

WHICH_COMPANY = """

Add --company with the company's file name, not the name you see on its pages. To find it, open that
company in SlowBooks and go to Settings > Users and security > API Tokens. It's in the sentence ABOVE
the table of tokens, after "X-SlowBooks-Company:". For example: --company maple_street.db
Make the token on that same page: it works only for that company."""
TIMEOUT = 60


def source_options(ap) -> None:
    """The options every form has for reading SlowBooks."""
    ap.add_argument("--from", dest="address", metavar="URL", help="read the figures from the SlowBooks at this URL: what "
                    "your browser shows, up to and including the port, like http://localhost:3001")
    ap.add_argument("--company", metavar="NAME.db", help="only when that SlowBooks holds several companies: which one, "
                    "as its Settings > API Tokens shows it")


def base_address(given: str) -> str:
    """scheme://host:port of what was typed, once it is safe to send a token to."""
    u = urlsplit(given.strip() if "://" in given else "http://" + given.strip())
    try:
        port = u.port
    except ValueError:
        sys.exit(f"{given}: the port isn't a number")
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        sys.exit(f"{given}: give a URL like http://localhost:3001")
    if u.scheme == "http" and not _this_computer(u.hostname, port or 80):
        sys.exit(f"{given}: plain http would send the token and your figures across the network unencrypted. "
                 "Use the server's https address, or run this on the computer SlowBooks runs on")
    return f"{u.scheme}://{u.netloc}"


def _this_computer(host: str, port: int) -> bool:
    try:
        found = {a[4][0] for a in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)}
    except OSError:
        sys.exit(f"can't find a computer called {host}")
    return all(ipaddress.ip_address(a.split("%")[0]).is_loopback for a in found)


def ask_token() -> str:
    """From a hidden prompt, or from a pipe (a password manager's command line)."""
    token = getpass.getpass("API token (hidden, not saved): ") if sys.stdin.isatty() else sys.stdin.readline()
    token = token.strip()
    if not re.fullmatch(r"sbp_[A-Za-z0-9_-]+", token):
        sys.exit("that isn't a SlowBooks API token: they start with sbp_")
    return token


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class SlowBooks:
    def __init__(self, base: str, token: str, company_file: str | None = None):
        self.base = base
        self.asked: list[str] = []  # every address read, for the record
        self.served = None  # the company file that answered, when the server says
        self._headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        if company_file:
            self._headers["X-SlowBooks-Company"] = company_file
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect).open

    def get(self, path: str, **query):
        path = path + ("?" + urlencode(query) if query else "")
        self.asked.append(path)
        req = urllib.request.Request(self.base + path, headers=self._headers, method="GET")
        try:
            with self._open(req, timeout=TIMEOUT) as r:
                self.served = r.headers.get("X-SlowBooks-Company-Served") or self.served
                body = r.read()
        except urllib.error.HTTPError as e:
            sys.exit(f"SlowBooks refused {path} ({e.code}): {_reason(e)}")
        except OSError as e:
            sys.exit(f"can't reach SlowBooks at {self.base}: {getattr(e, 'reason', e)}")
        try:
            return json.loads(body, parse_float=Decimal)
        except ValueError:
            sys.exit(f"{self.base}{path} didn't answer with data: is that SlowBooks' URL?")


def _reason(e: urllib.error.HTTPError) -> str:
    if 300 <= e.code < 400:
        return "it points to another URL. Give that one with --from if you trust it"
    try:
        said = str(json.loads(e.read())["detail"])
    except Exception:
        said = "this token isn't allowed to read it" if e.code == 403 else e.reason
    if e.code == 421 or (e.code == 401 and "X-SlowBooks-Company" in said):
        return said + WHICH_COMPANY
    return said.rstrip(".") + ". The form's README says what kind of token it needs" if e.code == 403 else said
