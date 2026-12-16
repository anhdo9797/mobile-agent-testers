"""Host-mediated skill activation for the restricted Claude adapter."""
import hashlib
import json
from pathlib import Path
import re
import time

ROOT = Path(__file__).resolve().parent / "qa_skills"
# Closed allowlist; never load paths supplied by model output or project data.
REFERENCES = {
    "feature-analysis": ("applicability.md",),
    "test-design": ("techniques.md", "contracts.md"),
    "android-testing": (),
    "monetization-testing": ("scenarios.md",),
    "test-plan-review": ("gates.md",),
    "evidence-validation": ("oracles.md",),
    "execution": ("execution-playbook.md",),
    "bug-reproduction": ("triage.md",),
}
MAX_FILE_BYTES = 24000
MAX_BUNDLE_BYTES = 80000


def skill_names(phase, monetization=False, regression=False):
    if phase == "plan":
        return ("feature-analysis", "test-design", "android-testing") + (
            ("monetization-testing",) if monetization else ())
    if phase == "review":
        return ("test-plan-review", "evidence-validation")
    if phase == "execution":
        return ("android-testing", "execution", "evidence-validation") + (
            ("bug-reproduction",) if regression else ())
    raise ValueError("Unknown skill phase")


def _read(path, root):
    path = path.resolve(strict=True)
    if root not in path.parents or not path.is_file():
        raise ValueError("Skill resource outside approved root")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("Skill file exceeds context budget: " + path.name)
    data = path.read_bytes()
    return data.decode("utf-8"), {
        "path": str(path.relative_to(root)),
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
    }


def load_skills(names, phase, root=None):
    root = Path(root if root is not None else ROOT).resolve(strict=True)
    if phase not in ("plan", "review", "execution"):
        raise ValueError("Unknown skill phase")
    parts, records = [], []
    seen = set()
    for name in names:
        if name not in REFERENCES or name in seen:
            raise ValueError("Unknown or duplicate skill: " + str(name))
        seen.add(name)
        entry, record = _read(root / name / "SKILL.md", root)
        # Our packages use a constrained YAML header; no third-party parser needed.
        if not entry.startswith("---\n") or "\n---\n" not in entry[4:]:
            raise ValueError("Missing skill frontmatter: " + name)
        header, body = entry[4:].split("\n---\n", 1)
        if not re.search(r"^name: " + re.escape(name) + r"$", header, re.M):
            raise ValueError("Skill name mismatch: " + name)
        if not re.search(r"^description:\s*\S+", header, re.M) or not body.strip():
            raise ValueError("Incomplete skill: " + name)
        parts.append("## Activated skill: " + name + "\n" + body.strip())
        records.append(record)
        references = REFERENCES[name]
        if name == "android-testing":
            references = ("action-playbook.md",) if phase == "execution" else ("risk-matrix.md",)
        for ref in references:
            # Only references linked from the owning entrypoint may be loaded.
            if "(references/" + ref + ")" not in body:
                raise ValueError("Unlinked skill reference: " + name + "/" + ref)
            value, record = _read(root / name / "references" / ref, root)
            parts.append("### Reference: " + name + "/" + ref + "\n" + value.strip())
            records.append(record)
    result = "\n\n".join(parts)
    if len(result.encode("utf-8")) > MAX_BUNDLE_BYTES:
        raise ValueError("Selected skill context exceeds budget")
    return result, records


def fingerprint(names, phase, root=None):
    _, records = load_skills(names, phase, root=root)
    return hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()


def record_activation(run, phase, records):
    # No prompts, screen content, account details or model output in this log.
    with (Path(run) / "skill-usage.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"time": time.time(), "phase": phase, "resources": records},
                           ensure_ascii=False) + "\n")


def validate_action_decision(value, observation_id):
    """Require evidence linkage to the current host observation, not model PASS."""
    if not isinstance(value, dict):
        raise ValueError("Action must be object")
    if value.get("observation_id") != observation_id:
        raise ValueError("Action refers to missing or stale observation")
    if value.get("action") not in ("tap", "double_tap", "type", "back", "relaunch",
                                  "wait", "scroll_down", "scroll_up", "finish", "blocked"):
        raise ValueError("Unsupported action proposal")
    for key in ("observed", "reason"):
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise ValueError("Missing observed evidence or reason")
    for key in ("target", "text", "uncertainty"):
        if not isinstance(value.get(key), str):
            raise ValueError("Invalid action field: " + key)
    return value


def collect_suspicions(run, attempt, case_id):
    """Recover all recorded model uncertainties, including interrupted attempts.

    A corrupt or missing record is not proof of no uncertainty; flag corruption.
    Only read host-owned journals inside the run's evidence tree.
    """
    root = (Path(run) / "evidence").resolve()
    path = (Path(attempt) / "agent-decisions.jsonl").resolve()
    if root not in path.parents or path.parent.parent.name != case_id:
        return ["- %s: invalid attempt evidence path" % case_id]
    if not path.exists():
        return []
    out = []
    try:
        if path.stat().st_size > 8 * 1024 * 1024:
            return ["- %s: decision log exceeds report limit; inspect journal" % case_id]
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                action = row["decision"]
                uncertainty = action["uncertainty"]
                if not isinstance(uncertainty, str):
                    raise ValueError("Invalid uncertainty")
                if uncertainty.strip():
                    observed = str(action.get("observed", ""))
                    note = "- %s [%s]: %s (observed: %s)" % (
                        case_id, row.get("observation_id", "?"), uncertainty, observed)
                    out.append(note.replace("\n", " "))
            except (KeyError, TypeError, ValueError, AttributeError):
                out.append("- %s: incomplete decision journal; inspect evidence" % case_id)
    except OSError:
        out.append("- %s: cannot read decision journal" % case_id)
    return list(dict.fromkeys(out))
