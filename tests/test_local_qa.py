"""Offline local QA tests with fake devices. Install requirements-local.txt for MCP integration."""
import asyncio
import http.client
import importlib.util
import json
import os
import plistlib
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from local_qa.device import Device, devices
from local_qa.session import Session, find_run

ADB = r"""#!/bin/bash
echo "$ANDROID_SERIAL $*" >> "$FAKE/log"
case "$*" in
  devices) printf 'List of devices attached\nphone\tdevice\npending\tunauthorized\n' ;;
  "shell monkey "*) echo 'Events injected: 1' ;;
  "exec-out screencap -p") cat "$FAKE/screen.png" ;;
  "exec-out cat "*) echo '<hierarchy><node text="Save" clickable="true" bounds="[0,0][100,80]" package="org.demo"/></hierarchy>' ;;
  "shell wm density") echo 'Physical density: 320' ;;
esac
"""

XCRUN = r"""#!/bin/bash
echo "$*" >> "$FAKE/log"
case "$*" in
  "simctl list devices booted -j") echo '{"devices":{"com.apple.CoreSimulator.SimRuntime.iOS-18-2":[{"udid":"SIM","state":"Booted"}]}}' ;;
  "simctl io SIM screenshot "*) cp "$FAKE/screen.png" "$6" ;;
  *launchctl*) echo org.demo ;;
esac
"""

AXE = r"""#!/bin/bash
echo "$*" >> "$FAKE/log"
echo '[{"frame":{"width":320,"height":640},"children":[]}]'
"""


def request(url, path, token=True, host=None):
    parts = urlparse(url)
    conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=4)
    headers = {"X-Dashboard-Token": parts.fragment[2:]} if token else {}
    if host:
        headers["Host"] = host
    conn.request("GET", path, headers=headers)
    resp = conn.getresponse()
    result = resp.status, resp.read()
    conn.close()
    return result


