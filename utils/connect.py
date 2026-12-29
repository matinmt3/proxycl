"""Opt-in connect and bounded foreground monitoring. No Telegram account access."""

import hashlib
import time
from copy import copy
from dataclasses import replace

from dashboard import data
from scan import mode_folder, network_folder, run_scan
from utils import experience
from utils.goals import MEDIA_GOALS
from utils.process_lock import OutputRootLock
from utils.quick_choice import (
    _current,
    _pick,
    live_choice,
    print_choice,
    quick_choice,
    validate_choices,
)
from utils.recheck_state import record_rechecks, slower
from utils.scan_state import deserialize_proxy

MIB = 1048576
INTERVALS = (5, 15, 30, 60)


def _limited(config, allowance, seconds):
    cfg = copy(config)
    cfg.scan = replace(
        config.scan, resume=False, strategy="staged", data_budget_bytes=allowance, time_budget_seconds=seconds
    )
    cfg._connect_recheck = True
    cfg.testing = replace(config.testing, mtproto_profile="telegram_session")
    return cfg


def _measure(config, mode, goal, limit, originals=None, run_id=None):
    """Measure under output lock without replacing a full snapshot or a resumable queue."""
    with OutputRootLock(config.output.folder, operation="monitor" if originals else "connect"):
        config._scan_command = "monitor" if originals else "connect"
        if originals:
            view = data._saved_snapshot(network_folder(config), mode)
            if not run_id or view.get("summary", {}).get("run_id") != run_id:
                return dict(choices=[], status="snapshot_changed", used_bytes=0)
            config.scan.finalists = len(originals)
            config._favourite_proxies = [
                deserialize_proxy({**row, "kind": "webproxy" if mode == "webproxy" else "mtproto"})
                for row in originals.values()
            ]
        checked = run_scan(config, mode, limit, export=False)
        summary = checked.summary
        usage = (summary.get("data_budget") or {}).get("used_bytes")
        rows = data._rows([r.to_dict() for r in checked.eligible], mode, "telegram_session")
        complete = (
            summary.get("interrupted") is False
            and summary.get("provisional") is False
            and bool(summary.get("run_id"))
        )
        folder = mode_folder(config, mode)
        recorded = True
        if complete:
            if originals:
                record_rechecks(folder, originals, rows)
            if config.scan.history_enabled:
                # Missing a finalist slot should not count as a failed connection.
                tested = [
                    hashlib.sha256(r.proxy.key().encode()).hexdigest()
                    for r in checked.results
                    if r.attempts
                    and (r.attempts > config.testing.retries or not r.successes or r in checked.eligible)
                ]
                try:
                    experience.measured(folder, tested, {row["candidate_id"] for row in rows})
                except (OSError, ValueError):
                    recorded = False
        result = _pick(config, mode, goal, summary, rows, links=True)
        if not complete:
            result.update(status="recheck_incomplete", choices=[], stop_reason=summary.get("stop_reason"))
        if not recorded:
            result["history_unavailable"] = True
        return {**result, "used_bytes": usage}


def connect(config, mode="mtproto", goal="message"):
    """Use a fresh saved shortlist first. Discovery uses only the remaining time and bytes."""
    validate_choices(mode, goal, None)
    lite = goal == "lite"
    budget = min(config.scan.data_budget_bytes or 8 * MIB, (1 if lite else 8) * MIB)
    seconds = min(config.scan.time_budget_seconds or 180, 180)
    started = time.monotonic()
    prior = quick_choice(_limited(config, budget, seconds), mode=mode, goal=goal)
    if prior["choices"] or goal in MEDIA_GOALS or prior["status"] not in ("no_fresh_proof", "recheck_failed"):
        return prior
    spent = prior.get("used_bytes", 0)
    remaining = seconds - (time.monotonic() - started)
    if type(spent) is not int or not 0 <= spent < budget or remaining < 0.05:
        return prior
    cfg = _limited(config, budget - spent, remaining)
    cfg.scan.finalists = min(cfg.scan.finalists, 1 if lite else 3)
    cfg.scan.finalist_workers = min(cfg.scan.finalist_workers, cfg.scan.finalists)
    answer = _measure(cfg, mode, goal, 4 if lite else 12)
    if type(answer["used_bytes"]) is int:
        answer["used_bytes"] += spent
    return answer


