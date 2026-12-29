"""Network-scoped Telegram choices shared by the terminal and local dashboard."""

from __future__ import annotations

import re
import statistics
import time
from copy import copy
from dataclasses import replace

from dashboard import data
from media_test.report import read_report, trusted_video_round
from scan import mode_folder, network_folder, run_scan
from utils import experience
from utils.evidence import saved_evidence_status
from utils.goals import GOALS, MEDIA_GOALS
from utils.process_lock import OutputRootLock
from utils.recheck_state import record_rechecks, slower
from utils.scan_state import deserialize_proxy

CHOICE_MAX_AGE = 1800


def validate_choices(mode, goal, candidate_ids):
    if mode not in ("mtproto", "telegram", "webproxy") or goal not in GOALS:
        raise ValueError("Choose a Telegram mode and a supported goal")
    if candidate_ids is not None and (
        not isinstance(candidate_ids, (list, tuple))
        or not 1 <= len(candidate_ids) <= 3
        or any(
            not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value) for value in candidate_ids
        )
        or len(set(candidate_ids)) != len(candidate_ids)
    ):
        raise ValueError("Choose one to three distinct candidate IDs")


def _media_rows(config, mode, now):
    report = read_report(
        mode_folder(config, mode) / "media-report.json",
        max_age_seconds=config.output.proof_max_age_minutes * 60,
    )
    if (
        not report
        or report["network_profile"] != config.scan.network
        or not 0 <= now - report["created_at"] < CHOICE_MAX_AGE
    ):
        return {}
    rows = {}
    for entry in report["results"]:
        rounds = entry["rounds"]
        if (
            entry["candidate_id"] not in report["ranked_candidate_ids"]
            or entry["network_profile"] != config.scan.network
            or entry["status"] != "complete"
            or entry["completed_rounds"] != 2
            or (entry["proof_expires_at"] or 0) <= now
            or len(rounds) != 2
            or any(
                r["status"] != "complete"
                or not r["sha256"]
                or not r["bytes"]
                or not r["mbps"]
                or r["stalls"] is None
                or r["ttfb_ms"] is None
                for r in rounds
            )
            or rounds[0]["sha256"] != rounds[1]["sha256"]
            or rounds[0]["bytes"] != rounds[1]["bytes"]
        ):
            continue
        rows[entry["candidate_id"]] = {
            "minimum_round_mbps": min(r["mbps"] for r in rounds),
            "median_mbps": statistics.median(r["mbps"] for r in rounds),
            "median_ttfb_ms": statistics.median(r["ttfb_ms"] for r in rounds),
            "stalls": sum(r["stalls"] for r in rounds),
            "short_sample": not all(trusted_video_round(r) for r in rounds),
            "expires_at": min(entry["proof_expires_at"], report["created_at"] + CHOICE_MAX_AGE),
        }
    return rows


