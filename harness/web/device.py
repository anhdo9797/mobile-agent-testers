"""Preflight and package installation for one explicitly selected QA target."""
import re
import subprocess

from ..android import DeviceError
from ..quota import atomic_json
from ..cli import load
from .inputs import digest, SERIAL, PACKAGE


def adb(*args, timeout=20):
    result = subprocess.run(["adb", *args], capture_output=True, timeout=timeout)
    out = result.stdout.decode("utf-8", "replace").strip()
    if result.returncode:
        reason = re.search(r"INSTALL_[A-Z0-9_]+", out + result.stderr.decode(errors="replace"))
        raise DeviceError(reason.group() if reason else "ADB thất bại. Kiểm tra kết nối và quyền USB.")
    return out


def devices(allowed):
    rows = []
    for line in adb("devices", "-l").splitlines():
        parts = line.split()
        if len(parts) < 2 or not SERIAL.fullmatch(parts[0]) or line.startswith("List of devices"):
            continue
        serial, state = parts[:2]
        model = next((s[6:] for s in parts if s.startswith("model:")), "")
        emulator = serial.startswith("emulator-")
        rows.append(dict(serial=serial, model=model, state=state, physical=not emulator,
                         available=state == "device" and (emulator or serial in allowed)))
    return rows


def check_device(serial, physical, config):
    if not SERIAL.fullmatch(serial):
        raise DeviceError("Serial không hợp lệ.")
    allowed = config.get("android", {}).get("allowed_physical_serials", [])
    if not any(d["serial"] == serial and d["available"] for d in devices(allowed)):
        raise DeviceError("Máy chưa sẵn sàng. Kiểm tra adb devices và danh sách máy QA được phép.")
    if physical:
        if serial not in allowed:
            raise DeviceError("Máy thật chưa được cho phép trong cấu hình riêng.")
    elif not serial.startswith("emulator-") or adb("-s", serial, "shell", "getprop", "ro.kernel.qemu") != "1":
        raise DeviceError("Cần emulator hoặc máy QA thật đã được cho phép.")


def installed_path(serial, package):
    # pm path returns nonzero for a missing app. Distinguish that from ADB failure.
    packages = adb("-s", serial, "shell", "pm", "list", "packages", package).splitlines()
    if "package:" + package not in packages:
        return None
    paths = adb("-s", serial, "shell", "pm", "path", package).splitlines()
    if len(paths) != 1 or not re.fullmatch(r"package:/[a-zA-Z0-9_./=+~-]+\.apk", paths[0]):
        raise DeviceError("Chỉ hỗ trợ bản QA độc lập, không ghi đè ứng dụng dạng split.")
    return paths[0][8:]


def prepare(run, spec, config):
    serial = spec["serial"]
    check_device(serial, spec["physical"], config)
    apk = spec["apk"]
    package = apk["package"]
    if not PACKAGE.fullmatch(package):
        raise DeviceError("Package không hợp lệ.")
    source = run / "app.apk"
    if digest(source) != apk["sha256"]:
        raise DeviceError("APK thay đổi sau khi tạo phiên.")
    previous = installed_path(serial, package)
    receipt = run / "install.json"
    if receipt.exists():
        record = load(receipt)
        if record.get("serial") != serial or record.get("sha256") != apk["sha256"] or not previous:
            raise DeviceError("Trạng thái cài đặt chưa rõ. Kiểm tra máy và tạo phiên mới.")
    else:
        if previous and not spec["replace"]:
            raise DeviceError("Package đã có trên máy. Chỉ bật cập nhật nếu đây là bản QA riêng.")
        # An interrupted install is never blindly retried, even after a server restart.
        atomic_json(receipt, {"serial": serial, "sha256": apk["sha256"], "verified": False})
        flags = ["-r"] if previous else []
        out = adb("-s", serial, "install", *flags, str(source), timeout=240)
        if "Success" not in out.splitlines():
            raise DeviceError("ADB chưa xác nhận cài đặt thành công.")
    installed = installed_path(serial, package)
    if not installed:
        raise DeviceError("Không tìm thấy package sau cài đặt.")
    checksum = adb("-s", serial, "shell", "sha256sum", installed, timeout=120).split()
    if not checksum or checksum[0] != apk["sha256"]:
        raise DeviceError("Không xác minh được SHA-256 của APK trên máy. Dừng để tránh test sai build.")
    atomic_json(receipt, {"serial": serial, "sha256": apk["sha256"], "verified": True})
