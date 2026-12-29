"""Network-local observations. Feedback can reorder a retest, never qualify a link."""

import hashlib
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

from utils.user_sources import atomic_document, read_document

OUTCOMES = ("ok", "slow", "media_slow", "drops", "failed", "unsure")
EVENTS = OUTCOMES + ("pass", "miss")
DAY = 86400
NAME = "experience-v1.json"
MAX_EVENTS = 3000


def _events(folder):
    now = time.time()
    items = read_document(Path(folder) / NAME, [])
    if not isinstance(items, list) or len(items) > MAX_EVENTS:
        raise ValueError("Invalid local experience history")
    valid = []
    for item in items:
        if not (
            isinstance(item, list)
            and len(item) == 3
            and type(item[0]) in (int, float)
            and isinstance(item[1], str)
            and re.fullmatch("[0-9a-f]{64}", item[1])
            and item[2] in EVENTS
        ):
            raise ValueError("Invalid local experience record")
        if 0 <= now - item[0] < 30 * DAY:
            valid.append(item)
    return valid


def _read(folder):
    try:
        return _events(folder)
    except (ValueError, OSError):
        return []


def _append(folder, values):
    # Caller holds OutputRootLock. Never store a link, secret, message or user identifier.
    rows = _events(folder)
    now = time.time()
    for key, state in values:
        if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key) or state not in EVENTS:
            raise ValueError("Invalid local observation")
        rows.append([now, key, state])
    atomic_document(Path(folder) / NAME, rows[-MAX_EVENTS:])


def feedback(folder, identity, outcome):
    if outcome not in OUTCOMES:
        raise ValueError("Choose a supported feedback option")
    _append(folder, [(identity, outcome)])


def measured(folder, ids, accepted):
    _append(folder, [(key, "pass" if key in accepted else "miss") for key in ids])


def report(folder):
    records = _read(folder)
    now = time.time()

    def summary(days):
        counts = Counter(event for stamp, _, event in records if now - stamp < days * DAY)
        return {
            **{name: counts[name] for name in OUTCOMES},
            "reports": sum(counts[name] for name in OUTCOMES),
            "checks": counts["pass"] + counts["miss"],
            "qualified": counts["pass"],
        }

    hours = Counter(time.localtime(t).tm_hour for t, _, value in records if value == "pass")
    tested = Counter(time.localtime(t).tm_hour for t, _, value in records if value in ("pass", "miss"))
    return {
        "week": summary(7),
        "month": summary(30),
        "by_hour": [{"hour": h, "qualified": hours[h], "checks": tested[h]} for h in sorted(tested)],
    }


def stability(folder):
    """Consecutive successful independent checks, without extending any proof's TTL."""
    series = defaultdict(list)
    now = time.time()
    for stamp, key, event in _read(folder):
        if now - stamp > DAY:
            continue
        if event == "miss":
            series[key].clear()
        elif event == "pass" and (not series[key] or stamp - series[key][-1] >= 240):
            series[key].append(stamp)
    return {
        key: {"observations": len(times), "span_minutes": int((times[-1] - times[0]) / 60)}
        for key, times in series.items()
        if times
    }


def prioritize(candidates, config, mode, limit):
    """Reserve at most a third of a discovery batch for same-network, previously seen items."""
    from scan import mode_folder
    from utils.scan_state import HistoryStore

    if not config.scan.history_enabled or not candidates or not limit or limit < 3:
        return candidates
    history = HistoryStore(Path(config.output.folder) / ".state", config.scan.network, mode)
    weights = Counter()
    now = time.time()
    current_hour = time.localtime(now).tm_hour

    def add(stamp, key, score):
        age = now - stamp
        if 0 <= age < 30 * DAY:
            recent = 2 if age < 7 * DAY else 1
            same_hour = int(time.localtime(stamp).tm_hour == current_hour)
            weights[key] += score * (recent + same_hour)

    try:
        for run in history._runs():
            if run["summary"].get("provisional") is not False:
                continue
            for row in run["rows"]:
                # Passing baseline candidates omitted from a smaller finalist list are unobserved.
                if (
                    not row["qualified"]
                    and row["successes"] == row["attempts"]
                    and run["summary"].get("strategy") == "staged"
                    and row["attempts"] <= run["summary"].get("retry_count", config.testing.retries)
                ):
                    continue
                add(row["last_tested"], row["identity"], 1 if row["qualified"] else -1)
    except (ValueError, OSError, TypeError):
        pass
    for stamp, key, event in _read(mode_folder(config, mode)):
        add(stamp, key, {"pass": 1, "miss": -1, "ok": 1, "drops": -1, "failed": -1}.get(event, 0))

    def weight(proxy):
        return weights[hashlib.sha256(proxy.key().encode()).hexdigest()]

    favourites = sorted((p for p in candidates if weight(p) > 0), key=weight, reverse=True)[: limit // 3]
    promoted = {p.key() for p in favourites}
    others = [p for p in candidates if p.key() not in promoted]
    return favourites + [p for p in others if weight(p) >= 0] + [p for p in others if weight(p) < 0]


def record_current(config, mode, rank, identity, outcome):
    from dashboard.data import _saved_snapshot, _strict_qualified
    from scan import mode_folder, network_folder
    from utils.process_lock import OutputRootLock

    if type(rank) is not int or rank not in range(1, 11) or mode not in ("mtproto", "telegram", "webproxy"):
        raise ValueError("Select a Telegram result in the current top ten")
    with OutputRootLock(config.output.folder, operation="feedback"):
        view = _saved_snapshot(
            network_folder(config), mode, max_age_seconds=config.output.proof_max_age_minutes * 60
        )
        summary = view["summary"]
        row = next((r for r in view["rows"] if r["rank"] == rank), None)
        if (
            not row
            or row.get("candidate_id") != identity
            or summary.get("network") != config.scan.network
            or summary.get("provisional") is not False
            or summary.get("interrupted") is not False
            or row.get("evidence_status") != "fresh"
            or row.get("last_recheck_failed")
            or not _strict_qualified(row)
        ):
            raise ValueError("Result changed or expired. Refresh and recheck before giving feedback.")
        folder = mode_folder(config, mode)
        feedback(folder, identity, outcome)
        return {"saved": True, "experience": report(folder)}


def discovery_sources(config, limit):
    """Keep local inputs, sample distinct publishers, leave the catalog and ALL untouched."""
    from collector.budget_order import _indices
    from collector.health import SourceHealth
    from collector.provenance import publisher_identity

    sources = [s for s in config.sources if s.enabled]
    local = [s for s in sources if s.url.startswith(("file://", "manual://"))]
    remote = [s for s in sources if not s.url.startswith(("file://", "manual://"))]
    health = SourceHealth(config, "mtproto")
    available = [s for s in remote if health.cooldown_report(s) is None]
    order = [available[i] for i in _indices(available, health.rows(available))]
    distinct, other, seen = [], [], set()
    for source in order:
        owner = publisher_identity(source)
        if owner and owner in seen:
            other.append(source)
        else:
            distinct.append(source)
            seen.add(owner)
    return local + (distinct + other)[:limit]
