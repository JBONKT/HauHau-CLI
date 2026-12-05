from __future__ import annotations

import http.server
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from hauhau.audit import Audit
from hauhau.config import Config
from hauhau.tools.web import _host_is_blocked, ascii_url, build


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/inner")
            self.end_headers()
            return
        body = b"SECRET-INNER-SERVICE" if self.path == "/inner" else b"<html><body>hello page</body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=bogus-codec" if self.path == "/inner" else "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass


class WebFetchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.server.server_port
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.thread.join(timeout=5)
        # Without this the listening socket outlives the class and every run ends
        # with "ResourceWarning: unclosed <socket.socket ... laddr=('127.0.0.1', n)>".
        cls.server.server_close()
        assert cls.server.socket.fileno() == -1, "the listener was left open"

    def setUp(self) -> None:
        from hauhau.tools.web import _PINNED

        self.addCleanup(_PINNED.clear)  # module-global pin, per test
        self.cfg = Config()
        self.audit = Audit(Path(tempfile.mkdtemp()) / "audit.jsonl", "test", enabled=False)
        self.tools = {t.name: t for t in build(self.cfg, self.audit)}
        self.fetch = self.tools["web_fetch"].run

    def test_a_swedish_query_becomes_an_ascii_url(self) -> None:
        url = ascii_url("https://html.duckduckgo.com/html/?q=hur+en+däckmaskin+monterar")
        url.encode("ascii")
        self.assertIn("d%C3%A4ckmaskin", url)

    def test_host_blocklist(self) -> None:
        blocked = (
            "127.0.0.1",
            "2130706433",
            "0x7f000001",
            "0",
            "localhost",
            "localhost.",
            "169.254.169.254",
            "10.0.0.5",
            "100.64.0.1",
            "224.0.0.1",
            "::1",
            "fe80::1",
            "",
            "nonexistent.invalid",
        )
        for host in blocked:
            self.assertTrue(_host_is_blocked(host), host)

        # A name only counts as public because it resolves to a public address, so
        # the answer is pinned here: the test used to need live DNS and failed on
        # an offline machine.
        real_getaddrinfo = socket.getaddrinfo

        def fake(host, *args, **kwargs):
            if host == "example.com":
                return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", 0))]
            return real_getaddrinfo(host, *args, **kwargs)

        with mock.patch("socket.getaddrinfo", fake):
            self.assertFalse(_host_is_blocked("example.com"))

    def test_loopback_refused_by_default(self) -> None:
        result = self.fetch({"url": f"http://127.0.0.1:{self.port}/"})
        self.assertFalse(result.ok)
        self.assertIn("NOT FETCHED", result.content)

    def test_decimal_loopback_literal_refused(self) -> None:
        result = self.fetch({"url": f"http://2130706433:{self.port}/"})
        self.assertFalse(result.ok)
        self.assertIn("NOT FETCHED", result.content)

    def test_the_opener_installs_the_guards(self) -> None:
        """The wiring, not only the handler.

        Deleting _NoRedirectToPrivate from build_opener left the suite green
        before: the handler was tested by hand, the opener was not.
        """
        from hauhau.tools.web import _opener

        # The opener itself is a transport: the host check lives in web_fetch.
        # What must not silently disappear is the handler that re-validates each
        # redirect hop and the connection classes that dial the pinned address.
        opener = _opener(False)
        kinds = {type(handler).__name__ for handler in opener.handlers}
        self.assertIn("_NoRedirectToPrivate", kinds)
        self.assertIn("_PinnedHTTPHandler", kinds)
        self.assertIn("_PinnedHTTPSHandler", kinds)

    def test_redirect_to_a_private_host_is_refused(self) -> None:
        import urllib.error

        from hauhau.tools.web import _NoRedirectToPrivate

        handler = _NoRedirectToPrivate(allow_loopback=False)
        with self.assertRaises(urllib.error.URLError):
            handler.redirect_request(None, None, 302, "Found", {}, f"http://127.0.0.1:{self.port}/inner")
        with self.assertRaises(urllib.error.URLError):
            handler.redirect_request(None, None, 302, "Found", {}, "file:///etc/passwd")

    def test_allow_loopback_fetches_and_survives_bogus_charset(self) -> None:
        self.cfg.tools.allow_loopback = True
        tools = {t.name: t for t in build(self.cfg, self.audit)}
        result = tools["web_fetch"].run({"url": f"http://127.0.0.1:{self.port}/inner"})
        self.assertTrue(result.ok, result.content)
        self.assertIn("SECRET-INNER-SERVICE", result.content)
        self.assertIn("untrusted data", result.content)

    def test_dns_rebinding_cannot_reach_loopback(self) -> None:
        """A name that answers public on the check and loopback on the connect.

        Checking the name and then letting http.client resolve it again left a
        window: the first answer passed the blocklist, the second dialled
        loopback. The fix resolves once and pins the socket to that address.
        """
        answers: list[str] = []
        real_getaddrinfo = socket.getaddrinfo

        def fake_getaddrinfo(host, *args, **kwargs):
            if host == "rebind.example":
                answers.append(host)
                address = "93.184.216.34" if len(answers) == 1 else "127.0.0.1"
                return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (address, 0))]
            return real_getaddrinfo(host, *args, **kwargs)

        dialled: list[tuple] = []

        def fake_connect(address, *args, **kwargs):
            dialled.append(address)
            raise ConnectionRefusedError("test: no network in a unit test")

        with mock.patch("socket.getaddrinfo", fake_getaddrinfo), mock.patch("socket.create_connection", fake_connect):
            result = self.fetch({"url": f"http://rebind.example:{self.port}/inner"})

        self.assertFalse(result.ok, result.content)
        self.assertEqual(len(answers), 1, "the host was resolved more than once")
        self.assertEqual(dialled[0][0], "93.184.216.34", "dialled the rebound address")

    def test_scheme_refused(self) -> None:
        result = self.fetch({"url": "file:///etc/passwd"})
        self.assertFalse(result.ok)


if __name__ == "__main__":
    unittest.main()
