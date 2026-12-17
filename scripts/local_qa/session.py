"""One active test per MCP process. Durable results use collect.sh's layout."""
import datetime
import fcntl
import hashlib
import json
import re
import secrets
from pathlib import Path

import dashboard
import ecr_trace
import summarize
from . import ROOT
from .device import Device
from .report import Report


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def find_run(runs, run_id):
    if run_id == "latest":
        candidates = [p for p in runs.glob("local-*/local.json") if p.is_file()]
        if not candidates:
            raise ValueError("No local runs yet")
        run_id = max(candidates, key=lambda p: p.stat().st_mtime).parent.name
    root = runs / run_id
    if not re.fullmatch(r"local-[0-9T]+-[a-f0-9]{8}", run_id) or root.is_symlink() or not (root / "local.json").is_file():
        raise ValueError("Unknown local run")
    return root


class Session:
    def __init__(self, runs=ROOT / "runs", browser=True):
        self.runs = Path(runs)
        self.browser = browser
        self.report = self.lock = None

    def view(self, root, show=True):
        if self.lock and root != self.root:
            raise ValueError("Finish the current run first")
        if not self.report or self.report.root != root:
            new = Report(root)
            if self.report:
                self.report.close()
            self.report = new
        if show and self.browser:
            self.report.show()
        return {"run_id": root.name, "directory": str(root), "report_url": self.report.url}

    def start(self, platform, app_id, build, device_id, persona, mission):
        if self.lock:
            raise ValueError(f"Finish {self.root.name} before starting another run")
        people = json.loads((ROOT / "personas.json").read_text(encoding="utf-8"))
        person = next((p for p in people if p["id"] == persona and p["platform"] == platform), None)
        if not person:
            raise ValueError("Unknown persona for this platform. See qa_devices.")
        self.device = Device(platform, device_id, app_id, build)
        self.runs.mkdir(mode=0o700, exist_ok=True, parents=True)
        key = hashlib.sha256(self.device.id.encode()).hexdigest()
        lock = (self.runs / (".device-" + key)).open("a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.close()
            raise ValueError("Device busy in another session") from None
        self.lock = lock
        self.state = None
        try:
            started = now()
            stamp = started[:19].replace("-", "").replace(":", "")
            self.root = self.runs / f"local-{stamp}-{secrets.token_hex(4)}"
            self.root.mkdir(mode=0o700)
            self.folder = self.root / platform / "results" / persona
            self.folder.mkdir(parents=True)
            self.state = {"run_id": self.root.name, "started": started, "platform": platform,
                          "app": self.device.app_id, "device": self.device.id, "persona": persona,
                          "mission": mission or person["goal"], "profile": person["profile"],
                          "status": "running", "frames": [], "issues": [], "map": False}
            self.save()
            self.device.launch(self.folder)
            observation = self.step(self.root.name, "screen", wait_ms=1200)
            link = self.view(self.root)
            return {**link, "profile": person["profile"], "goal": self.state["mission"]}, observation
        except BaseException:
            try:
                if self.state:
                    self.state["status"] = "failed"
                    self.save()
            finally:
                self.release()
            raise

    def save(self):
        dashboard.write_atomic(self.root / "local.json", self.state)

    def check(self, run_id):
        if not self.lock or self.root.name != run_id:
            raise ValueError("No matching active run. Start with qa_start.")

    def step(self, run_id, action, x=None, y=None, x2=None, y2=None, text=None, wait_ms=500):
        self.check(run_id)
        frames = self.state["frames"]
        number = f"{len(frames) + 1:02d}"
        if len(frames) >= 9999 or not 0 <= wait_ms <= 10000:
            raise ValueError("Maximum 9999 screenshots, wait_ms must be 0..10000")
        self.device.act(action, x, y, x2, y2, text)
        try:
            observation = self.device.capture(number, wait_ms)
        except Exception as exc:
            raise RuntimeError(f"{action} sent but capture failed. Use screen before retrying. {exc}") from exc
        frames.append({"id": number, "action": action if frames else "launch"})
        self.save()
        return observation

    def issue(self, run_id, title, severity, screen, screens, steps, actual, expected):
        self.check(run_id)
        if not screens or not set(screens) <= {f["id"] for f in self.state["frames"]}:
            raise ValueError("Reference one or more captured screen IDs, e.g. 01")
        if severity not in summarize.ORDER or not all(v.strip() for v in (title, screen, steps, actual, expected)):
            raise ValueError("Invalid severity or missing finding details")
        issues = self.state["issues"]
        issues.append(dict(title=title, severity=severity, screen=screen, screens=screens,
                           steps=steps, actual=actual, expected=expected))
        issues.sort(key=lambda i: summarize.ORDER[i["severity"]])
        self.save()
        return {"issues": len(issues)}

    def trace(self):
        log = self.folder / "actions.tsv"
        if not log.exists():
            return
        s = self.state
        person = {"id": s["persona"], "profile": s["profile"], "goal": s["mission"],
                  "device": {"name": s["device"]}}
        trace, params, skipped = ecr_trace.build(log.read_text(encoding="utf-8").splitlines(),
                                                 person, s["app"], s["started"])
        # Local launches preserve all app data, including for the generated replay.
        trace["steps"][0]["action"]["clearState"] = False
        dashboard.write_atomic(self.folder / "trace.params.json", params)
        dashboard.write_atomic(self.folder / "trace.json", trace)
        s.update(map=True, skipped=len(skipped))

    def finish(self, run_id, summary, score=None, aborted=False):
        self.check(run_id)
        if not summary.strip() or (score is None and not aborted) or (score is not None and not 0 <= score <= 10):
            raise ValueError("Provide a summary and a score from 0 to 10, or abort with a reason")
        s = self.state
        status = "aborted" if aborted else "completed"
        issues = s["issues"]
        dashboard.write_atomic(self.folder / "findings.json", {"score": score, "issues": issues})
        lines = [f"# {s['app']} · {status}", f"{s['platform']} · {s['device']} · {s['persona']}",
                 s["mission"], summary]
        if score is not None:
            lines.append(f"Score: {score}/10")
        for i in issues:
            lines.extend([f"## {i['severity']} · {i['title']}", i["screen"], i["steps"],
                          "Actual: " + i["actual"], "Expected: " + i["expected"],
                          " ".join(f"[{n}]({n}.png)" for n in i["screens"])])
        (self.folder / "report.md").write_text("\n\n".join(lines) + "\n", encoding="utf-8")
        findings, scores = summarize.load(self.root)
        merged = summarize.render(findings, scores, summarize.group_by_title(findings), False)
        (self.root / "SUMMARY.md").write_text(f"{status.upper()} · {s['app']}\n\n{summary}\n\n" + merged,
                                              encoding="utf-8")
        if self.device.android:
            self.trace()
        s.update(summary=summary, score=score, status=status, finished=now())
        self.save()
        self.release()
        return {**self.view(self.root, show=False), "status": status, "issues": len(issues),
                "map": s["map"], "skipped": s.get("skipped", 0)}

    def release(self):
        self.lock.close()
        self.lock = None

    def close(self):
        if self.lock:
            try:
                self.state["status"] = "interrupted"
                self.save()
            finally:
                self.release()
        if self.report:
            self.report.close()
            self.report = None
