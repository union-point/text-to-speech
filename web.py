#!/usr/bin/env python3
"""Serve the text-to-speech editor on localhost."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import tempfile

from azure_tts import MONTHLY, convert, plan
from voices import LANGUAGES

STATIC = Path(__file__).with_name("web")
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


class Handler(BaseHTTPRequestHandler):
    def headers_for(self, status, kind, size):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()

    def reply(self, status, message, kind="text/plain"):
        data = message.encode()
        self.headers_for(status, kind + "; charset=utf-8", len(data))
        self.wfile.write(data)

    def do_GET(self):
        if self.path not in ASSETS:
            return self.reply(404, "Not found")
        filename, kind = ASSETS[self.path]
        content = (STATIC / filename).read_text(encoding="utf-8")
        if self.path == "/":
            content = content.replace("{{languages}}", json.dumps(LANGUAGES))
        self.reply(200, content, kind)

    def do_POST(self):
        if self.path != "/generate":
            return self.reply(404, "Not found")
        host = self.headers.get("Host")
        port = self.server.server_port
        if (host not in (f"127.0.0.1:{port}", f"localhost:{port}")
                or self.headers.get("Origin", f"http://{host}") != f"http://{host}"):
            return self.reply(403, "Open the editor on localhost.")
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, "Expected JSON.")
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 6 * MONTHLY + 1024:
                return self.reply(413, "Invalid request size.")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
                return self.reply(400, "Expected text, language and voice strings.")
            parts = plan(data.get("text", ""), data.get("language", "auto"), data.get("voice"))
        except (ValueError, RuntimeError) as exc:
            return self.reply(400, str(exc))

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "speech.mp3"
            try:
                convert(parts, path)
            except RuntimeError as exc:
                return self.reply(502, str(exc))
            except OSError:
                return self.reply(500, "Could not create the MP3. Check server permissions.")
            self.headers_for(200, "audio/mpeg", path.stat().st_size)
            with path.open("rb") as audio:
                shutil.copyfileobj(audio, self.wfile)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    with ThreadingHTTPServer(("127.0.0.1", parser.parse_args().port), Handler) as server:
        print(f"Open http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
