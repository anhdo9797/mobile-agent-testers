"""Loopback HTTP service. Only explicit files and typed operations are exposed."""
import csv
import fcntl
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
from urllib.parse import urlsplit, parse_qs
import zipfile

from ..cli import ROOT, load
from ..knowledge import taxonomy
from .device import devices
from .inputs import apk_tool, COLUMNS, MB
from .projects import Projects, ACTIVE, LIMITS
from .worker import state

STATIC = {"/": "index.html", "/dashboard.css": "dashboard.css", "/dashboard.js": "dashboard.js"}
REPORTS = {"SUMMARY.md", "test-plan.csv", "test-results.json", "plan.json", "coverage.json",
           "suspicions.md", "plan-review.json", "applicability.json", "skill-usage.jsonl"}
MEDIA = re.compile(r"evidence/[A-Za-z0-9_-]{1,64}/[0-9a-f]{32}/(?:[0-9]{3}\.(?:png|xml)|step-evidence\.json|regression-candidate\.json)")
TERMINAL = {"COMPLETED", "PLANNED"}


def journal(path):
    if path.is_file():
        with path.open(encoding="utf-8") as f:
            for line in f:
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue  # a concurrent append may be incomplete


def optional(folder, filename):
    path = folder / filename
    return load(path) if path.is_file() else {}


def run_detail(run):
    status = load(run / "status.json")
    checkpoint = optional(run, "checkpoint.json")
    plan = optional(run, "plan.json")
    active = checkpoint.get("active_case")
    results = {r["id"]: r for r in checkpoint.get("results", [])}
    cases = []
    for case in plan.get("cases", []):
        key = case["id"]
        result = results.get(key, {})
        current = key == active and key not in results
        item = dict(case, status=result.get("status", "ACTIVE" if current else "NOT_RUN"),
                    reason=result.get("reason", ""), regression=result.get("regression"), frames=[])
        attempt = checkpoint.get("active_attempt") if current else result.get("attempt")
        if attempt and Path(attempt).parent == run / "evidence" / key:
            folder = Path(attempt)
            decisions = {r["observation_id"]: r["decision"]
                         for r in journal(folder / "agent-decisions.jsonl")}
            for n, frame in enumerate(optional(folder, "evidence.json")):
                prefix = str(folder.relative_to(run) / ("%03d" % n))
                obs = frame["observation_id"]
                decision = decisions.get(obs, {})
                item["frames"].append(dict(obs=obs, file=prefix, sha256=frame["sha256"],
                                           decision={k: decision.get(k, "") for k in
                                                     ("action", "target", "reason", "observed", "uncertainty")}))
            for name in ("step-evidence.json", "regression-candidate.json"):
                if (folder / name).is_file():
                    item[name] = str(folder.relative_to(run) / name)
        cases.append(item)
    return dict(status=status, spec=load(run / "spec.json"), cases=cases,
                events=list(journal(run / "events.jsonl"))[-30:], active=active,
                gaps=plan.get("coverage_gaps", []), suspicions=plan.get("suspicions", []),
                applicability=plan.get("applicability", []), coverage=optional(run, "coverage.json"),
                downloads=sorted(n for n in REPORTS if (run / n).is_file()))


def download(run, name):
    if name not in REPORTS and not MEDIA.fullmatch(name):
        raise ValueError("Tệp không được phép.")
    path = (run / name).resolve(strict=True)
    if run not in path.parents or not path.is_file() or path.stat().st_size > 64 * MB:
        raise ValueError("Không thể tải tệp.")
    return path