def _pick(config, mode, goal, summary, rows, *, candidate_ids=None, measured_since=None, links=False):
    now = time.time()
    result = {
        "mode": mode,
        "network": config.scan.network,
        "goal": goal,
        "status": "no_fresh_proof",
        "run_id": summary.get("run_id"),
        "ranking_policy": summary.get("ranking_policy"),
        "choices": [],
    }
    if (
        not isinstance(result["run_id"], str)
        or not result["run_id"]
        or summary.get("network") != config.scan.network
        or summary.get("verification_profile") != "telegram_session"
        or summary.get("interrupted") is not False
        or summary.get("provisional") is not False
    ):
        return result
    media = _media_rows(config, mode, now) if goal in MEDIA_GOALS else {}
    track = experience.stability(mode_folder(config, mode))
    eligible = []
    ttl = min(CHOICE_MAX_AGE, config.output.proof_max_age_minutes * 60)
    for row in rows:
        identity = row.get("candidate_id")
        if (
            not identity
            or candidate_ids is not None
            and identity not in candidate_ids
            or not row.get("strict_eligible")
            or row.get("provisional") is not False
            or saved_evidence_status(row, now=now, max_age_seconds=ttl) != "fresh"
            or row["latest_observed_at"] > now
            or measured_since is not None
            and row["oldest_observed_at"] < measured_since
        ):
            continue
        link = data._safe_action(row, mode, require_secret=True)
        if not link:
            continue
        evidence_expiry = min(row["evidence_expires_at"], row["oldest_observed_at"] + ttl)
        choice = {
            "candidate_id": identity,
            "server": row["server"],
            "port": row["port"],
            "p95_ms": row["telegram_p95_ms"],
            "successes": row["strict_successes"],
            "attempts": row["attempts"],
            "jitter_ms": row["telegram_jitter_ms"],
            "tested_at": row["latest_observed_at"],
            "expires_at": evidence_expiry,
        }
        observed = track.get(identity, {})
        choice["checks_last_day"] = observed.get("observations", 0)
        choice["streak_minutes"] = observed.get("span_minutes", 0)
        choice["protocol_evidence"] = (
            "repeated"
            if choice["checks_last_day"] >= 3 and choice["streak_minutes"] >= 30
            else (
                "multi_dc"
                if choice["successes"] >= 8 and len(row.get("dc_ids_verified") or []) >= 2
                else "recent"
            )
        )
        if goal in MEDIA_GOALS:
            measurement = media.get(identity)
            if measurement is None or (goal == "video" and measurement["short_sample"]):
                result["status"] = "no_fresh_media"
                continue
            choice.update(measurement)
            choice["expires_at"] = min(evidence_expiry, measurement["expires_at"])
        if links:
            choice["link"] = link
            # The dashboard validates the newly measured proof independently of the older full scan.
            choice["proof"] = {
                key: row[key]
                for key in (
                    "candidate_id",
                    "server",
                    "port",
                    "secret",
                    "protocol",
                    "tg_link",
                    "web_link",
                    "verification_profile",
                    "strict_eligible",
                    "strict_policy",
                    "dc_ids_verified",
                    "attempts",
                    "successes",
                    "strict_successes",
                    "success_rate",
                    "ping_count",
                    "telegram_median_ms",
                    "telegram_p95_ms",
                    "telegram_jitter_ms",
                    "reliability_lower_bound",
                    "provisional",
                    "evidence_status",
                    "oldest_observed_at",
                    "latest_observed_at",
                    "proof_max_age_seconds",
                    "evidence_expires_at",
                )
                if key in row
            }
        eligible.append(choice)
    if goal == "download":
        eligible.sort(
            key=lambda row: (row["stalls"], -row["median_mbps"], row["median_ttfb_ms"], row["candidate_id"])
        )
    elif goal == "video":
        eligible.sort(key=lambda r: (r["stalls"], -r["minimum_round_mbps"], r["median_ttfb_ms"]))
    elif goal == "stability":
        eligible.sort(
            key=lambda r: (
                r["protocol_evidence"] != "repeated",
                -r["streak_minutes"],
                -r["successes"] / r["attempts"],
                r["jitter_ms"],
            )
        )
    elif goal == "balanced":
        eligible.sort(key=lambda r: (-r["successes"] / r["attempts"], r["p95_ms"] + r["jitter_ms"]))
    endpoints = set()
    for choice in eligible:
        endpoint = (choice["server"].casefold(), choice["port"])
        if endpoint in endpoints:
            continue
        endpoints.add(endpoint)
        result["choices"].append(choice)
        if len(result["choices"]) == (1 if goal == "lite" else 3):
            break
    if result["choices"]:
        result["status"] = "ready"
    return result


def _current(config, mode, goal, candidate_ids=None):
    current = data._saved_snapshot(
        network_folder(config), mode, max_age_seconds=config.output.proof_max_age_minutes * 60
    )
    result = _pick(config, mode, goal, current["summary"], current["rows"], candidate_ids=candidate_ids)
    return result, current["rows"]


def compare_choices(config, *, mode="mtproto", goal="message", candidate_ids=None):
    """Test up to three selected candidates serially, with rotated finalist rounds."""
    return _recheck(config, mode, goal, candidate_ids, "compare")


def quick_choice(config, *, mode="mtproto", goal="message"):
    """Recheck the selected endpoints without overwriting the user's full scan or resume state."""
    return _recheck(config, mode, goal, None, "quick-open")


