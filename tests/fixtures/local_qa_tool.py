"""Deterministic subprocess double for local QA tests. Never contacts an Android device or AI."""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import time
import zlib

root = Path(os.environ["QA_FIXTURES"])
tool = Path(sys.argv[0]).name
args = sys.argv[1:]
package = "com.demo.qa"


def chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)


def respond(result):
    print(json.dumps(dict(type="result", result=json.dumps(result))))


def claude():
    assert "--tools" in args and args[args.index("--tools") + 1] == ""
    prompt = sys.stdin.read()
    if "--input-format" in args:
        prompt = json.loads(prompt)["message"]["content"][1]["text"]
    d = json.loads(prompt.split("\nDATA:\n", 1)[1])
    if "plan" in d:
        respond({"cases": [dict(id=c["id"], status="SUPPORTED", reason="Fixture")
                           for c in d["plan"]["cases"]]})
    elif "case" in d:
        first = not d["history"]
        if (root / "pause").exists():
            (root / "waiting").touch()
            time.sleep(90)
        respond(dict(action="tap" if first else "finish", target="Go" if first else "", text="",
                     observation_id=d["observation_id"], observed="Go" if first else "Done",
                     uncertainty="", reason="Fixture"))
    else:
        expected = [dict(kind="text_present", value="Done")]
        cases = [dict(id=f"TC-{i}", title="Tap Go", expected="Done", group="edge",
                      priority="P0", preconditions=[], steps=["Tap Go"], assertions=expected,
                      precondition_assertions=[dict(kind="text_present", value="Go")],
                      step_contracts=[dict(action="tap", target="Go", assertions=expected)],
                      source_refs=d.get("selected_sources", []), rule_quote=d["description"][:60])
                 for i in range(1, min(2, d["max_cases"]) + 1)]
        respond(dict(cases=cases, applicability=[dict(source_id=c["id"], decision="MATCH", reason="Fixture")
                                                for c in d["candidates"]]))


def adb():
    with (root / "adb.log").open("a") as out:
        out.write(json.dumps(args) + "\n")
    installed = root / "installed"
    clicked = root / "clicked"
    if args == ["devices", "-l"]:
        print("List of devices attached\nemulator-5554 device model:Pixel_7\ntest-usb unauthorized")
        return
    assert args[:2] == ["-s", "emulator-5554"]
    cmd = args[2:]
    if cmd == ["get-state"]:
        print("device")
    elif cmd[0] == "install":
        installed.write_text(hashlib.sha256(Path(cmd[-1]).read_bytes()).hexdigest())
        print("Success")
    elif cmd[:2] == ["shell", "getprop"]:
        print("1")
    elif cmd[:3] == ["shell", "pm", "list"]:
        if installed.exists():
            print("package:" + package)
    elif cmd[:3] == ["shell", "pm", "path"]:
        if installed.exists():
            print("package:/data/app/demo/base.apk")
    elif cmd[:2] == ["shell", "sha256sum"]:
        print(installed.read_text(), cmd[-1])
    elif cmd[:2] == ["shell", "dumpsys"]:
        print("mCurrentFocus=Window{ u0 %s/.MainActivity}" % package)
    elif cmd[:2] == ["shell", "monkey"]:
        clicked.unlink(missing_ok=True)
    elif cmd[:2] == ["exec-out", "screencap"]:
        sys.stdout.buffer.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 32, 32, 8, 2, 0, 0, 0))
                                + chunk(b"IDAT", zlib.compress((b"\x00" + b"\x00\xb0\x80"*32)*32)) + chunk(b"IEND", b""))
    elif cmd[:2] == ["exec-out", "cat"]:
        print('<hierarchy><node package="%s" text="%s" enabled="true" clickable="true" '
              'bounds="[0,0][32,32]"/></hierarchy>' % (package, "Done" if clicked.exists() else "Go"))
    elif cmd[:3] == ["shell", "input", "tap"]:
        assert cmd[3:] == ["16", "16"]
        clicked.touch()
    elif cmd[1] not in ("rm", "uiautomator", "am"):
        raise AssertionError(cmd)


if tool == "claude":
    claude()
elif tool == "aapt":
    print("package: name='com.demo.qa' versionCode='42' versionName='1.0'")
else:
    adb()
