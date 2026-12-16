"""Local JSONL knowledge store and rebuildable multilingual FTS5 index."""
import csv
import json
from pathlib import Path
import re
import sqlite3
import unicodedata


def normalize(text):
    text = str(text).lower().replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", text)
                   if unicodedata.category(c) != "Mn")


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


def import_csv(source, target, project, mapping):
    """mapping: canonical name -> column heading. Inputs must be sanitized first."""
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
            record.update(project=project, kind="testcase", schema_version=1,
                          verification_status="imported")
            records.append(record)
    append_rows(target, records)
    return len(records)


def build_index(kb_dir, db):
    files = sorted(Path(kb_dir).rglob("*.jsonl"))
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
                con.execute("INSERT INTO identifiers VALUES (?)", (r["id"],))
                payload = json.dumps(r, ensure_ascii=False)
                con.execute("INSERT INTO knowledge VALUES (?, ?, ?, ?, ?)",
                            (r["id"], normalize(r["feature"]), r["kind"],
                             normalize(payload), payload))
                count += 1
    return count


def search(db, query, feature="", limit=30):
    if not 1 <= limit <= 100:
        raise ValueError("limit must be 1..100")
    words = list(dict.fromkeys(re.findall(r"\w+", normalize(query))))[:50]
    # FTS expression is constructed from tokens, never user-supplied query syntax.
    match = " OR ".join('"' + token + '"' for token in words)
    feature = normalize(feature)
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