def _recheck(config, mode, goal, candidate_ids, command):
    validate_choices(mode, goal, candidate_ids)
    with OutputRootLock(config.output.folder, operation=command):
        previous, rows = _current(config, mode, goal, candidate_ids)
        if goal == "lite":
            config = copy(config)
            config.scan = replace(
                config.scan, data_budget_bytes=min(config.scan.data_budget_bytes or 1048576, 1048576)
            )

        if not previous["choices"]:
            return previous
        ids = [choice["candidate_id"] for choice in previous["choices"]]
        by_id = {r["candidate_id"]: r for r in rows if r.get("candidate_id") in ids}
        prepared = copy(config)
        # Connect may recheck up to three saved routes in parallel under a single time/byte cap.
        # Deliberate A/B comparisons still rotate one connection at a time.
        parallel = command == "quick-open" and getattr(config, "_connect_recheck", False)
        workers = min(len(ids), config.testing.workers, config.testing.mtproto_workers) if parallel else 1
        prepared.testing = replace(
            config.testing, mtproto_profile="telegram_session", workers=workers, mtproto_workers=workers
        )
        prepared.scan = replace(
            config.scan,
            resume=False,
            strategy="staged",
            finalists=len(ids),
            finalist_workers=min(workers, config.scan.finalist_workers),
        )
        prepared._scan_command = "connect-recheck" if parallel else command
        prepared._favourite_proxies = [
            deserialize_proxy({**by_id[identity], "kind": "webproxy" if mode == "webproxy" else "mtproto"})
            for identity in ids
        ]
        started_at = time.time()
        checked = run_scan(prepared, mode=mode, limit=len(ids), export=False)
        previous["used_bytes"] = (checked.summary.get("data_budget") or {}).get("used_bytes")
        if not checked.summary.get("run_id") or checked.summary["run_id"] == previous["run_id"]:
            return {**previous, "status": "recheck_failed", "choices": []}
        # A partial round cannot confirm the saved links or disqualify an endpoint.
        if checked.summary.get("interrupted") is not False or checked.summary.get("provisional") is not False:
            reason = checked.summary.get("stop_reason")
            if reason == "feed_data_budget":
                reason = "data_budget"
            return {
                **previous,
                "run_id": checked.summary["run_id"],
                "status": "recheck_incomplete",
                "stop_reason": reason if reason in ("budget", "data_budget", "user") else "incomplete",
                "choices": [],
            }
        measured = data._rows([row.to_dict() for row in checked.eligible], mode, "telegram_session")
        folder = mode_folder(config, mode)
        record_rechecks(folder, by_id, measured)
        if config.scan.history_enabled:
            try:
                experience.measured(folder, ids, {r["candidate_id"] for r in measured})
            except (OSError, ValueError):
                previous["history_unavailable"] = True
        result = _pick(
            config,
            mode,
            goal,
            checked.summary,
            measured,
            candidate_ids=ids,
            measured_since=started_at,
            links=command == "quick-open",
        )
        result["used_bytes"] = previous["used_bytes"]
        if previous.get("history_unavailable"):
            result["history_unavailable"] = True
        for row in result["choices"]:
            prior = by_id[row["candidate_id"]]
            original = prior.get("recheck_p95_ms", prior["telegram_p95_ms"])
            row["previous_p95_ms"] = original
            row["recheck_high_latency"] = slower(original, row["p95_ms"])
        if result["status"] == "no_fresh_proof":
            result["status"] = "recheck_failed"
        return result


def live_choice(result):
    """Revalidate expiry whenever control status or terminal output is consumed."""
    now = time.time()
    rows = [r for r in result["choices"] if r["tested_at"] <= now < r["expires_at"]]
    status = "expired" if result["choices"] and not rows else result["status"]
    return {**result, "status": status, "choices": rows}


def print_choice(result, *, open_first=False):
    from dashboard.server import open_dashboard

    result = live_choice(result)
    print(f"{result['goal']} | {result['network']} | {result['status']}")
    if not result["choices"]:
        if result["status"] == "recheck_incomplete":
            hints = {
                "budget": "Recheck reached the time limit. Retry with more time or fewer candidates.",
                "data_budget": "Recheck reached the data limit. Retry with fewer candidates or a larger budget.",
                "user": "Recheck stopped. Run it again when ready.",
            }
            print(
                hints.get(
                    result.get("stop_reason"), "Recheck incomplete. Run it again before opening a link."
                )
            )
            return False
        help_text = {
            "no_fresh_media": "Run two matching media rounds on this network first. Video requires full-size samples.",
            "recheck_failed": "These checks did not qualify. Try another scan or another network.",
            "expired": "Results expired. Run a fresh scan.",
        }
        print(
            help_text.get(
                result["status"],
                "No fresh result. Use S for a short MTProto scan, or finish a full scan for this mode.",
            )
        )
    for rank, row in enumerate(result["choices"], 1):
        if row["expires_at"] <= time.time():
            continue
        print(
            f"{rank}. {row['server']}:{row['port']} | p95 {row['p95_ms']} ms | jitter {row['jitter_ms']} ms | {row['successes']}/{row['attempts']} | {row['candidate_id']}"
        )
        print(
            f"   Tested {time.strftime('%Y-%m-%d %H:%M:%S %z', time.localtime(row['tested_at']))} | valid for {max(0, int(row['expires_at'] - time.time()))} s"
        )
        if row.get("protocol_evidence"):
            print(
                f"   Evidence: {row['protocol_evidence']} | independent checks: {row['checks_last_day']} over {row['streak_minutes']} min"
            )
        if row.get("recheck_high_latency"):
            print(f"   Slower than last check: p95 was {row['previous_p95_ms']:.0f} ms. Consider a fallback.")
        if "median_mbps" in row:
            confidence = " | short sample" if row["short_sample"] else ""
            print(
                f"   {row['median_mbps']:.2f} Mbps | stalls {row['stalls']} | TTFB {row['median_ttfb_ms']:.1f} ms{confidence}"
            )
        if row.get("link"):
            print(f"   {row['link']}")
            if open_first and rank == 1 and row["expires_at"] > time.time():
                if not open_dashboard(row["link"]):
                    print("No link handler opened. Copy the verified link above into Telegram.")
                    if row["link"].startswith("tg://"):
                        print("HTTPS: " + row["link"].replace("tg://", "https://t.me/", 1))
    return bool(result["choices"])
