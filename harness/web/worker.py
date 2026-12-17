"""Single child process per session, sharing the CLI supervisor and evidence engine."""
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import time

from .. import cli
from ..android import Android, DeviceError
from ..quota import Guardian, QuotaStop, atomic_json
from .device import prepare


def state(run, name, message=""):
    current = cli.load(run / "status.json")
    current.update(state=name, updated=time.time(), message=message)
    atomic_json(run / "status.json", current)
    with (run / "events.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(current, ensure_ascii=False) + "\n")


def work(run):
    spec, config = cli.load(run / "spec.json"), cli.load(run / "config.json")
    checkpoint = run / "checkpoint.json"
    cp = cli.load(checkpoint) if checkpoint.exists() else {"results": [], "active_case": None}
    plan = cli.load(run / "plan.json") if (run / "plan.json").exists() else None
    guard = Guardian(config.get("quota", {}), run.parents[2] / "quota.json", run / "quota-history.jsonl")
    cp["quota_mode"] = "ENABLED" if guard.enabled else "DISABLED"
    try:
        guard.check()
        if spec["execute"]:
            serial, package = spec["serial"], spec["apk"]["package"]
            target = {"serial": serial, "package": package}
            if cp.get("target", target) != target:
                raise DeviceError("Thiết bị hoặc package đã thay đổi.")
            cp["target"] = target
            state(run, "INSTALLING")
            prepare(run, spec, config)
        if not plan:
            description = (run / "requirements.txt").read_text(encoding="utf-8")
            if not description and spec["execute"]:
                state(run, "INSPECTING")
                device = Android(serial, package, spec["physical"])
                device.relaunch()
                obs = device.observe(run / "initial", 0)
                labels = [{k: n[k][:120] for k in ("text", "resource-id", "content-desc")}
                          for n in obs["nodes"][:60]]
                description = "Initial UI only, not requirements. " + json.dumps(labels, ensure_ascii=False)[:20000]
            state(run, "PLANNING")
            db = run / "index.sqlite"
            cli.build_index(run / "kb", db, include_seed=True)
            plan = cli.make_plan(guard, config, run, spec["feature"], description, db,
                                 scope={"grounded": spec["grounded"], "sources": spec.get("sources", [])},
                                 on_review=lambda: state(run, "REVIEWING"))
            cli.report(run, cp, plan, "PLANNED")
        if spec["execute"]:
            state(run, "RUNNING")
            cli.execute(guard, config, run, cp, plan, serial, package, spec["physical"])
            cli.report(run, cp, plan, "COMPLETED")
            state(run, "COMPLETED")
        else:
            state(run, "PLANNED")
    except KeyboardInterrupt:
        cli.report(run, cp, plan, "INTERRUPTED")
        state(run, "INTERRUPTED")
    except QuotaStop as exc:
        cli.report(run, cp, plan, "QUOTA_PAUSED", str(exc))
        state(run, "QUOTA_PAUSED", str(exc))
    except Exception as exc:
        if isinstance(exc, (DeviceError, ValueError, RuntimeError, TimeoutError)):
            reason = str(exc)[:350]
        elif isinstance(exc, subprocess.TimeoutExpired):
            reason = "ADB quá thời gian chờ. Kiểm tra thiết bị."
        else:
            reason = type(exc).__name__
        cli.report(run, cp, plan, "ERROR", reason)
        state(run, "ERROR", reason)
        raise


def main(run):
    cli.DEFAULT_HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (cli.DEFAULT_HOME / "supervisor.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            state(run, "ERROR", "Một phiên CLI khác đang chạy. Hãy tiếp tục sau.")
            return
        work(run)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
