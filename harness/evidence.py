"""Evidence integrity and deterministic step contracts. No model judgment here."""
import hashlib
from pathlib import Path
import struct
import xml.etree.ElementTree as ET
import zlib

from .android import assertion_result

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def valid_png(raw):
    """Check PNG structure, CRCs and mandatory chunks, not just magic bytes."""
    if not raw.startswith(PNG_MAGIC) or len(raw) > 25 * 1024 * 1024:
        return False
    pos, ihdr, idat = 8, False, []
    stride, height = 0, 0
    while pos + 12 <= len(raw):
        size, kind = struct.unpack(">I4s", raw[pos:pos + 8])
        end = pos + 12 + size
        if end > len(raw):
            return False
        payload = raw[pos + 8:end - 4]
        crc = struct.unpack(">I", raw[end - 4:end])[0]
        if zlib.crc32(kind + payload) & 0xffffffff != crc:
            return False
        if not ihdr and kind != b"IHDR":
            return False
        if kind == b"IHDR":
            if ihdr or size != 13:
                return False
            width, height, depth, color, compression, filtering, interlace = struct.unpack(">IIBBBBB", payload)
            channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(color)
            if (not 1 <= width <= 8192 or not 1 <= height <= 8192
                    or depth != 8 or channels is None or compression or filtering or interlace):
                return False
            stride = 1 + width * channels
            if stride * height > 96 * 1024 * 1024:
                return False
            ihdr = True
        elif kind == b"IDAT":
            idat.append(payload)
        elif kind == b"IEND":
            if not ihdr or not idat or size != 0 or end != len(raw):
                return False
            try:
                decoder = zlib.decompressobj()
                pixels = decoder.decompress(b"".join(idat), stride * height + 1)
                return (len(pixels) == stride * height and decoder.eof
                        and not decoder.unused_data and not decoder.unconsumed_tail
                        and all(pixels[i] <= 4 for i in range(0, len(pixels), stride)))
            except zlib.error:
                return False
        pos = end
    return False


def load_observation(record, package, attempt):
    """Reconstruct assertions from the captured XML, not mutable model claims."""
    if not isinstance(record, dict) or not isinstance(package, str) or not package:
        raise ValueError("Missing evidence record/package")
    attempt = Path(attempt).resolve()
    shot, tree = (Path(record[k]).resolve() for k in ("screenshot", "hierarchy"))
    if any(attempt not in p.parents for p in (shot, tree)):
        raise ValueError("Evidence outside attempt")
    raw, xml = shot.read_bytes(), tree.read_bytes()
    if not valid_png(raw) or hashlib.sha256(raw).hexdigest() != record["sha256"]:
        raise ValueError("Invalid screenshot")
    if len(xml) > 8 * 1024 * 1024 or hashlib.sha256(xml).hexdigest() != record["hierarchy_sha256"]:
        raise ValueError("Invalid hierarchy hash")
    root = ET.fromstring(xml)
    if root.tag != "hierarchy":
        raise ValueError("Invalid hierarchy")
    nodes = [{k: n.get(k, "") for k in
              ("text", "resource-id", "content-desc", "bounds", "clickable", "enabled")}
             for n in root.iter("node") if n.get("package") == package]
    if not nodes:
        raise ValueError("No target nodes")
    return {"nodes": nodes}


def assertions_match(assertions, observation):
    if not isinstance(assertions, list) or not assertions:
        return None
    results = [assertion_result(a, observation) for a in assertions]
    return None if None in results else all(results)


def validate_contracts(case, events, initial, final, package, attempt):
    """Require machine-observable preconditions, actions and per-step assertions.

    Unsupported/manual semantics deliberately remain NEEDS_REVIEW. Even PASS is
    scoped to the reviewed deterministic contract, not all possible business risks.
    """
    if case.get("uncertainty") or not case.get("rule_quote") or case.get("review_status") != "SUPPORTED":
        return "NEEDS_REVIEW", "Unresolved requirement or plan review"
    steps = case.get("step_contracts")
    if not isinstance(steps, list) or not steps or len(steps) != len(case.get("steps", [])):
        return "NEEDS_REVIEW", "Missing deterministic contract for every step"
    if len(events) != len(steps):
        return "NEEDS_REVIEW", "Executed action count differs from step contract"
    try:
        before = load_observation(initial, package, attempt)
        if assertions_match(case.get("precondition_assertions"), before) is not True:
            return "NEEDS_REVIEW", "Preconditions not independently verified"
        last = initial
        for step, event in zip(steps, events):
            # Events originate in the host after a successful ADB operation.
            if event.get("before") != last:
                return "NEEDS_REVIEW", "Evidence chain broken"
            action = event["action"]
            if action.get("action") != step.get("action"):
                return "NEEDS_REVIEW", "Actual action differs from contract"
            for key in ("target", "text"):
                if action.get(key, "") != step.get(key, ""):
                    return "NEEDS_REVIEW", "Actual action arguments differ"
            after = load_observation(event["after"], package, attempt)
            check = assertions_match(step.get("assertions"), after)
            if check is None:
                return "NEEDS_REVIEW", "Unsupported step assertion"
            if check is False:
                return "FAIL", "Deterministic step assertion failed; reproduce before confirmation"
            last = event["after"]
        if final != last:
            return "NEEDS_REVIEW", "Final evidence does not match action chain"
        result = assertions_match(case.get("assertions"), load_observation(final, package, attempt))
        if result is None:
            return "NEEDS_REVIEW", "Missing or unsupported final assertion"
        if not result:
            return "FAIL", "Final assertion failed; reproduce before confirmation"
        return "PASS", "Reviewed deterministic UI contract matched with step evidence"
    except (OSError, KeyError, TypeError, ValueError, AttributeError, ET.ParseError, struct.error):
        return "NEEDS_REVIEW", "Missing, corrupt or untrusted evidence"
