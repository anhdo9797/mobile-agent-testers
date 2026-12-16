"""Quota guard for local QA. No account secrets or undocumented endpoints."""
import argparse
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


class QuotaStop(RuntimeError):
    pass


def windows(data):
    result = {}
    for name, item in data.get("rate_limits", {}).items():
        value = item.get("used_percentage") if isinstance(item, dict) else None
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 <= value <= 100:
            result[name] = float(value)
    return result


def validate_config(config):
    enabled = config.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ValueError("quota.enabled must be a boolean")
    if not enabled:
        return
    warning, stop = config["warning_usage_percent"], config["stop_usage_percent"]
    resume = config["auto_resume"]["max_usage_percent"]
    if not 0 <= resume <= warning <= stop < 100:
        raise ValueError("Expected 0 <= resume <= warning <= stop < 100")
    if config["check_interval_seconds"] <= 0 or config["max_age_seconds"] < config["check_interval_seconds"]:
        raise ValueError("Invalid quota polling/cache interval")
    if config["auto_resume"]["check_interval_seconds"] <= 0:
        raise ValueError("Invalid resume interval")
    if not config["required_windows"]:
        raise ValueError("At least one quota window must be required")


def evaluate(snapshot, config, now=None):
    if not config.get("enabled", False):
        return "DISABLED", {}
    now = time.time() if now is None else now
    try:
        observed = float(snapshot["observed_at"])
        values = windows(snapshot)
        if not math.isfinite(observed) or not 0 <= now - observed <= config["max_age_seconds"]:
            return "UNKNOWN", values
        if any(v > config["stop_usage_percent"] for v in values.values()):
            return "STOP", values
        if not set(config["required_windows"]).issubset(values):
            return "UNKNOWN", values
        if any(v >= config["warning_usage_percent"] for v in values.values()):
            return "WARNING", values
        return "OK", values
    except (KeyError, TypeError, ValueError, AttributeError):
        return "UNKNOWN", {}


class Guardian:
    def __init__(self, config, cache, history):
        validate_config(config)
        self.config, self.cache, self.history = config, Path(cache), Path(history)
        self.enabled = config.get("enabled", False)
        self.last = None

    def check(self, enforce=True):
        if not self.enabled:
            # Development mode: no telemetry reads, provider calls or polling.
            # Log once rather than pretending that quota is known or unlimited.
            if self.last != "DISABLED":
                self.history.parent.mkdir(parents=True, exist_ok=True)
                with self.history.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"time": time.time(), "state": "DISABLED",
                                        "windows": {}}) + "\n")
                print("Quota: DISABLED (development mode)", file=sys.stderr, flush=True)
                self.last = "DISABLED"
            return "DISABLED", {}
        try:
            # Operator-controlled executable; never execute a model-supplied command.
            provider = self.config.get("provider_command")
            if provider:
                raw = subprocess.run(provider, capture_output=True, text=True,
                                     check=True, timeout=10).stdout
                snapshot = json.loads(raw)
            else:
                snapshot = json.loads(self.cache.read_text(encoding="utf-8"))
            state, values = evaluate(snapshot, self.config)
        except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError):
            state, values = "UNKNOWN", {}
        event = {"time": time.time(), "state": state, "windows": values}
        self.history.parent.mkdir(parents=True, exist_ok=True)
        with self.history.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")
        if state != self.last:
            print("Quota: " + state + " " + json.dumps(values), file=sys.stderr, flush=True)
            self.last = state
        if enforce and state in ("STOP", "UNKNOWN"):
            raise QuotaStop(state)
        return state, values

    def wait_for_resume(self):
        if not self.enabled or not self.config["auto_resume"]["enabled"]:
            return False
        while True:
            state, values = self.check(enforce=False)
            if state in ("OK", "WARNING") and all(v <= self.config["auto_resume"]["max_usage_percent"] for v in values.values()):
                return True
            time.sleep(self.config["auto_resume"]["check_interval_seconds"])

    def run(self, argv, prompt, cwd, timeout=300, env=None):
        self.check()
        # A new process group lets us terminate all subprocesses of this invocation.
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, cwd=cwd,
                                env=env, start_new_session=True)
        start = time.monotonic()
        try:
            first = True
            while True:
                remaining = timeout - (time.monotonic() - start)
                if remaining <= 0:
                    self.check()
                    raise TimeoutError("Agent timed out")
                try:
                    out, err = proc.communicate(input=prompt if first else None,
                                                timeout=min(remaining, self.config["check_interval_seconds"])
                                                if self.enabled else remaining)
                    self.check()
                    if proc.returncode:
                        raise RuntimeError("Agent exited with code %s" % proc.returncode)
                    return out
                except subprocess.TimeoutExpired:
                    first = False
                    self.check()
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                proc.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.communicate()
            raise


def capture_statusline(path):
    """Use only documented statusline fields. Never store full session data."""
    data = json.load(sys.stdin)
    values = windows(data)
    limits = {k: {"used_percentage": v, "resets_at": data["rate_limits"][k].get("resets_at")}
              for k, v in values.items()}
    # A status-line redraw does not prove fresh server data. Only a change in the
    # quota values/window renews the conservative cache timestamp.
    observed = time.time()
    try:
        previous = json.loads(Path(path).read_text(encoding="utf-8"))
        if previous.get("rate_limits") == limits:
            observed = float(previous["observed_at"])
    except (OSError, ValueError, TypeError, KeyError):
        pass
    atomic_json(path, {"observed_at": observed, "rate_limits": limits})
    print("QA quota: " + (", ".join("%s %.1f%%" % (k, v) for k, v in values.items()) or "unknown"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["capture"])
    parser.add_argument("path")
    args = parser.parse_args()
    capture_statusline(args.path)
