"""Small, explicit device command surface. Never forward arbitrary shell commands."""
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import ROOT, SCRIPTS


def include_sdk_tools():
    """GUI clients on macOS may start with a minimal PATH."""
    sdks = [Path(os.environ[k]) for k in ("ANDROID_HOME", "ANDROID_SDK_ROOT") if os.getenv(k)]
    sdks.extend([Path.home() / "Library/Android/sdk", Path.home() / "Android/Sdk"])
    extra = [Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    for sdk in sdks:
        extra.append(sdk / "platform-tools")
        extra.extend(sorted(sdk.glob("build-tools/*"), reverse=True))
    os.environ["PATH"] = os.pathsep.join([os.environ["PATH"], *(str(d) for d in extra if d.is_dir())])


def run(*args, cwd=ROOT, env=None, timeout=45):
    result = subprocess.run(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            errors="replace", timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"{Path(args[0]).name} failed: {(result.stderr or result.stdout)[-800:]}")
    return result.stdout.strip()


def devices(platform):
    if platform == "android":
        if not shutil.which("adb"):
            raise ValueError("Install Android SDK Platform Tools and add adb to PATH")
        lines = run("adb", "devices", timeout=10).splitlines()
        return [line.split()[0] for line in lines if line.split()[1:] == ["device"]]
    if not shutil.which("xcrun"):
        raise ValueError("iOS requires macOS and Xcode with a booted Simulator")
    sims = json.loads(run("xcrun", "simctl", "list", "devices", "booted", "-j", timeout=15))
    return [d["udid"] for runtime, group in sims["devices"].items() if ".iOS-" in runtime
            for d in group if d["state"] == "Booted"]


def doctor():
    personas = json.loads((ROOT / "personas.json").read_text(encoding="utf-8"))
    info = {}
    for platform, tools in [("android", ["adb"]), ("ios", ["xcrun", "axe"])]:
        missing = [tool for tool in tools if not shutil.which(tool)]
        row = {"missing": missing, "personas": [p["id"] for p in personas if p["platform"] == platform]}
        if not missing:
            try:
                row["devices"] = devices(platform)
            except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
                row["error"] = str(exc)
        info[platform] = row
    return info


def apk_package(path):
    tool = shutil.which("aapt2")
    if tool:
        return run(tool, "dump", "packagename", path)
    if shutil.which("apkanalyzer"):
        return run("apkanalyzer", "manifest", "application-id", path)
    return None


class Device:
    def __init__(self, platform, device_id, app_id, build):
        self.platform = platform
        self.android = platform == "android"
        self.build = None
        if build:
            path = Path(build).expanduser()
            if not path.is_absolute():
                raise ValueError("Use an absolute build path")
            if self.android and path.suffix == ".apk" and path.is_file():
                detected = apk_package(path)
            elif not self.android and path.suffix == ".app" and path.is_dir():
                detected = plistlib.loads((path / "Info.plist").read_bytes())["CFBundleIdentifier"]
            else:
                raise ValueError("Expected an existing Android .apk or iOS Simulator .app")
            if detected and app_id and detected != app_id:
                raise ValueError("app_id does not match the build")
            app_id = detected or app_id
            self.build = path
        if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9._-]*", app_id):
            raise ValueError("Supply app_id or make aapt2 available to detect the package")
        self.app_id = app_id
        available = devices(platform)
        if not device_id and len(available) == 1:
            device_id = available[0]
        if device_id not in available:
            raise ValueError(f"Select one connected, authorized device_id from {available}")
        self.id = device_id

    def launch(self, folder):
        self.folder = folder
        self.cwd = folder.parents[1]
        self.env = dict(os.environ, APP_ID=self.app_id, RUNNER_TEMP=str(self.cwd),
                        MAT_LOCAL="1", COLOR_FILTER="", ECR_SHIM_QUIET="",
                        PATH=os.pathsep.join([str(Path(sys.executable).parent), os.environ["PATH"]]))
        if self.android:
            self.env.update(ANDROID_SERIAL=self.id, ECR_REAL_ADB=shutil.which("adb"),
                            ECR_ACTION_LOG=str(folder / "actions.tsv"))
            if self.build:
                self.command("adb", "install", "-r", self.build, timeout=150)
            self.open_android()
            self.env["PATH"] = str(SCRIPTS / "android/shim") + os.pathsep + self.env["PATH"]
        else:
            self.env["UDID"] = self.id
            if not shutil.which("axe"):
                raise ValueError("Install AXe for iOS gestures and screen inspection")
            if self.build:
                self.command("xcrun", "simctl", "install", self.id, self.build, timeout=150)
            self.command("xcrun", "simctl", "launch", self.id, self.app_id)

    def open_android(self):
        output = self.command("adb", "shell", "monkey", "-p", self.app_id,
                              "-c", "android.intent.category.LAUNCHER", "1")
        if "Events injected: 1" not in output:
            raise RuntimeError(f"Could not launch {self.app_id}: {output[-400:]}")

    def command(self, *args, **kw):
        return run(*args, cwd=self.cwd, env=self.env, **kw)

    def act(self, action, x, y, x2, y2, text):
        if action == "screen":
            return
        if action == "type":
            if text is None or len(text) > 1000 or "\0" in text:
                raise ValueError("Provide text of at most 1000 characters")
            output = self.command(sys.executable, SCRIPTS / self.platform / "type.py", text)
            if output.startswith("failed:"):
                raise RuntimeError(output)
            return
        points = {"tap": [x, y], "long-press": [x, y], "swipe": [x, y, x2, y2],
                  "back": [], "enter": [], "open": []}.get(action)
        if points is None or any(type(v) is not int or not 0 <= v <= 32767 for v in points):
            raise ValueError("Invalid action or missing coordinates")
        coords = list(map(str, points))
        if not self.android:
            self.command("bash", SCRIPTS / "ios/gesture.sh", action, *coords)
        elif action == "open":
            self.open_android()
        else:
            inputs = {"back": ["keyevent", "KEYCODE_BACK"], "enter": ["keyevent", "KEYCODE_ENTER"],
                      "tap": ["tap", *coords], "swipe": ["swipe", *coords, "400"],
                      "long-press": ["swipe", *coords, *coords, "1000"]}
            self.command("adb", "shell", "input", *inputs[action])

    def capture(self, number, wait_ms):
        time.sleep(wait_ms / 1000)
        info = self.command(sys.executable, SCRIPTS / self.platform / "screen.py",
                            self.folder, number, timeout=45)
        return info[:12000], (self.folder / f"{number}.png").read_bytes()
