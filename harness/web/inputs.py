"""Local parsers. Files are data, never executable commands or model instructions."""
import csv
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

from ..knowledge import normalize, sanitize, taxonomy

MB = 1024 * 1024
SIZES = {"apk": 1024 * MB, "prd": 20 * MB, "csv": 5 * MB}
SUFFIXES = {"apk": {".apk"}, "prd": {".pdf", ".docx", ".md", ".txt"}, "csv": {".csv"}}
PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
SERIAL = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}")
COLUMNS = ("id", "feature", "title", "steps", "expected", "actual", "priority", "tags", "preconditions")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(MB), b""):
            h.update(block)
    return h.hexdigest()


def save_stream(stream, size, target, kind):
    if target.suffix.lower() not in SUFFIXES[kind] or not 0 < size <= SIZES[kind]:
        raise ValueError("Sai định dạng hoặc dung lượng tệp vượt giới hạn.")
    with target.open("xb") as out:
        while size:
            block = stream.read(min(size, MB))
            if not block:
                raise ValueError("Tải lên bị gián đoạn.")
            out.write(block)
            size -= len(block)


def sdk_paths():
    roots = [Path(os.environ[k]) for k in ("ANDROID_HOME", "ANDROID_SDK_ROOT") if os.environ.get(k)]
    roots.extend([Path.home() / "Library/Android/sdk", Path.home() / "Android/Sdk"])
    paths = []
    for root in roots:
        paths.extend([root / "platform-tools", root / "cmdline-tools/latest/bin"])
        paths.extend(sorted((root / "build-tools").glob("*"), reverse=True))
    return [str(p.resolve()) for p in paths if p.is_dir() and p.is_absolute()]


def apk_tool():
    return next((t for t in ("aapt", "aapt2", "apkanalyzer") if shutil.which(t)), None)


def inspect_apk(path):
    with zipfile.ZipFile(path) as z:
        if "AndroidManifest.xml" not in z.namelist() or len(z.infolist()) > 100000:
            raise ValueError("Cần một tệp APK độc lập có AndroidManifest.xml.")
    tool = apk_tool()
    if not tool:
        raise ValueError("Thiếu aapt/aapt2 hoặc apkanalyzer. Cài Android SDK Build-Tools và khởi động lại.")
    cmd = [tool, "apk", "summary"] if tool == "apkanalyzer" else [tool, "dump", "badging"]
    output = subprocess.run(cmd + [str(path)], capture_output=True, timeout=45)
    line = output.stdout.decode("utf-8", "replace").splitlines()
    if tool == "apkanalyzer":
        fields = line[0].split(maxsplit=2) if line else []
        package, code, version = (fields + ["", "", ""])[:3]
    else:
        header = next((s for s in line if s.startswith("package: ")), "")
        info = dict(re.findall(r"(\w+)='([^']*)'", header))
        package, code, version = [info.get(k, "") for k in ("name", "versionCode", "versionName")]
        if info.get("split"):
            raise ValueError("Hãy dùng APK universal, không dùng split APK.")
    if output.returncode or not PACKAGE.fullmatch(package) or not code.isdecimal():
        raise ValueError("Không đọc được package/versionCode. Kiểm tra lại bản build QA.")
    return {"package": package, "versionCode": code, "version": version[:120]}


def extract_docx(path):
    with zipfile.ZipFile(path) as z:
        entry = z.getinfo("word/document.xml")
        if entry.file_size > 12 * MB:
            raise ValueError("Nội dung DOCX quá lớn.")
        xml = z.read(entry).decode("utf-8-sig")
        if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
            raise ValueError("DOCX chứa khai báo XML không được hỗ trợ.")
        doc = ET.fromstring(xml)
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragraphs = []
    for p in doc.iter(ns + "p"):
        style = p.find(ns + "pPr/" + ns + "pStyle")
        heading = style is not None and style.get(ns + "val", "").lower().startswith("heading")
        paragraphs.append(("## " if heading else "") + "".join(n.text or "" for n in p.iter(ns + "t")))
    return "\n".join(paragraphs)


