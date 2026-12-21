import http.client
import json
import threading
import time
import unittest
from unittest.mock import patch

import web


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        cls.port = server.server_port
        cls.addClassCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.shutdown)

    def request(self, method, path, data=None, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        conn.request(method, path, json.dumps(data), {"Content-Type": "application/json", **headers})
        response = conn.getresponse()
        return response.status, response.getheader("Content-Type"), response.read()

    def test_editor_uses_shared_catalog(self):
        status, kind, page = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", kind)
        self.assertIn(json.dumps(web.LANGUAGES).encode(), page)
        for asset in ("/app.js", "/style.css"):
            self.assertEqual(self.request("GET", asset)[0], 200)

    @patch("web.convert")
    def test_generate(self, convert):
        def save(parts, path):
            self.assertIn("ru-RU-SvetlanaNeural", parts[0])
            path.write_bytes(b"audio")
        convert.side_effect = save
        result = self.request("POST", "/generate", {"text": "Привет"})
        self.assertEqual(result, (200, "audio/mpeg", b"audio"))
        # The last byte can arrive before the handler exits TemporaryDirectory.
        directory = convert.call_args.args[1].parent
        deadline = time.monotonic() + 2
        while directory.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertFalse(directory.exists())

    @patch("web.convert")
    def test_invalid_requests(self, convert):
        for data in [{}, [], {"text": 1}, {"text": "Hi", "voice": "Anahit"},
                     {"text": "Hi", "language": "unknown"}]:
            self.assertEqual(self.request("POST", "/generate", data)[0], 400)
        self.assertEqual(self.request("POST", "/generate", {"text": "Hi"},
                                      Origin="https://example.org")[0], 403)
        self.assertEqual(self.request("GET", "/../azure_tts.py")[0], 404)
        convert.assert_not_called()

    @patch("web.convert", side_effect=RuntimeError("Azure connection failed"))
    def test_azure_failure(self, convert):
        status, _, message = self.request("POST", "/generate", {"text": "Hello"})
        self.assertEqual(status, 502)
        self.assertEqual(message, b"Azure connection failed")