def interact(config, *, open_browser=True):
    """Explicit local feedback, never implicit success from opening a link."""
    from dashboard.server import open_dashboard
    from utils import telegram_share

    result = live_choice(connect(config))
    if not print_choice(result):
        return
    telegram_share.remember_choices(config, "mtproto", result)
    telegram_share.offer(config)
    while True:
        value = input("Open Telegram [1], backup 2/3, 0 back: ").strip() or "1"
        if value == "0":
            return
        if value not in ("1", "2", "3") or int(value) > len(result["choices"]):
            continue
        row = result["choices"][int(value) - 1]
        if row not in live_choice(result)["choices"]:
            print("This result expired. Recheck before opening.")
            return
        if not open_browser or not open_dashboard(row["link"]):
            print("Copy the verified Telegram link above.")
        outcome = input("1 OK  2 Slow  3 Media slow  4 Drops  5 Failed  6 Unsure  Enter skip: ").strip()
        if outcome in ("1", "2", "3", "4", "5", "6"):
            with OutputRootLock(config.output.folder, operation="feedback"):
                experience.feedback(
                    mode_folder(config, "mtproto"), row["candidate_id"], experience.OUTCOMES[int(outcome) - 1]
                )
        if outcome not in ("2", "3", "4", "5"):
            return


def monitor(config, mode="mtproto", *, interval=15, rounds=3, alert=False):
    """Fixed candidate pool. No background service, no automatic proxy switching."""
    validate_choices(mode, "stability", None)
    if (
        type(interval) is not int
        or interval not in INTERVALS
        or type(rounds) is not int
        or not 1 <= rounds <= 25
    ):
        raise ValueError("Choose 5, 15, 30 or 60 minutes and 1 to 25 rounds")
    first, rows = _current(config, mode, "stability")
    if not first["choices"]:
        print_choice(first)
        return False
    ids = {c["candidate_id"] for c in first["choices"]}
    original = {r["candidate_id"]: r for r in rows if r.get("candidate_id") in ids}
    budget = min(config.scan.data_budget_bytes or 8 * MIB, 8 * MIB)
    seconds = min(config.scan.time_budget_seconds or 180, 180)
    current = first["choices"][0]
    print(f"Watching {len(ids)} on {config.scan.network}. Keep this terminal open. Ctrl+C stops.")
    for turn in range(rounds):
        if turn:
            time.sleep(interval * 60)
        print(f"Check {turn + 1}/{rounds} | {budget} application bytes left")
        result = _measure(
            _limited(config, budget, seconds), mode, "stability", len(ids), original, first["run_id"]
        )
        result = live_choice(result)
        if result["status"] == "snapshot_changed":
            print("A different scan was saved. Restart the monitor to use its candidates.")
            return False
        if result["status"] == "recheck_incomplete":
            print_choice(result)
            return False
        used = result["used_bytes"]
        if type(used) is not int or not 0 <= used <= budget:
            print("Missing usage evidence. Monitoring stopped.")
            return False
        budget -= used
        previous = next((r for r in result["choices"] if r["candidate_id"] == current["candidate_id"]), None)
        if previous is None or slower(current["p95_ms"], previous["p95_ms"]):
            print(
                ("\a" if alert else "") + "Previous choice unavailable or slower. Review fresh alternatives."
            )
        if result["choices"]:
            current = result["choices"][0]
            print_choice(result)
        else:
            print("No candidate passed this round.")
        if budget == 0 and turn + 1 < rounds:
            print("Monitoring data limit reached.")
            return False
    return bool(result["choices"])
