"""Local JSONL knowledge store and rebuildable multilingual FTS5 index."""
import csv
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

RESOURCES = Path(__file__).parent / "resources"



def normalize(text):
    text = str(text).lower().replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", text)
                   if unicodedata.category(c) != "Mn")


def taxonomy():
    return json.loads((RESOURCES / "features.json").read_text(encoding="utf-8"))


def canonical_feature(value):
    raw = normalize(value).strip()
    for key, aliases in taxonomy().items():
        if raw == key or raw in {normalize(a) for a in aliases}:
            return key
    return raw


def expanded_query(query, feature=""):
    q = normalize(query)
    feature = canonical_feature(feature)
    additions = []
    for key, aliases in taxonomy().items():
        terms = [normalize(a) for a in aliases]
        if key == feature or (feature and key.startswith(feature + ".")) or any(
                re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", q) for a in terms):
            additions.extend([key] + terms)
    return " ".join([q] + additions)


def sanitize(value):
    """Best-effort text redaction, not a DLP/security guarantee."""
    if isinstance(value, dict):
        return {k: ("[REDACTED]" if re.search(r"password|secret|token|api.?key|credential", k, re.I)
                    else sanitize(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize(v) for v in value]
    if not isinstance(value, str):
        return value
    value = re.sub(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", "[EMAIL]", value)
    value = re.sub(r"(?<!\w)(?:\+?\d[ .()-]?){10,15}(?!\w)", "[NUMBER]", value)
    value = re.sub(r"(?i)\b(?:bearer\s+|(?:api[_ -]?key|password|secret|token)\s*[:=]\s*)[^\s,;]+", "[SECRET]", value)
    return value


def rows(path):
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError("Expected object")
                yield value
            except ValueError as e:
                raise ValueError("%s:%d: %s" % (path, number, e)) from e


def append_rows(path, records):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Refuse silent overwrites. Import to a new file, then rebuild index.
    with path.open("x", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def import_csv(source, target, project, mapping, kind="testcase"):
    """mapping: canonical name -> column heading. Inputs must be sanitized first."""
    if kind not in ("testcase", "bug"):
        raise ValueError("Unsupported import kind")
    required = {"id", "feature", "title"}
    if not required.issubset(mapping):
        raise ValueError("Mapping needs id, feature and title")
    records = []
    with Path(source).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not set(mapping.values()).issubset(reader.fieldnames or []):
            raise ValueError("Unknown CSV column in mapping")
        seen = set()
        for row in reader:
            record = {key: (row[column] or "").strip() for key, column in mapping.items()}
            if any(not record[key] for key in required):
                raise ValueError("Empty ID, feature or title")
            record["id"] = project + ":" + record["id"]
            if record["id"] in seen:
                raise ValueError("Duplicate ID " + record["id"])
            seen.add(record["id"])
            record["feature_raw"] = record["feature"]
            record["feature"] = canonical_feature(record["feature"])
            record.update(project=project, kind=kind, schema_version=1,
                          verification_status="imported")
            records.append(sanitize(record))
    append_rows(target, records)
    return len(records)


def build_index(kb_dir, db, include_seed=False):
    files = sorted(Path(kb_dir).rglob("*.jsonl"))
    if include_seed:
        files.append(RESOURCES / "bug-patterns.jsonl")
    db = Path(db)
    db.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with sqlite3.connect(str(db)) as con:
        # Transactional rebuild; invalid source data rolls back.
        con.execute("BEGIN")
        con.execute("DROP TABLE IF EXISTS knowledge")
        con.execute("DROP TABLE IF EXISTS identifiers")
        con.execute("CREATE TABLE identifiers(id TEXT PRIMARY KEY)")
        con.execute("CREATE VIRTUAL TABLE knowledge USING fts5(id UNINDEXED, feature, kind UNINDEXED, body, payload UNINDEXED, tokenize='unicode61 remove_diacritics 2')")
        for path in files:
            for r in rows(path):
                if any(not isinstance(r.get(k), str) or not r[k].strip()
                       for k in ("id", "feature", "title", "kind")):
                    raise ValueError("Missing id, feature, title or kind in " + str(path))
                r = sanitize(r)
                r["feature"] = canonical_feature(r["feature"])
                con.execute("INSERT INTO identifiers VALUES (?)", (r["id"],))
                payload = json.dumps(r, ensure_ascii=False)
                con.execute("INSERT INTO knowledge VALUES (?, ?, ?, ?, ?)",
                            (r["id"], normalize(r["feature"]), r["kind"],
                             expanded_query(payload, r["feature"]), payload))
                count += 1
    return count


def search(db, query, feature="", limit=30):
    if not 1 <= limit <= 100:
        raise ValueError("limit must be 1..100")
    words = list(dict.fromkeys(re.findall(r"\w+", expanded_query(query, feature))))[:80]
    # FTS expression is constructed from tokens, never user-supplied query syntax.
    match = " OR ".join('"' + token + '"' for token in words)
    feature = canonical_feature(feature)
    with sqlite3.connect(str(db)) as con:
        if match:
            sql = """SELECT payload, bm25(knowledge) AS score FROM knowledge
                     WHERE knowledge MATCH ?
                     ORDER BY CASE WHEN feature=? OR feature LIKE ? THEN 0 ELSE 1 END, score
                     LIMIT ?"""
            result = con.execute(sql, (match, feature, feature + ".%", limit))
        else:
            result = con.execute("SELECT payload, 0 FROM knowledge WHERE feature=? OR feature LIKE ? LIMIT ?",
                                 (feature, feature + ".%", limit))
        return [dict(json.loads(payload), retrieval_score=score) for payload, score in result]
