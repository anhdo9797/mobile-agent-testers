"""A bounded Android QA gateway. Model output is data, never a shell command."""
import hashlib
from pathlib import Path
import re
import subprocess
import time
import xml.etree.ElementTree as ET


class DeviceError(RuntimeError):
    pass


class Android:
    def __init__(self, serial, package, allow_physical=False, adb="adb"):
        if not re.fullmatch(r"[A-Za-z0-9_.:-]+", serial):
            raise ValueError("Invalid serial")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+", package):
            raise ValueError("Invalid package")
        self.serial, self.package, self.adb = serial, package, adb
        self.trace_path = None
        if self.command("get-state").strip() != b"device":
            raise DeviceError("Specified device is not online")
        if not allow_physical and not (serial.startswith("emulator-") and
                self.command("shell", "getprop", "ro.kernel.qemu").strip() == b"1"):
            raise DeviceError("Only emulators allowed by default")
        if not self.command("shell", "pm", "path", package).startswith(b"package:"):
            raise DeviceError("Install the QA APK on the selected device first")

    def command(self, *args):
        result = subprocess.run([self.adb, "-s", self.serial, *args],
                                capture_output=True, timeout=25)
        if result.returncode:
            raise DeviceError("ADB command failed: " + args[0])
        if self.trace_path and len(args) >= 2 and args[:2] == ("shell", "input"):
            # Only successful host-executed inputs, not arbitrary model shell commands.
            if ";" not in args:
                self.note("adb", *args)
        return result.stdout

    def note(self, kind, *fields):
        if self.trace_path is None:
            return
        if any("\t" in str(v) or "\n" in str(v) for v in fields):
            raise DeviceError("Unrepresentable ECR log field")
        with Path(self.trace_path).open("a", encoding="utf-8") as f:
            f.write("\t".join([str(int(time.time())), kind] + [str(v) for v in fields]) + "\n")

    def foreground(self):
        out = self.command("shell", "dumpsys", "window", "windows").decode(errors="replace")
        focus = next((s for s in out.splitlines() if "mCurrentFocus=" in s), "")
        if not focus:
            out = self.command("shell", "dumpsys", "window").decode(errors="replace")
            focus = next((s for s in out.splitlines() if "mCurrentFocus=" in s), "")
        return bool(re.search(r"(?<![\w.])" + re.escape(self.package) + r"/", focus))

    def relaunch(self):
        self.command("shell", "am", "force-stop", self.package)
        self.command("shell", "monkey", "-p", self.package, "-c", "android.intent.category.LAUNCHER", "1")
        time.sleep(2)

    def observe(self, directory, index):
        if not self.foreground():
            raise DeviceError("Target not foreground; refusing capture outside QA app")
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        png = self.command("exec-out", "screencap", "-p")
        if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) < 32:
            raise DeviceError("Invalid screenshot")
        xml, nodes = self.hierarchy(directory)
        shot, tree = directory / ("%03d.png" % index), directory / ("%03d.xml" % index)
        # Raw hierarchy can contain sensitive data; stored only in private workspace.
        shot.write_bytes(png)
        tree.write_bytes(xml)
        if self.trace_path:
            width, height = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
            self.note("screen", str(tree), width, height)
        return {"screenshot": str(shot), "hierarchy": str(tree),
                "sha256": hashlib.sha256(png).hexdigest(),
                "hierarchy_sha256": hashlib.sha256(xml).hexdigest(), "nodes": nodes}

    def hierarchy(self, directory):
        # Unique device-side name; no deletion of global logcat or app data.
        remote = "/data/local/tmp/local-qa-" + hashlib.sha256(str(directory).encode()).hexdigest()[:16] + ".xml"
        self.command("shell", "rm", "-f", remote)
        try:
            self.command("shell", "uiautomator", "dump", remote)
            xml = self.command("exec-out", "cat", remote)
        finally:
            self.command("shell", "rm", "-f", remote)
        if not self.foreground():
            raise DeviceError("Target lost focus during observation")
        if len(xml) > 8 * 1024 * 1024 or b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
            raise DeviceError("Unsafe UI hierarchy")
        try:
            root = ET.fromstring(xml)
        except ET.ParseError as exc:
            raise DeviceError("Malformed UI hierarchy") from exc
        if root.tag != "hierarchy":
            raise DeviceError("Invalid hierarchy")
        nodes = []
        for node in root.iter("node"):
            # Do not send keyboard or other application text to the model.
            if node.get("package") != self.package:
                continue
            nodes.append({key: node.get(key, "") for key in
                          ("text", "resource-id", "content-desc", "bounds", "clickable", "enabled")})
        if not nodes:
            raise DeviceError("No target nodes found")
        return xml, nodes

    def act(self, action, observation):
        kind = action.get("action")
        if not self.foreground():
            raise DeviceError("Target app is not foreground")
        if kind in ("tap", "double_tap"):
            target = action.get("target")
            if not isinstance(target, str) or not target:
                raise DeviceError("Empty selector")
            matches = [n for n in observation["nodes"] if target in
                       (n["text"], n["resource-id"], n["content-desc"]) and n["enabled"] == "true"]
            if len(matches) != 1:
                raise DeviceError("Selector must identify exactly one enabled node")
            bounds = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", matches[0]["bounds"])
            if not bounds:
                raise DeviceError("Invalid bounds")
            x1, y1, x2, y2 = map(int, bounds.groups())
            if not (x2 > x1 and y2 > y1):
                raise DeviceError("Invalid bounds")
            with Path(observation["screenshot"]).open("rb") as src:
                header = src.read(24)
            width, height = int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")
            if x2 > width or y2 > height:
                raise DeviceError("Selector outside captured display")
            # Claude may have spent seconds reasoning while the UI changed.
            _, fresh = self.hierarchy(Path(observation["hierarchy"]).parent)
            current = [n for n in fresh if target in (n["text"], n["resource-id"], n["content-desc"])
                       and n["enabled"] == "true"]
            if current != matches:
                raise DeviceError("Target changed while waiting for the model")
            x, y = str((x1+x2)//2), str((y1+y2)//2)
            extra = (";", "input", "tap", x, y) if kind == "double_tap" else ()
            self.command("shell", "input", "tap", x, y, *extra)
        elif kind == "type":
            text = action.get("text", "")
            # No shell metacharacters; international typing deferred to upstream adapter.
            if not isinstance(text, str) or not re.fullmatch(r"[A-Za-z0-9 @._+-]{1,120}", text):
                raise DeviceError("Unsupported test text")
            self.command("shell", "input", "text", text.replace(" ", "%s"))
        elif kind == "back":
            if self.trace_path:
                keyboard = self.command("shell", "dumpsys", "input_method")
                if b"mInputShown=true" in keyboard:
                    self.note("keyboard", "shown")
                elif b"mInputShown=false" in keyboard:
                    self.note("keyboard", "hidden")
            self.command("shell", "input", "keyevent", "KEYCODE_BACK")
        elif kind == "relaunch":
            self.relaunch()
        elif kind == "wait":
            time.sleep(2)
        elif kind in ("scroll_down", "scroll_up"):
            sizes = self.command("shell", "wm", "size").decode()
            match = re.findall(r"(\d+)x(\d+)", sizes)
            if not match:
                raise DeviceError("Unknown display size")
            w, h = map(int, match[-1])
            y1, y2 = (h*3//4, h//4) if kind == "scroll_down" else (h//4, h*3//4)
            self.command("shell", "input", "swipe", str(w//2), str(y1), str(w//2), str(y2), "400")
        else:
            raise DeviceError("Unsupported action")
        time.sleep(0.5)


def assertion_result(assertion, observation):
    """Independent, deterministic UI assertions. Unsupported semantics are not PASS."""
    if not isinstance(assertion, dict):
        return None
    kind, value = assertion.get("kind"), assertion.get("value")
    if not isinstance(value, str) or not value.strip():
        return None
    fields = {"text_present": "text", "text_absent": "text",
              "id_present": "resource-id", "id_absent": "resource-id"}
    if kind not in fields or not observation.get("nodes"):
        return None
    present = any(n.get(fields[kind]) == value for n in observation["nodes"])
    return not present if kind.endswith("_absent") else present
