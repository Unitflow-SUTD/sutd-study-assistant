"""Sparse, resumable school-session measurements requested by the user.

Only baseline/start or a due endpoint accesses the school. status never does.
No Okta navigation, automatic login, MFA push, credential export, or keepalive.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from datetime import timedelta, timezone
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))
from session_experiment_timing import elapsed_seconds, is_due, make_trial, parse_utc, utc_now
from unitflow.adapters.edimension import ConnectionState, Settings, SyncError
from unitflow.adapters.edimension import session as session_module

STATE_DIR = ROOT / ".local" / "session-duration"
STATE_FILE = STATE_DIR / "experiment.json"
SG = timezone(timedelta(hours=8))


def write_state(state):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=STATE_DIR, suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(state, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, STATE_FILE)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_state():
    return json.loads(STATE_FILE.read_text(encoding="utf-8"))


def snapshot_stamp():
    path = Settings().data_dir / "storage_state.json"
    return path.stat().st_mtime_ns if path.is_file() else None


def boot_marker():
    if os.name != "nt":
        return None
    tick_count = ctypes.windll.kernel32.GetTickCount64
    tick_count.restype = ctypes.c_ulonglong
    return round(time.time() - tick_count() / 1000)


def rebooted(previous, current):
    return previous is not None and current is not None and abs(previous - current) > 120


def measure(*, visible=False, repeat=False):
    """Keep only statuses and redirect roles; never retain URLs or user payloads."""
    observations = []
    phase = "PROFILE_PROBE"
    original_status = session_module.response_status

    def observed(response, base):
        location = response.headers.get("location", "")
        target = urlsplit(urljoin(base, location)).hostname if location else None
        role = "NONE"
        if target:
            if target == urlsplit(base).hostname:
                role = "EDIMENSION"
            elif target == "ease.sutd.edu.sg" or target.endswith(".okta.com"):
                role = "SCHOOL_SSO"
            else:
                role = "OTHER"
        status = original_status(response, base)
        observations.append({"phase": phase, "httpStatus": response.status,
                             "state": status.state.value, "code": status.code, "redirectRole": role})
        return status

    progress = []
    session_module.response_status = observed
    retained = None
    try:
        with session_module.SessionManager(Settings(interactive=False), threading.Event(), lambda event: progress.append(event.phase)) as owner:
            owner._launch(visible=visible)
            raw = owner.probe()
            status = raw
            if raw.state == ConnectionState.NEEDS_LOGIN:
                phase = "OWN_SNAPSHOT_RECOVERY"
                try:
                    status = owner.ensure_authenticated()
                except SyncError as exc:
                    status = exc.status
            if status.state == ConnectionState.VALID:
                phase = "COURSE_ACCESS"
                try:
                    data = owner._json_once(owner.settings.base_url + "/learn/api/public/v1/users/me/courses")
                    if not isinstance(data.get("results"), list):
                        status = session_module.ConnectionStatus(ConnectionState.UNKNOWN, "SOURCE_SCHEMA", "课程接口结构无法识别。")
                except SyncError as exc:
                    status = exc.status
            if repeat and status.state == ConnectionState.VALID:
                phase = "RETAINED_BROWSER_CONTEXT"
                again = owner.probe()
                retained = again.state.value
                status = again
    except SyncError as exc:
        status = exc.status
    finally:
        session_module.response_status = original_status
    return {"completedAt": utc_now().isoformat(), "state": status.state.value, "code": status.code,
            "profileState": observations[0]["state"] if observations else None,
            "retainedContextState": retained, "observations": observations,
            "interactiveLoginTriggered": "WAITING_AUTH" in progress,
            "oktaSessionStatus": "NOT_TESTED_NO_SSO_NAVIGATION",
            "phoneMfaStatus": "NOT_TRIGGERED_BY_THIS_CHECK"}


def failure_status(result):
    if result["state"] == "NEEDS_LOGIN":
        return "NEEDS_USER_LOGIN"
    if result["state"] == "NETWORK_ERROR":
        return "NETWORK_UNCERTAIN"
    return "INCONCLUSIVE"


def summary(state):
    trial = state.get("trial")
    return {"status": state["status"], "completedTrials": len(state.get("trials", [])),
            "trial": trial["label"] if trial else None,
            "dueAtSingapore": parse_utc(trial["dueAt"]).astimezone(SG).isoformat() if trial else None,
            "normalEdgeImmediateReentry": state.get("manualControls", {}).get("normalEdgeImmediateReentry"),
            "rebootObserved": state.get("rebootObserved", False)}


def baseline():
    if STATE_FILE.exists():
        raise RuntimeError("EXPERIMENT_ALREADY_EXISTS")
    result = measure(visible=True, repeat=True)
    state = {"version": 1, "createdAt": utc_now().isoformat(),
             "status": "BASELINE_READY" if result["state"] == "VALID" else failure_status(result),
             "protocol": "SERIAL_IDLE_CHALLENGES_SAME_SESSION_NOT_INDEPENDENT_MFA_TRIALS",
             "manualControls": {"normalEdgeImmediateReentry": "NOT_RECORDED"},
             "lastManualMfaAt": None, "manualMfaTimeNote": "Not recorded; do not infer exact MFA age from this experiment.",
             "lifecycle": [{"condition": "VISIBLE_EDGE_PROCESS_RETAINED_ABOUT_BLANK_NO_SCHOOL_PAGE", "result": result}],
             "trials": [], "trial": None, "bootMarker": boot_marker(), "rebootObserved": False}
    write_state(state)
    return {**summary(state), "measurement": result}


def start():
    state = read_state()
    if state["status"] != "BASELINE_READY":
        return summary(state)
    result = measure()
    state["lifecycle"].append({"condition": "NEW_PYTHON_PROCESS_AND_REOPENED_BROWSER", "result": result})
    if result["state"] == "VALID":
        state["status"] = "RUNNING_TRIAL"
        state["trial"] = make_trial(0, parse_utc(result["completedAt"]))
        state["expectedSnapshotStamp"] = snapshot_stamp()
        state["bootMarker"] = boot_marker()
    else:
        state["status"] = failure_status(result)
    write_state(state)
    return {**summary(state), "measurement": result}


def due():
    state = read_state()
    if state["status"] != "RUNNING_TRIAL":
        return {"action": "NO_SCHOOL_REQUEST", **summary(state)}
    now = utc_now()
    trial = state["trial"]
    if not is_due(trial, now):
        return {"action": "NOT_DUE_NO_SCHOOL_REQUEST", **summary(state)}
    if snapshot_stamp() != state.get("expectedSnapshotStamp"):
        state["status"] = "ACTIVITY_INTERRUPTED"
        state["interruption"] = {"at": now.isoformat(), "code": "OWN_SESSION_SNAPSHOT_CHANGED_DURING_IDLE"}
        write_state(state)
        return {"action": "NO_SCHOOL_REQUEST", **summary(state)}
    state["status"] = "CHECK_IN_PROGRESS"
    state["checkStartedAt"] = now.isoformat()
    write_state(state)
    result = measure()
    checked_at = parse_utc(result["completedAt"])
    boot_changed = rebooted(state.get("bootMarker"), boot_marker())
    state["rebootObserved"] = state.get("rebootObserved", False) or boot_changed
    state["trials"].append({**trial, "checkedAt": checked_at.isoformat(),
                            "elapsedIdleSeconds": elapsed_seconds(trial, now),
                            "rebootObservedInThisInterval": boot_changed, "result": result})
    if result["state"] == "VALID":
        state["trial"] = make_trial(trial["index"] + 1, checked_at)
        state["status"] = "RUNNING_TRIAL" if state["trial"] else "COMPLETE"
        state["expectedSnapshotStamp"] = snapshot_stamp()
        state["bootMarker"] = boot_marker()
    else:
        state["status"] = failure_status(result)
    write_state(state)
    return {"action": "MEASURED_ONCE", **summary(state), "measurement": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("baseline", "start", "status", "due"))
    args = parser.parse_args()
    if args.command == "status":
        result = summary(read_state())
    else:
        with session_module.DirectoryLock(STATE_DIR):
            result = {"baseline": baseline, "start": start, "due": due}[args.command]()
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # No arbitrary exception text: request errors can contain authentication URLs.
        print(json.dumps({"status": "CHECK_FAILED", "errorType": type(exc).__name__}), flush=True)
        raise SystemExit(1)