class LocalQA(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        for name, script in [("adb", ADB), ("xcrun", XCRUN), ("axe", AXE),
                             ("aapt2", "#!/bin/bash\necho org.demo\n")]:
            path = self.tmp / name
            path.write_text(script)
            path.chmod(0o755)
        env = patch.dict(os.environ, PATH=str(self.tmp) + os.pathsep + os.environ["PATH"], FAKE=str(self.tmp))
        env.start()
        self.addCleanup(env.stop)
        self.session = Session(self.tmp / "runs", browser=False)
        self.addCleanup(self.session.close)
        if importlib.util.find_spec("PIL"):
            from PIL import Image
            Image.new("RGB", (640, 1280), "teal").save(self.tmp / "screen.png")

    def test_selection_and_validation(self):
        self.assertEqual(devices("android"), ["phone"])
        with patch("local_qa.device.devices", return_value=["a", "b"]):
            with self.assertRaises(ValueError):
                Device("android", "", "org.demo", "")
            self.assertEqual(Device("android", "b", "org.demo", "").id, "b")
        with self.assertRaises(ValueError):
            Device("android", "", "org.demo; echo test", "")
        with self.assertRaises(ValueError):
            find_run(self.session.runs, "../other")
        with self.assertRaises(ValueError):
            self.session.start("android", "org.demo", "", "", "clara", "")
        device = Device("android", "", "org.demo", "")
        for action in ("shell", "tap", "swipe"):
            with self.assertRaises(ValueError):
                device.act(action, -1, 0, None, None, None)

    def test_failed_launch_releases_lock(self):
        with patch.object(Device, "launch", side_effect=RuntimeError("failed")):
            with self.assertRaises(RuntimeError):
                self.session.start("android", "org.demo", "", "", "anna", "")
        self.assertIsNone(self.session.lock)
        self.assertEqual(json.loads((self.session.root / "local.json").read_text())["status"], "failed")

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "requires Pillow")
    def test_android_report_and_trace(self):
        with patch("local_qa.device.time.sleep"):
            link, (info, png) = self.session.start("android", "org.demo", "", "", "anna", "Test Save")
        self.assertIn("centre=(50,40)", info)
        with self.assertRaisesRegex(ValueError, "busy"):
            Session(self.session.runs).start("android", "org.demo", "", "", "anna", "")
        run = link["run_id"]
        self.assertEqual(find_run(self.session.runs, "latest"), self.session.root)
        with self.assertRaises(ValueError):
            self.session.step("incorrect", "back")
        with self.assertRaises(ValueError):
            self.session.issue(run, "Save", "major", "Editor", ["99"], "Tap", "Lost", "Saved")
        self.session.step(run, "tap", x=50, y=40, wait_ms=0)
        self.session.step(run, "type", text="demo", wait_ms=0)
        self.session.issue(run, "Save", "major", "Editor", ["01", "02"], "Tap", "Lost", "Saved")
        url = link["report_url"]
        for route in ["/report", "/report.css", "/report.js"]:
            self.assertEqual(request(url, route, False)[0], 200)
        self.assertEqual(request(url, "/api/local", False)[0], 403)
        self.assertEqual(request(url, "/api/local", host="example.org")[0], 421)
        self.assertEqual(request(url, "/api/frame?n=01", False)[0], 403)
        self.assertEqual(request(url, "/api/frame?n=../01")[0], 404)
        self.assertEqual(request(url, "/api/frame?n=01"), (200, png))
        self.assertEqual(json.loads(request(url, "/api/local")[1])["status"], "running")
        result = self.session.finish(run, "Finished", 5)
        self.assertTrue(result["map"])
        self.assertIn("Save", (self.session.root / "SUMMARY.md").read_text())
        self.assertIn("02.png", (self.session.folder / "report.md").read_text())
        trace = json.loads(request(url, "/api/run")[1])["personas"][0]["trace"]
        self.assertFalse(trace["steps"][0]["action"]["clearState"])
        self.assertEqual(trace["steps"][1]["action"]["kind"], "tapOn")
        self.assertEqual(trace["steps"][-1]["action"]["kind"], "inputText")
        log = (self.tmp / "log").read_text()
        self.assertIn("phone shell input tap 50 40", log)
        for command in ["logcat", "pm clear", "adb root", "settings put", "install"]:
            self.assertNotIn(command, log)

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "requires Pillow")
    def test_ios_app(self):
        build = self.tmp / "Demo App.app"
        build.mkdir()
        (build / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "org.demo"}))
        with patch("local_qa.device.time.sleep"):
            link, (info, png) = self.session.start("ios", "", str(build), "SIM", "clara", "")
        self.assertIn("320x640 points", info)
        self.session.step(link["run_id"], "tap", x=10, y=50, wait_ms=0)
        self.assertIn("tap -x 10 -y 50 --udid SIM", (self.tmp / "log").read_text())
        self.assertIn("install SIM", (self.tmp / "log").read_text())
        result = self.session.finish(link["run_id"], "Blocked", aborted=True)
        self.assertFalse(result["map"])
        self.assertEqual(result["status"], "aborted")
        self.assertEqual(request(link["report_url"], "/api/frame?n=01"), (200, png))

    @unittest.skipUnless(importlib.util.find_spec("mcp") and importlib.util.find_spec("PIL"),
                         "requires requirements-local.txt")
    def test_mcp_stdio(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        shutil.copytree(ROOT / "scripts", self.tmp / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(ROOT / "personas.json", self.tmp / "personas.json")
        apk = self.tmp / "test app.apk"
        apk.touch()

        async def exercise():
            params = StdioServerParameters(command=sys.executable, env={"FAKE": str(self.tmp), "PATH": os.environ["PATH"]},
                                           args=[str(self.tmp / "scripts/local.py"), "mcp", "--no-browser"])
            async with stdio_client(params) as streams, ClientSession(*streams) as client:
                await client.initialize()
                self.assertEqual(len((await client.list_tools()).tools), 6)
                info = await client.call_tool("qa_devices", {})
                self.assertIn("phone", json.loads(info.content[0].text)["android"]["devices"])
                start = await client.call_tool("qa_start", {"platform": "android", "build": str(apk)})
                self.assertFalse(start.isError, str(start.content[0])[:400])
                self.assertEqual(start.content[-1].type, "image")
                link = json.loads(start.content[0].text)
                data = {"run_id": link["run_id"]}
                tap = await client.call_tool("qa_step", dict(data, action="tap", x=10, y=20, wait_ms=0))
                self.assertEqual(tap.content[-1].type, "image")
                issue = await client.call_tool("qa_issue", dict(data, title="Save", severity="minor",
                    screen="Editor", screens=["02"], steps="Tap", actual="Lost", expected="Saved"))
                self.assertFalse(issue.isError)
                done = await client.call_tool("qa_finish", dict(data, summary="ok", score=8))
                self.assertFalse(done.isError)
                report = await client.call_tool("qa_report", data)
                self.assertFalse(report.isError)
                result = json.loads(request(link["report_url"], "/api/local")[1])
                self.assertEqual(result["score"], 8)
                self.assertEqual(len(result["issues"]), 1)
        asyncio.run(exercise())
        self.assertIn("phone install -r", (self.tmp / "log").read_text())

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "requires Pillow")
    def test_disconnect_and_reopen(self):
        with patch("local_qa.device.time.sleep"):
            link, _ = self.session.start("android", "org.demo", "", "", "anna", "")
        self.session.close()
        root = find_run(self.session.runs, link["run_id"])
        reopened = self.session.view(root)
        data = json.loads(request(reopened["report_url"], "/api/local")[1])
        self.assertEqual(data["status"], "interrupted")
        self.assertEqual(len(data["frames"]), 1)
        with self.assertRaises(ValueError):
            self.session.step(link["run_id"], "screen")