def extract_pdf(path):
    # Bound the parser in a separate process, including compressed-stream expansion.
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    resource.setrlimit(resource.RLIMIT_FSIZE, (4 * MB, 4 * MB))
    if sys.platform.startswith("linux"):
        resource.setrlimit(resource.RLIMIT_AS, (768 * MB, 768 * MB))
    if shutil.which("pdftotext"):
        os.execlp("pdftotext", "pdftotext", "-enc", "UTF-8", "-layout", str(path), "-")
    from pypdf import PdfReader
    for page in PdfReader(path).pages:
        print(page.extract_text())


def parse_prd(path):
    try:
        if path.suffix == ".docx":
            value = extract_docx(path)
        elif path.suffix == ".pdf":
            from importlib.util import find_spec
            if not shutil.which("pdftotext") and not find_spec("pypdf"):
                raise ValueError("Cần pdftotext (brew install poppler) hoặc pypdf để đọc PDF. Có thể dán văn bản.")
            import tempfile
            with tempfile.TemporaryFile() as out:
                result = subprocess.run([sys.executable, "-m", __package__ + ".inputs", str(path)],
                                        stdout=out, stderr=subprocess.DEVNULL, timeout=30)
                if result.returncode:
                    raise ValueError("Không đọc được PDF. Kiểm tra mã hóa, dung lượng hoặc dán nội dung.")
                out.seek(0)
                value = out.read().decode("utf-8")
        else:
            value = path.read_text(encoding="utf-8-sig")
    except (KeyError, ET.ParseError, UnicodeError, zipfile.BadZipFile) as exc:
        raise ValueError("Tệp hỏng hoặc sai định dạng. Dùng DOCX, PDF văn bản hoặc MD/TXT UTF-8.") from exc
    value = value.strip()
    if not value or "\x00" in value or len(value) > 500000:
        raise ValueError("PRD cần 1–500.000 ký tự. Với PDF ảnh, hãy OCR hoặc dán nội dung.")
    return analyze(sanitize(value))


def analyze(value):
    """Group source lines without generating requirements or silently truncating them."""
    parts, lines, start, length = [], [], 1, 0
    for i, line in enumerate(value.splitlines(), 1):
        if len(line) > 22000:
            raise ValueError("Một dòng PRD dài quá 22.000 ký tự. Hãy tách thành các đoạn.")
        heading = re.match(r"^\s*(?:#{1,6}\s+|\d+(?:\.\d+)*[.)]?\s+[A-ZĐÀ-Ỹ]|(?:feature|tính năng)\s*[:\-])", line, re.I)
        if lines and (heading or length + len(line) + 1 > 22000):
            parts.append((start, lines))
            lines, length, start = [], 0, i
        lines.append(line)
        length += len(line) + 1
    parts.append((start, lines))
    sections = []
    terms = taxonomy()
    for start, lines in parts:
        body = "\n".join(lines).strip()
        if not body:
            continue
        title = body.splitlines()[0].lstrip("# ")[:110]
        normalized = normalize(body)
        keys = [key for key, aliases in terms.items() if any(
            re.search(r"(?<!\w)" + re.escape(normalize(alias)) + r"(?!\w)", normalized) for alias in aliases)]
        rules = [{"line": i, "quote": s.strip()} for i, s in enumerate(lines, start)
                 if re.search(r"\b(must|shall|should|when|if|then|required|phải|khi|nếu|không|tối đa|ít nhất|AC\d*)\b|\d+\s*(?:%|giây|phút|ký tự)", s, re.I)]
        sections.append({"title": title, "line": start, "body": body, "features": keys, "rules": rules})
    return sections


def csv_headers(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        fields = next(csv.reader(f), [])
    if not fields or len(fields) > 80 or len(fields) != len(set(fields)) or any(
            not s.strip() or len(s) > 120 for s in fields):
        raise ValueError("CSV cần một dòng tiêu đề với các tên cột riêng biệt.")
    return fields


if __name__ == "__main__":
    extract_pdf(Path(sys.argv[1]))
