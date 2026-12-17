"""Versioned project inputs and immutable per-run selections outside the checkout."""
from pathlib import Path
import itertools
import os
import re
import shutil
import tempfile
import time
import uuid

from ..cli import home_dir, load
from ..knowledge import RESOURCES, build_index, import_csv, rows, search, sanitize
from ..quota import atomic_json
from .inputs import COLUMNS, SUFFIXES, csv_headers, digest, inspect_apk, parse_prd, save_stream
from .device import check_device

ID = re.compile(r"[0-9a-f]{32}")
LIMITS = {"max_cases": (1, 30), "max_actions_per_case": (1, 40), "agent_timeout_seconds": (15, 900)}
ACTIVE = {"STARTING", "INSTALLING", "INSPECTING", "PLANNING", "REVIEWING", "RUNNING"}


def label(value, maximum=100):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum or not value.isprintable():
        raise ValueError("Tên hoặc trường nhập không hợp lệ.")
    return value.strip()


def bounded(data, key, default):
    value = data.get(key, default)
    low, high = LIMITS[key]
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{key} cần là số nguyên từ {low} đến {high}.")
    return value


def existing(parent, key):
    if not isinstance(key, str) or not ID.fullmatch(key):
        raise ValueError("ID không hợp lệ.")
    path = parent / key
    if path.is_symlink() or not path.is_dir():
        raise ValueError("Không tìm thấy dữ liệu.")
    return path


def new_id():
    return uuid.uuid4().hex


def pin(source, destination):
    # Inputs are immutable after import and never linked to user-owned source paths.
    try:
        os.link(source, destination)
    except OSError:
        shutil.copyfile(source, destination)


