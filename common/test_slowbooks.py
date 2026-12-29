"""taxform's own Python -m unittest"""
import http.server
import json
import threading
import unittest

import slowbooks


class Handler(http.server.BaseHTTPRequestHandler):
    seen = []

    def do_GET(self):
        self.seen.append((self.path, self.headers.get("Authorization")))
        code, body = {"/ok": (200, '{"a": 1.10}'), "/away": (302, ""), "/page": (200, "<html>"),
                      "/no": (403, "{}"), "/pack": (403, '{"detail": "The API token \\"x\\" is limited to the Read-only tax preparation pack."}'), "/gone": (401, '{"detail": "The API token was revoked."}'),
                      "/which": (401, '{"detail": "Name the company with the X-SlowBooks-Company header."}'),
                      "/other": (421, '{"detail": "This server does not serve that company."}'),
                      }[self.path.split("?")[0]]
        self.send_response(code)
        if code == 302:
            self.send_header("Location", "/ok")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *args):
        pass


class Reader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Handler.seen.clear()
        self.books = slowbooks.SlowBooks(self.base, "sbp_madeup")

    def test_sends_the_token_and_keeps_amounts_exact(self):
        self.assertEqual(json.dumps(self.books.get("/ok", year=2027), default=str), '{"a": "1.10"}')
        self.assertEqual(Handler.seen, [("/ok?year=2027", "Bearer sbp_madeup")])
        self.assertEqual(self.books.asked, ["/ok?year=2027"])

    def test_never_follows_a_redirect(self):
        with self.assertRaisesRegex(SystemExit, "another URL"):
            self.books.get("/away")
        self.assertEqual(len(Handler.seen), 1)

    def test_refusals_say_why(self):
        for path, why in (("/gone", "was revoked"), ("/no", "isn't allowed"), ("/pack", "limited to the Read-only.*README"), ("/page", "didn't answer with data")):
            with self.assertRaisesRegex(SystemExit, why):
                self.books.get(path)

    def test_which_company_says_where_to_look(self):
        for path in ("/which", "/other"):
            with self.assertRaisesRegex(SystemExit, "(?s)company.*--company.*ABOVE"):
                self.books.get(path)
        with self.assertRaises(SystemExit) as e:
            self.books.get("/gone")  # nothing to do with the company
        self.assertNotIn("--company", str(e.exception))

    def test_addresses(self):
        self.assertEqual(slowbooks.base_address("localhost:3001"), "http://localhost:3001")
        self.assertEqual(slowbooks.base_address("http://127.0.0.1:3001/#/payroll"), "http://127.0.0.1:3001")
        self.assertEqual(slowbooks.base_address("https://192.0.2.1"), "https://192.0.2.1")
        for bad in ("http://192.0.2.1:3001", "ftp://localhost", "http://me:pw@localhost", "http://localhost:x", ""):
            with self.assertRaises(SystemExit):
                slowbooks.base_address(bad)


if __name__ == "__main__":
    unittest.main()
