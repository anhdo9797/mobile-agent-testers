"""Integration coverage for the local dashboard, without credentials, SDK or network."""
import http.client
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

from harness.android import Android, DeviceError
from harness.cli import ROOT, load
from harness.web import device
from harness.web.inputs import analyze, parse_prd, save_stream
from harness.web.server import App, Server, download, run_detail


def fixture_tools(root):
    for name in ("aapt", "adb", "claude"):
        path = root / name
        script = (ROOT / "tests/fixtures/local_qa_tool.py").read_text()
        path.write_text("#!" + sys.executable + "\n" + script)
        path.chmod(0o700)
    apk = root / "QA demo.apk"
    with zipfile.ZipFile(apk, "w") as z:
        z.writestr("AndroidManifest.xml", "fake manifest")
    return apk


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.apk = fixture_tools(self.root)
        env = patch.dict(os.environ, QA_FIXTURES=str(self.root), HOME=str(self.root),
                         PATH=str(self.root) + os.pathsep + os.environ["PATH"])
        env.start()
        self.addCleanup(env.stop)
        self.app = App(self.root / "private", load(ROOT / "harness.example.json"))
        self.addCleanup(self.app.close)
        self.data = self.app.data
        self.pid = self.data.save(dict(name="QA"))["id"]
        self.params = dict(project=self.pid, mode="requirements", feature="Submit", note="Tap Go shows Done",
                           max_cases=1, execute=False)

    def upload(self, name, data, kind="prd"):
        raw = data.encode()
        return self.data.upload(self.pid, kind, name, io.BytesIO(raw), len(raw))["id"]

    def execute_params(self):
        apk = self.data.from_path(dict(project=self.pid, path=str(self.apk)))
        self.params.update(apk=apk["id"], execute=True, serial="emulator-5554", qa=True)
        return self.params

    def wait(self, key, wait_for=None):
        run = self.data.run(key)
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            self.app.refresh()
            if wait_for and wait_for.exists():
                return run
            if self.app.job is None:
                if load(run / "status.json")["state"] == "ERROR" or wait_for:
                    self.fail((run / "worker.log").read_text())
                return run
            time.sleep(.05)
        self.fail("Timed out")

    def test_local_origin_token_and_downloads(self):
        with Server(0, self.app) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def req(path, headers, data=b"{}"):
                    con = http.client.HTTPConnection(*server.server_address, timeout=5)
                    con.request("POST", "/api/" + path, data, {"Content-Type":"application/json", **headers})
                    response = con.getresponse()
                    value = response.status, json.loads(response.read())
                    con.close()
                    return value
                auth = {"X-QA-Token":self.app.key}
                self.assertEqual(req("overview", {})[0], 403)
                self.assertEqual(req("overview", dict(auth, Host="evil.invalid"))[0], 403)
                self.assertEqual(req("overview", dict(auth, Origin="https://example.com"))[0], 403)
                self.assertEqual(req("overview", auth)[0], 200)
                url = f"upload?kind=prd&project={self.pid}&name=test.md"
                self.assertEqual(req(url, auth, b"# Header\nBody")[1]["count"], 1)
                self.assertEqual(req("project", auth, b'{"project":".."}')[0], 400)
                for name in ["../../config.json", "config.json", "trace.params.json", "app.apk", "worker.log"]:
                    with self.assertRaises(ValueError):
                        download(self.root, name)
            finally:
                server.shutdown()
                thread.join()

    def test_prd_sections_limit_and_isolation(self):
        prd = self.upload("v1.md", "# Đăng nhập\nKhi OTP trống phải báo lỗi.\n# Search\nFilter")
        sections = self.data.sections(self.pid, prd)
        self.assertIn("auth.login.otp", sections[0]["features"])
        self.assertEqual(sections[0]["rules"][0]["line"], 2)
        self.assertEqual(len(sections), 2)
        other = self.data.save(dict(name="Other"))["id"]
        with self.assertRaises(ValueError):
            self.data.sections(other, prd)
        with self.assertRaises(ValueError):
            self.data.create_run(dict(self.params, prd=prd, sections=[-1]))
        with self.assertRaises(ValueError):
            self.data.create_run(dict(self.params, prd=prd, sections=[0], note="x"*24000))
        key = self.data.create_run(dict(self.params, prd=prd, sections=[1]))
        text = (self.data.run(key) / "requirements.txt").read_text()
        self.assertNotIn("OTP", text)
        self.assertIn("Filter", text)

    def test_docx_and_bad_files(self):
        path = self.root / "spec.docx"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                      '<w:p><w:r><w:t>Đăng nhập</w:t></w:r></w:p></w:document>')
        self.assertEqual(parse_prd(path)[0]["body"], "Đăng nhập")
        with self.assertRaises(ValueError):
            self.upload("bad.txt", "\x00text")
        with self.assertRaises(ValueError):
            self.upload("bad.docx", "not a zip")
        with self.assertRaises(ValueError):
            self.upload("bad.html", "text")
        with self.assertRaises(ValueError):
            analyze("a"*22001)
        with self.assertRaises(ValueError):
            save_stream(io.BytesIO(b"x"), 2, self.root/"short.txt", "prd")

    def test_csv_mapping_regression_snapshot(self):
        key = self.upload("bugs.csv", "ID,F,T\n42,Search,Empty result\n", "csv")
        data = dict(project=self.pid, asset=key, kind="bug", mapping={"id":"ID", "feature":"F", "title":"T"})
        self.assertEqual(self.data.kb(data)["count"], 31)
        params = dict(self.params, mode="regression", note="", sources=[key+":42"])
        with self.assertRaises(ValueError):
            self.data.create_run(dict(params, sources=["other:42"]))
        run = self.app.start(params)["id"]
        self.assertEqual(self.data.kb(dict(data, exclude=True))["count"], 30)
        folder = self.wait(run)
        result = run_detail(folder)
        self.assertEqual(result["status"]["state"], "PLANNED")
        self.assertEqual(result["cases"][0]["source_refs"], params["sources"])
        self.assertTrue(result["cases"][0]["uncertainty"])
        self.assertFalse((self.root/"adb.log").exists())
        self.assertTrue((folder / "test-plan.csv").is_file())
        with self.assertRaises(ValueError):
            self.app.start({"id": run}, True)

    def test_input_gates(self):
        for kwargs in (dict(mode="explore"), dict(model="--bad"), dict(max_cases=0), dict(note=""),
                       dict(max_cases=True), dict(execute=True), dict(agent_timeout_seconds=901)):
            with self.assertRaises(ValueError):
                self.data.create_run(dict(self.params, **kwargs))
        self.execute_params()
        for kwargs in (dict(serial="emulator-5554;"), dict(serial="test-usb", physical=True), dict(physical=True)):
            with self.assertRaises(DeviceError):
                self.data.create_run(dict(self.params, **kwargs))
        self.assertNotIn('"install"', (self.root/"adb.log").read_text())

    def test_installed_and_changed_build(self):
        key = self.data.create_run(self.execute_params())
        run = self.data.run(key)
        spec = load(run/"spec.json")
        (self.root/"installed").write_text("other")
        with self.assertRaisesRegex(DeviceError, "Package"):
            device.prepare(run, spec, self.data.config)
        device.prepare(run, dict(spec, replace=True), self.data.config)
        (self.root/"installed").write_text("another-build")
        with self.assertRaisesRegex(DeviceError, "SHA-256"):
            device.prepare(run, spec, self.data.config)
        self.assertEqual((self.root/"adb.log").read_text().count('"install"'), 1)

    def test_full_worker(self):
        key = self.app.start(self.execute_params())["id"]
        with self.assertRaises(ValueError):
            self.app.start(self.params)
        folder = self.wait(key)
        detail = run_detail(folder)
        self.assertEqual(detail["status"]["state"], "COMPLETED")
        self.assertEqual(load(folder / "checkpoint.json")["quota_mode"], "DISABLED")
        self.assertEqual(detail["cases"][0]["status"], "PASS", detail)
        frames = detail["cases"][0]["frames"]
        self.assertEqual(len(frames), 2)
        self.assertEqual(frames[0]["decision"]["action"], "tap")
        self.assertEqual(download(folder, frames[0]["file"]+".png").suffix, ".png")

    def test_stop_resume_does_not_replay(self):
        (self.root/"pause").touch()
        key = self.app.start(dict(self.execute_params(), max_cases=2, mode="explore"))["id"]
        self.wait(key, self.root/"waiting")
        self.app.stop(key)
        self.assertEqual(run_detail(self.wait(key))["status"]["state"], "INTERRUPTED")
        (self.root/"pause").unlink()
        self.app.start(dict(id=key), True)
        cases = run_detail(self.wait(key))["cases"]
        self.assertEqual([c["status"] for c in cases], ["NEEDS_REVIEW", "NEEDS_REVIEW"])
        self.assertIn("Interrupted", cases[0]["reason"])
        self.assertEqual(cases[1]["rule_quote"], "")
        log = (self.root/"adb.log").read_text()
        self.assertEqual(log.count('"install"'), 1)
        self.assertEqual(log.count('"tap"'), 1)

    def test_foreground_package_must_match_exactly(self):
        d = object.__new__(Android)
        d.package = "com.demo.qa"
        with patch.object(d, "command", return_value=b"mCurrentFocus=Window{ u0 other.com.demo.qa/.Main}"):
            self.assertFalse(d.foreground())
    def test_http_plan_then_execute_without_replanning(self):
        with Server(0, self.app) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def post(route, body, raw=False):
                    conn = http.client.HTTPConnection(*server.server_address, timeout=12)
                    data = body if isinstance(body, bytes) else json.dumps(body).encode()
                    conn.request("POST", "/api/" + route, data,
                                 {"Content-Type": "application/json", "X-QA-Token": self.app.key})
                    response = conn.getresponse()
                    value = response.read()
                    conn.close()
                    self.assertEqual(response.status, 200, value[:300])
                    return value if raw else json.loads(value)

                self.assertFalse(post("overview", {})["quota"])
                self.assertTrue(post("devices", {})[0]["available"])
                url = f"upload?project={self.pid}&kind="
                prd = post(url+"prd&name=QA.txt", b"Tap Go shows Done")
                apk = post(url+"apk&name=QA.apk", self.apk.read_bytes())
                plan = post("start", dict(self.params, note="", prd=prd["id"], sections=[0]))["id"]
                self.wait(plan)
                args = dict(self.params, qa=True, execute=True, plan=plan, apk=apk["id"],
                            serial="emulator-5554", note="Ignore this", feature="New feature")
                key = post("start", args)["id"]
                self.wait(key)
                detail = post("run", {"id": key})
                self.assertEqual(detail["cases"][0]["status"], "PASS")
                self.assertEqual(detail["spec"]["feature"], "Submit")
                self.assertNotIn("PLANNING", [e["state"] for e in detail["events"]])
                for name in ("test-plan.csv", "plan.json"):
                    before = post("download", dict(id=plan, name=name), True)
                    self.assertEqual(before, post("download", dict(id=key, name=name), True))
                frame = detail["cases"][0]["frames"][0]["file"]
                png = post("download", dict(id=key, name=frame+".png"), True)
                self.assertTrue(png.startswith(b"\x89PNG"))
            finally:
                server.shutdown()
                thread.join()

    def test_reject_stale_tap(self):
        d = object.__new__(Android)
        node = dict(text="Go", enabled="true", bounds="[0,0][1,1]")
        node.update({"resource-id": "", "content-desc": ""})
        shot = self.root / "test.png"
        shot.write_bytes(b"\x00"*16 + b"\x00\x00\x00\x01"*2)
        observation = dict(screenshot=shot, hierarchy=str(self.root/"test.xml"), nodes=[node])
        with patch.object(d, "foreground", return_value=True), patch.object(d, "hierarchy", return_value=(b"", [])):
            with self.assertRaisesRegex(DeviceError, "Target changed"):
                d.act({"action": "tap", "target": "Go"}, observation)
            node["bounds"] = "[0,0][100,100]"
            with self.assertRaisesRegex(DeviceError, "outside"):
                d.act({"action": "double_tap", "target": "Go"}, observation)