class Projects:
    def __init__(self, home, config):
        self.root = home_dir(home) / "web"
        self.config = config
        self.projects = self.root / "projects"
        self.runs = self.root / "runs"
        for folder in (self.projects, self.runs):
            folder.mkdir(parents=True, exist_ok=True, mode=0o700)

    def project(self, key):
        return existing(self.projects, key)

    def run(self, key):
        return existing(self.runs, key)

    def save(self, data):
        name = label(data.get("name"))
        key = data.get("project")
        if key:
            path = self.project(key)
            meta = load(path / "project.json")
        else:
            key = new_id()
            path = self.projects / key
            (path / "assets").mkdir(parents=True)
            (path / "kb").mkdir()
            meta = dict(id=key, created=time.time())
        meta["name"] = name
        atomic_json(path / "project.json", meta)
        return meta

    def overview(self):
        projects = [load(p) for p in self.projects.glob("*/project.json")]
        runs = [load(p) for p in self.runs.glob("*/status.json")]
        return dict(projects=sorted(projects, key=lambda p: -p["created"]),
                    runs=sorted(runs, key=lambda r: -r["created"]))

    def detail(self, key):
        path = self.project(key)
        assets = [load(p) for p in path.glob("assets/*/meta.json")]
        return dict(assets=sorted(assets, key=lambda a: -a["created"]))

    def asset(self, path, key, kind):
        folder = existing(path / "assets", key)
        meta = load(folder / "meta.json")
        if meta["kind"] != kind:
            raise ValueError("Sai loại dữ liệu.")
        return folder, meta

    def upload(self, key, kind, name, stream, size):
        path = self.project(key)
        if kind not in SUFFIXES:
            raise ValueError("Loại tệp không hợp lệ.")
        name = label(Path(name).name, 255)
        uid = new_id()
        with tempfile.TemporaryDirectory(dir=path) as temp:
            folder = Path(temp)
            target = folder / ("input" + Path(name).suffix.lower())
            save_stream(stream, size, target, kind)
            info = dict(id=uid, name=name, kind=kind, created=time.time(), size=size, sha256=digest(target))
            if kind == "apk":
                info.update(inspect_apk(target))
            elif kind == "prd":
                sections = parse_prd(target)
                if not sections:
                    raise ValueError("Không có văn bản trong PRD.")
                atomic_json(folder / "sections.json", sections)
                info["count"] = len(sections)
            else:
                info["columns"] = csv_headers(target)
            atomic_json(folder / "meta.json", info)
            folder.rename(path / "assets" / uid)
        return info

    def from_path(self, data):
        source = Path(label(data["path"], 4096)).expanduser()
        if not source.is_absolute() or source.suffix.lower() != ".apk" or not source.is_file():
            raise ValueError("Chọn đường dẫn tuyệt đối tới một tệp .apk trên máy chạy dashboard.")
        with source.open("rb") as f:
            return self.upload(data["project"], "apk", source.name, f, os.fstat(f.fileno()).st_size)

    def sections(self, key, asset):
        folder, _ = self.asset(self.project(key), asset, "prd")
        return load(folder / "sections.json")

    def kb(self, data):
        path = self.project(data["project"])
        db = path / "index.sqlite"
        kb = path / "kb"
        if data.get("asset"):
            folder, meta = self.asset(path, data["asset"], "csv")
            target = kb / (meta["id"] + ".jsonl")
            if data.get("exclude") is True:
                target.unlink(missing_ok=True)
                meta.pop("imported", None)
            else:
                mapping = data["mapping"]
                if not isinstance(mapping, dict) or not set(mapping).issubset(COLUMNS):
                    raise ValueError("Cột nhập không hợp lệ.")
                with tempfile.TemporaryDirectory(dir=path) as temp:
                    out = Path(temp) / "import.jsonl"
                    count = import_csv(folder / "input.csv", out, meta["id"], mapping, data["kind"])
                    if not count or count > 10000:
                        raise ValueError("Mỗi CSV cần có từ 1 đến 10.000 dòng.")
                    out.replace(target)
                meta["imported"] = dict(count=count, kind=data["kind"], mapping=mapping)
            atomic_json(folder / "meta.json", meta)
        count = build_index(kb, db, include_seed=True)
        query = str(data.get("query", ""))[:300].strip()
        if query:
            matches = search(db, query, limit=50)
        else:
            files = list(sorted(kb.glob("*.jsonl"))) + [RESOURCES / "bug-patterns.jsonl"]
            matches = list(itertools.islice((r for p in files for r in rows(p)), 50))
        return {"count": count, "items": matches}

    def create_run(self, data):
        path = self.project(data["project"])
        mode = data.get("mode")
        if mode not in ("requirements", "explore", "regression"):
            raise ValueError("Chọn chế độ kiểm thử.")
        feature = label(data.get("feature", "navigation"), 160)
        execute = data.get("execute") is True
        config = dict(self.config)
        for key in LIMITS:
            config[key] = bounded(data, key, config[key])
        model = data.get("model", config["model"])
        if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}", model):
            raise ValueError("Tên model không hợp lệ.")
        config["model"] = model
        if not shutil.which(config["claude_binary"]):
            raise ValueError("Không tìm thấy Claude CLI. Mở terminal có lệnh claude và chạy lại dashboard.")
        spec = dict(mode=mode, feature=feature, execute=execute, project=path.name,
                    project_name=load(path / "project.json")["name"],
                    settings={k: config[k] for k in (*LIMITS, "model")})
        parent = None
        if data.get("plan"):
            parent = self.run(data["plan"])
            old = load(parent / "spec.json")
            if not execute or old["project"] != path.name or load(parent / "status.json")["state"] != "PLANNED":
                raise ValueError("Chỉ dùng lại được kế hoạch đã duyệt của cùng dự án.")
            spec.update(old, execute=True, plan=parent.name)
            config.update(old["settings"])
            mode, feature = old["mode"], old["feature"]
            description = (parent / "requirements.txt").read_text(encoding="utf-8")
        else:
            description = self.context(path, data, spec)
            spec["grounded"] = bool(description)
        if execute:
            if data.get("qa") is not True:
                raise ValueError("Cần xác nhận bản QA và dữ liệu thử.")
            apk, spec["apk"] = self.asset(path, data.get("apk"), "apk")
            serial = label(data.get("serial"), 128)
            physical = data.get("physical") is True
            check_device(serial, physical, config)
            spec.update(serial=serial, physical=physical, replace=data.get("replace") is True)
        if not execute and mode == "explore":
            raise ValueError("Khám phá cần APK và thiết bị để quan sát màn hình.")
        key = new_id()
        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            folder = Path(temp)
            kb = folder / "kb"
            kb.mkdir()
            for file in ((parent or path) / "kb").glob("*.jsonl"):
                pin(file, kb / file.name)
            if parent:
                for name in ("plan.json", "plan-review.json", "test-plan.csv", "test-plan.jsonl",
                             "applicability.json", "skill-usage.jsonl"):
                    shutil.copyfile(parent / name, folder / name)
            elif mode == "regression":
                ids = data.get("sources")
                if not isinstance(ids, list) or not 1 <= len(ids) <= min(config["max_cases"], config["retrieval_limit"]):
                    raise ValueError("Chọn case hoặc bug từ thư viện, trong giới hạn số case và số nguồn.")
                available = {r["id"] for file in kb.glob("*.jsonl") for r in rows(file)}
                if not all(isinstance(i, str) and i in available for i in ids):
                    raise ValueError("Nguồn hồi quy không thuộc dự án.")
                spec["sources"] = list(dict.fromkeys(ids))
            if execute:
                pin(apk / "input.apk", folder / "app.apk")
            (folder / "requirements.txt").write_text(description, encoding="utf-8")
            atomic_json(folder / "spec.json", spec)
            atomic_json(folder / "config.json", config)
            atomic_json(folder / "status.json", dict(id=key, project=path.name, feature=feature,
                        created=time.time(), state="STARTING", mode=mode, execute=execute))
            folder.rename(self.runs / key)
        return key

    def context(self, path, data, spec):
        mode = spec["mode"]
        context = []
        if mode != "explore" and data.get("prd"):
            _, spec["prd"] = self.asset(path, data["prd"], "prd")
            sections = self.sections(path.name, data["prd"])
            selected = data.get("sections")
            if not isinstance(selected, list) or not selected or any(
                    type(i) is not int or i < 0 or i >= len(sections) for i in selected):
                raise ValueError("Chọn ít nhất một mục PRD.")
            spec["sections"] = sorted(set(selected))
            for i in spec["sections"]:
                context.append(sections[i]["body"])
        note = data.get("note", "")
        if not isinstance(note, str) or len(note) > 24000:
            raise ValueError("Mô tả quá dài.")
        if mode != "explore" and note.strip():
            context.append(sanitize(note.strip()))
        description = "\n\n".join(context)
        if mode == "requirements" and not description:
            raise ValueError("Chọn PRD hoặc dán yêu cầu cần kiểm thử.")
        if len(description) > 24000:
            raise ValueError("Phạm vi vượt 24.000 ký tự. Bỏ bớt mục PRD hoặc tách thành phiên khác.")
        return description
