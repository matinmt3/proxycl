"""Allowlisted media reports: no account, message URL, proxy secret or exception text."""

from __future__ import annotations

import json
import math
import os
import re
import statistics
import tempfile
import time
from pathlib import Path

from media_test.models import CHUNK_BYTES, MEDIA_POLICY, MIB, REPORT_SCHEMA
from utils.recheck_state import failures_since

STATUSES = {
    "complete",
    "partial",
    "cancelled",
    "time_limit",
    "budget_limit",
    "expired_evidence",
    "file_unavailable",
    "file_changed",
    "cdn_unsupported",
    "account_limited",
    "authentication_failed",
    "network_failed",
    "protocol_failed",
    "short_sample",
    "not_tested",
    "internal_error",
}
LOGOUT_STATUSES = {"not_logged_in", "confirmed", "not_confirmed"}


def _number(value, *, default=0):
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else default


def _digest(value):
    return value if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) else ""


def trusted_video_round(round_data) -> bool:
    """Require a full timed sample consistent with measure_round, not a claimed flag."""
    if not isinstance(round_data, dict) or round_data.get("status") != "complete":
        return False
    size = round_data.get("bytes")
    elapsed = round_data.get("elapsed_seconds")
    first = round_data.get("ttfb_ms")
    stalls = round_data.get("stalls")
    rate = round_data.get("mbps")
    if (
        round_data.get("short_sample") is not False
        or not _digest(round_data.get("sha256"))
        or type(size) is not int
        or not CHUNK_BYTES <= size <= 8 * MIB
        or size % CHUNK_BYTES
        or type(elapsed) not in (int, float)
        or not 2 <= elapsed <= 600
        or type(first) not in (int, float)
        or not 0 <= first <= elapsed * 1000 + 0.001
        or type(stalls) is not int
        or not 0 <= stalls < size // CHUNK_BYTES
        or first + stalls * 100 > elapsed * 1000 + 0.001
        or type(rate) not in (int, float)
    ):
        return False
    # Both elapsed seconds and decimal Mbps are rounded independently to six places.
    half_unit = 0.0000005
    megabits = size * 8 / 1_000_000
    low = megabits / (elapsed + half_unit) - half_unit
    high = megabits / (elapsed - half_unit) + half_unit
    return low <= rate <= high


