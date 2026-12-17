"""Serve one local run with the dashboard's host, token and CSP protections."""
import re
import threading
import subprocess
import sys
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import dashboard

ASSETS = {"/report": ("report.html", "text/html"), "/report.js": ("report.js", "text/javascript"),
          "/report.css": ("report.css", "text/css")}


def handler(app):
    class ReportHandler(dashboard.make_handler(app)):
        def do_GET(self):
            if not self.allowed_host():
                return self.send(421, {"error": "wrong host"})
            url = urlparse(self.path)
            if url.path in ASSETS:
                name, mime = ASSETS[url.path]
                return self.send(200, (dashboard.PAGE / name).read_bytes(), mime)
            if url.path not in ("/api/local", "/api/frame"):
                return super().do_GET()
            query = parse_qs(url.query)
            if not self.has_token(query):
                return self.send(403, {"error": "private report"})
            data = dashboard.read_json(app.root / "local.json")
            if not data:
                return self.send(404, {"error": "no report"})
            if url.path == "/api/local":
                return self.send(200, data)
            number = query.get("n", [""])[0]
            if re.fullmatch(r"[0-9]{2,4}", number) and any(f["id"] == number for f in data["frames"]):
                path = app.root / data["platform"] / "results" / data["persona"] / (number + ".png")
                if path.is_file() and app.root in path.resolve().parents:
                    return self.send(200, path.read_bytes(), "image/png")
            return self.send(404, {"error": "unknown frame"})

    return ReportHandler


class Report:
    def __init__(self, root, port=0):
        self.root = root
        app = dashboard.App(root)
        self.server = ThreadingHTTPServer(("127.0.0.1", port), handler(app))
        self.url = f"http://127.0.0.1:{self.server.server_port}/report#t={app.token}"
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def show(self):
        # Browsers can block on headless systems. The caller always gets a link too.
        def open_browser():
            # Browser launchers must never inherit the MCP protocol streams.
            subprocess.run([sys.executable, "-m", "webbrowser", "-t", self.url],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        threading.Thread(target=open_browser, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