class App:
    def __init__(self, home, config):
        self.data = Projects(home, config)
        self.lock = threading.RLock()
        self.instance = (self.data.root / "server.lock").open("a")
        fcntl.flock(self.instance, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.key = secrets.token_urlsafe(32)
        self.job = None
        for entry in self.data.overview()["runs"]:
            if entry["state"] in ACTIVE:
                state(self.data.run(entry["id"]), "INTERRUPTED", "Dashboard khởi động lại. Kiểm tra máy trước khi tiếp tục.")

    def refresh(self):
        if self.job:
            proc, run = self.job
            if proc.poll() is not None:
                if load(run / "status.json")["state"] in ACTIVE:
                    state(run, "INTERRUPTED" if proc.returncode in (-2, 130) else "ERROR",
                          "Tiến trình đã dừng. Kiểm tra lại trước khi tiếp tục.")
                self.job = None

    def start(self, params, resume=False):
        self.refresh()
        if self.job:
            raise ValueError("Đang có phiên chạy. Hãy đợi hoặc dừng phiên đó.")
        if resume:
            run = self.data.run(params["id"])
            if load(run / "status.json")["state"] in TERMINAL | ACTIVE:
                raise ValueError("Phiên này không thể tiếp tục.")
            spec = load(run / "spec.json")
            if spec.get("physical") and spec["serial"] not in self.data.config.get("android", {}).get("allowed_physical_serials", []):
                raise ValueError("Thiết bị đã bị gỡ khỏi danh sách máy QA được phép.")
            state(run, "STARTING")
        else:
            run = self.data.run(self.data.create_run(params))
        try:
            with (run / "worker.log").open("ab") as log:
                # Keep the server lock in the child if the parent unexpectedly exits.
                proc = subprocess.Popen([sys.executable, "-m", "harness.web.worker", str(run)],
                                        cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                        start_new_session=True, pass_fds=(self.instance.fileno(),))
            self.job = (proc, run)
        except OSError:
            state(run, "ERROR", "Không khởi động được tiến trình kiểm thử.")
            raise
        return {"id": run.name}

    def stop(self, key):
        self.refresh()
        if self.job and self.job[1].name == key:
            self.job[0].send_signal(signal.SIGINT)
        return {"id": key}

    def close(self):
        with self.lock:
            if self.job:
                self.stop(self.job[1].name)
                if self.job:
                    self.job[0].wait()
            self.instance.close()

    def dispatch(self, route, params):
        data = self.data
        with self.lock:
            self.refresh()
            if route == "overview":
                cfg = data.config
                return dict(data.overview(), active=self.job[1].name if self.job else None,
                            config={k: cfg[k] for k in (*LIMITS, "model")},
                            claude=bool(shutil.which(cfg["claude_binary"])), adb=bool(shutil.which("adb")),
                            apk_tool=apk_tool(), quota=cfg.get("quota", {}).get("enabled", False),
                            taxonomy=taxonomy(), columns=COLUMNS)
            if route == "save":
                return data.save(params)
            if route == "start":
                return self.start(params)
            if route == "resume":
                return self.start(params, True)
            if route == "stop":
                return self.stop(params["id"])
            if route == "kb":
                return data.kb(params)
        if route == "project":
            return data.detail(params["project"])
        if route == "sections":
            return data.sections(params["project"], params["asset"])
        if route == "run":
            return run_detail(data.run(params["id"]))
        if route == "devices":
            return devices(data.config.get("android", {}).get("allowed_physical_serials", []))
        if route == "path":
            return data.from_path(params)
        raise ValueError("Tác vụ không hợp lệ.")


class Server(ThreadingHTTPServer):
    def __init__(self, port, app):
        super().__init__(("127.0.0.1", port), Handler)
        self.app = app
        self.hosts = {f"{name}:{self.server_port}" for name in ("127.0.0.1", "localhost")}


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(90)

    def log_message(self, *args):
        pass  # URLs may include private filenames

    def reply(self, status, body, mime="application/json", filename=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob:; "
                         "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        if filename:
            self.send_header("Content-Disposition", 'attachment; filename="' + filename + '"')
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        host = self.headers.get("Host", "")
        return (host in self.server.hosts and self.headers.get("Origin", "http://" + host) == "http://" + host
                and self.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin"))

    def do_GET(self):
        if not self.allowed() or self.path not in STATIC:
            return self.reply(403, {"error": "Từ chối truy cập."})
        path = Path(__file__).with_name(STATIC[self.path])
        self.reply(200, path.read_bytes(), mimetypes.guess_type(path.name)[0] + "; charset=utf-8")

    def do_POST(self):
        app = self.server.app
        token = self.headers.get("X-QA-Token", "")
        if not self.allowed() or not token.isascii() or not hmac.compare_digest(token, app.key):
            return self.reply(403, {"error": "Mở lại đúng liên kết mới nhất trong Terminal."})
        try:
            url = urlsplit(self.path)
            size = int(self.headers.get("Content-Length", "-1"))
            if self.headers.get("Transfer-Encoding") or not url.path.startswith("/api/"):
                raise ValueError("Yêu cầu không hợp lệ.")
            if url.path == "/api/upload":
                query = parse_qs(url.query, max_num_fields=3)
                result = app.data.upload(query["project"][0], query["kind"][0], query["name"][0], self.rfile, size)
            else:
                if not 0 < size <= MB or self.headers.get_content_type() != "application/json":
                    raise ValueError("Dữ liệu không hợp lệ hoặc quá lớn.")
                params = json.loads(self.rfile.read(size))
                if not isinstance(params, dict):
                    raise ValueError("Cần một đối tượng JSON.")
                if url.path == "/api/download":
                    path = download(app.data.run(params["id"]), params["name"])
                    mime = "image/png" if path.suffix == ".png" else "application/octet-stream"
                    return self.reply(200, path.read_bytes(), mime, path.name)
                result = app.dispatch(url.path[5:], params)
            self.reply(200, result)
        except (ValueError, RuntimeError, csv.Error) as exc:
            self.reply(400, {"error": str(exc)[:350]})
        except zipfile.BadZipFile:
            self.reply(400, {"error": "APK hoặc DOCX không hợp lệ."})
        except (OSError, subprocess.SubprocessError, KeyError, TypeError) as exc:
            self.reply(400, {"error": type(exc).__name__ + " · Kiểm tra dữ liệu đầu vào, công cụ và thiết bị."})
        except Exception as exc:
            self.reply(500, {"error": type(exc).__name__ + " · Không thể xử lý yêu cầu."})