def _network(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", value) else "default"


def _check_measurements(row: dict, network: str, created: float, now: float, max_age_seconds: float) -> None:
    """Only rank two completed measurements of the same bytes on this network."""
    if row["status"] != "complete":
        return
    expiry = min(row["proof_expires_at"] or 0, created + min(1800, max_age_seconds))
    row["proof_expires_at"] = expiry
    pair = row["rounds"]
    if not 0 < created <= now < expiry:
        row["status"] = "expired_evidence"
    elif (
        row["network_profile"] != network
        or type(row["completed_rounds"]) is not int
        or row["completed_rounds"] != 2
        or len(pair) != 2
        or any(
            item["status"] != "complete"
            or not item["sha256"]
            or type(item["bytes"]) is not int
            or not 0 < item["bytes"] <= 8 * MIB
            or type(item["stalls"]) is not int
            or item["ttfb_ms"] is None
            or not item["mbps"]
            for item in pair
        )
    ):
        row["status"] = "partial"
    elif pair[0]["bytes"] != pair[1]["bytes"] or pair[0]["sha256"] != pair[1]["sha256"]:
        row["status"] = "file_changed"
    else:
        row["stalls"] = sum(item["stalls"] for item in pair)
        row["median_mbps"] = statistics.median(item["mbps"] for item in pair)
        row["median_ttfb_ms"] = statistics.median(item["ttfb_ms"] for item in pair)


def safe_report(document: dict, *, max_age_seconds: float = 1800) -> dict:
    if (
        not isinstance(document, dict)
        or type(document.get("schema_version")) is not int
        or document["schema_version"] != REPORT_SCHEMA
    ):
        raise ValueError("Unsupported media report")
    results = document.get("results", [])
    requested = document.get("ranked_candidate_ids", [])
    if (
        not isinstance(results, list)
        or not isinstance(requested, list)
        or len(results) > 5
        or len(requested) > 5
    ):
        raise ValueError("Malformed media report")
    network = _network(document.get("network_profile"))
    created = _number(document.get("created_at"))
    rows = []
    for row in results:
        if not isinstance(row, dict) or not _digest(row.get("candidate_id")):
            continue
        raw_rounds = row.get("rounds", [])
        if not isinstance(raw_rounds, list) or len(raw_rounds) > 2:
            raise ValueError("Malformed media measurements")
        rounds = []
        for item in raw_rounds:
            if not isinstance(item, dict):
                continue
            rounds.append(
                {
                    "status": item.get("status") if item.get("status") in STATUSES else "internal_error",
                    **{
                        key: _number(item.get(key), default=None)
                        for key in ("bytes", "elapsed_seconds", "ttfb_ms", "stalls", "mbps")
                    },
                    "sha256": _digest(item.get("sha256")),
                    # Preserve legacy download rankings but never imply long video evidence.
                    "short_sample": not trusted_video_round(item),
                }
            )
        rows.append(
            {
                "candidate_id": row["candidate_id"],
                "network_profile": _network(row.get("network_profile")),
                "proof_expires_at": _number(row.get("proof_expires_at"), default=None),
                "ranking_policy": (
                    row.get("ranking_policy")
                    if row.get("ranking_policy") in {"v1", "v2-experimental"}
                    else "v1"
                ),
                "status": row.get("status") if row.get("status") in STATUSES else "internal_error",
                "rounds": rounds,
                **{
                    key: _number(row.get(key), default=None)
                    for key in ("completed_rounds", "median_mbps", "median_ttfb_ms", "stalls")
                },
            }
        )
        # Invalid network labels must not silently acquire a default profile.
        if rows[-1]["status"] == "complete" and (
            document.get("network_profile") != network or row.get("network_profile") != network
        ):
            rows[-1]["status"] = "partial"

    now = time.time()
    for row in rows:
        _check_measurements(row, network, created, now, max_age_seconds)
    if len({row["candidate_id"] for row in rows}) != len(rows):
        raise ValueError("Ambiguous media report")
    # Keep historical observations. Conflicting file prefixes cannot be compared.
    complete = [row for row in rows if row["status"] == "complete"]
    if len({(r["rounds"][0]["bytes"], r["rounds"][0]["sha256"]) for r in complete}) > 1:
        for row in complete:
            row["status"] = "file_changed"
        complete = []
    ranked = sorted(
        (row for row in complete if row["candidate_id"] in requested),
        key=lambda r: (r["stalls"], -r["median_mbps"], r["median_ttfb_ms"], r["candidate_id"]),
    )
    status = document.get("status") if document.get("status") in STATUSES else "internal_error"
    if status == "complete" and (not rows or len(complete) != len(rows)):
        status = "partial"
        if rows and all(row["status"] == "expired_evidence" for row in rows):
            status = "expired_evidence"
        elif not complete and any(row["status"] == "file_changed" for row in rows):
            status = "file_changed"
    return {
        "schema_version": REPORT_SCHEMA,
        "policy": MEDIA_POLICY,
        "experimental": True,
        "status": status,
        "created_at": created,
        "network_profile": network,
        **{
            key: _number(document.get(key))
            for key in ("budget_bytes", "observed_bytes", "downloaded_bytes", "elapsed_seconds")
        },
        "logout_status": (
            document.get("logout_status")
            if document.get("logout_status") in LOGOUT_STATUSES
            else "not_confirmed"
        ),
        "results": rows,
        "ranked_candidate_ids": [row["candidate_id"] for row in ranked],
    }


def write_report(path, document: dict) -> None:
    path = Path(path)
    payload = json.dumps(safe_report(document), ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".media-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_report(path, *, max_age_seconds: float = 1800) -> dict | None:
    try:
        path = Path(path)
        if not path.is_file() or path.stat().st_size > 100_000:
            return None
        report = safe_report(json.loads(path.read_text(encoding="utf-8")), max_age_seconds=max_age_seconds)
        failed = failures_since(path.parent, report["created_at"])
        report["ranked_candidate_ids"] = [key for key in report["ranked_candidate_ids"] if key not in failed]
        return report
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return None
