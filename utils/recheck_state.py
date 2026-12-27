"""Last completed spot checks, scoped to their original observations.

These records can veto a link or annotate a row, never extend the life of a
proof. No endpoint, secret or account data is stored in this file.
"""

import hashlib
import math
import re
import time
from pathlib import Path

from utils.user_sources import atomic_document, read_document

NAME = "last-rechecks.json"


def _number(value):
    return type(value) in (float, int) and 0 <= value < 1e15 and math.isfinite(value)


def _records(folder):
    try:
        values = read_document(Path(folder) / NAME, {})
    except (OSError, ValueError):
        return {}
    if not isinstance(values, dict):
        return {}
    now = time.time()
    return {
        key: value
        for key, value in values.items()
        if re.fullmatch("[0-9a-f]{64}", key)
        and isinstance(value, dict)
        and type(value.get("failed")) is bool
        and _number(value.get("at"))
        and now - 86400 < value["at"] <= now
        and _number(value.get("sample"))
        and (value.get("p95") is None or _number(value["p95"]))
    }


def _last_failure(record):
    """Older records only contain the outcome and time of the latest check."""
    if record.get("failed"):
        return record["at"]
    stamp = record.get("last_failure_at")
    if _number(stamp) and stamp <= record["at"]:
        return stamp
    return None


def slower(previous, current):
    """Flag a large change for review without changing the calibrated score."""
    return _number(previous) and _number(current) and current >= max(previous * 2, previous + 250)


def record_rechecks(folder, original, measured):
    """Called under the output lock, only for a complete, non-provisional run."""
    checked = {r["candidate_id"]: r for r in measured}
    records = _records(folder)
    now = time.time()
    for identity, row in original.items():
        new = checked.get(identity)
        records[identity] = {
            "sample": row["latest_observed_at"],
            "at": now,
            "failed": new is None,
            # A recovered protocol link is not a new successful download.
            "last_failure_at": now if new is None else _last_failure(records.get(identity, {})),
            "p95": new["telegram_p95_ms"] if new else None,
            "previous_p95": row.get("recheck_p95_ms", row.get("telegram_p95_ms")),
        }
    # Keep only recent records. Fresh scans have a different sample timestamp.
    keys = sorted(records, key=lambda k: records[k]["at"], reverse=True)[:512]
    atomic_document(Path(folder) / NAME, {k: records[k] for k in keys})


def apply_rechecks(folder, rows):
    """Annotate previously saved rows. A failed check can only remove actions."""
    records = _records(folder)
    for row in rows:
        if not isinstance(row, dict):
            continue
        for key in ("last_recheck_failed", "last_recheck_at", "recheck_p95_ms", "recheck_high_latency"):
            row.pop(key, None)
        if not records:
            continue
        identity = row.get("candidate_id")
        if not identity and row.get("secret"):
            prefix = "webproxy:" if Path(folder).name == "webproxy" else ""
            raw = f"{prefix}{row.get('server')}:{row.get('port')}:{row['secret']}"
            identity = hashlib.sha256(raw.encode()).hexdigest()
        record = records.get(identity) if isinstance(identity, str) else None
        if not record or record["sample"] != row.get("latest_observed_at"):
            continue
        row.update(last_recheck_at=record["at"], last_recheck_failed=record["failed"])
        if record["failed"]:
            row["tg_link"] = row["web_link"] = None
        else:
            row["recheck_p95_ms"] = record["p95"]
            previous = record.get("previous_p95", row.get("telegram_p95_ms"))
            row["recheck_high_latency"] = slower(previous, record["p95"])


def failures_since(folder, timestamp):
    """Exclude a media ranking invalidated by a later failed protocol check."""
    return {
        key
        for key, record in _records(folder).items()
        if (failed_at := _last_failure(record)) is not None and failed_at >= timestamp
    }
