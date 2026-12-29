"""Local field evidence for Android release tests and independent client trials."""

import argparse
import hashlib
import json
import math
import random
import re
import sqlite3
import statistics
import subprocess
import time
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from benchmark.calibration import _read, _stamp
from dashboard.data import _safe_action, _strict_qualified, _validate_health, _validate_summary
from utils.evidence import saved_evidence_status
from utils.scan_state import deserialize_proxy

BUILD_PATTERN = re.compile(r"(?:[a-f0-9]{40}|[0-9]+(?:[.][0-9]+){2}(?:[-+][a-zA-Z0-9.]{1,24})?)")
MODES = ("mtproto", "telegram", "webproxy")
WINDOWS = {0: (0, 180), 5: (240, 360), 30: (1680, 1920), 120: (6900, 7500)}
REQUIRED_WINDOWS = (0, 5, 30)
MIN_PAIRS = 18
MIN_DAYS = 3
ARMS = ("baseline", "candidate")
CASES = (
    "fresh-install",
    "upgrade-from-3.4",
    "upgrade-from-rc3",
    "upgrade-from-beta3",
    "clipboard-paste",
    "rollback-preserves-data",
    "offline-recovery",
    "dashboard-touch-320",
    "browser-opens",
    "telegram-handoff",
    "fresh-message",
    "ctrl-c-partial",
    "force-stop-resume",
    "screen-off-resume",
    "network-switch",
    "parallel-scan-lock",
    "disk-full-recovery",
    "clock-change-expiry",
    "web-relay-client",
    "media-dc-route",
    "media-digest",
    "media-cancel-budget",
    "media-reconnect-route",
    "media-logout",
    "media-proxy-only",
    "public-install",
    "novice-first-connection",
)
OUTCOMES = ("fresh-message", "failed", "cancelled", "network-outage", "unconfirmed")
DEFAULT_DB = Path.home() / ".local" / "share" / "revmamad" / "field.sqlite3"
CONTRACT = "telegram-message-v1"
DDL = """
CREATE TABLE IF NOT EXISTS contexts (
 id TEXT PRIMARY KEY, metadata TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS cases (
 context TEXT NOT NULL REFERENCES contexts, scenario TEXT NOT NULL, status TEXT NOT NULL,
 artifact_sha TEXT NOT NULL, observed REAL NOT NULL);
CREATE TABLE IF NOT EXISTS novices (
 participant TEXT PRIMARY KEY, context TEXT NOT NULL REFERENCES contexts,
 status TEXT NOT NULL, artifact_sha TEXT NOT NULL UNIQUE, observed REAL NOT NULL);
CREATE TABLE IF NOT EXISTS pairs (
 id TEXT PRIMARY KEY, context TEXT NOT NULL REFERENCES contexts, sealed REAL NOT NULL,
 payload TEXT NOT NULL, checksum TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
 run_id TEXT PRIMARY KEY, pair TEXT NOT NULL REFERENCES pairs);
CREATE TABLE IF NOT EXISTS attempts (
 pair TEXT NOT NULL REFERENCES pairs, endpoint TEXT NOT NULL, minutes INTEGER NOT NULL,
 started REAL NOT NULL, monotonic_start REAL NOT NULL, outcome TEXT, elapsed REAL,
 PRIMARY KEY (pair,endpoint,minutes));
"""


def encoded(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def open_db(path):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(DDL)
    return db


def register(
    db, *, device, network, environment, profile, android, termux, telegram, build="unknown", cohort="pilot"
):
    for alias, prefix in ((device, "d"), (network, "n")):
        if not re.fullmatch(prefix + r"[0-9]{2,3}", alias):
            raise ValueError("Use study aliases such as d01 and n01")
    if build != "unknown" and not BUILD_PATTERN.fullmatch(build):
        raise ValueError("Use a release version or a full Git commit")
    if cohort not in ("pilot", "evaluation"):
        raise ValueError("Unknown cohort")
    if environment not in ("physical", "emulator", "host"):
        raise ValueError("Unknown device class")
    for version in (android, termux, telegram):
        if not re.fullmatch(r"(?:unknown|[0-9]+(?:[.][0-9]+){0,4}(?:[-+][a-zA-Z0-9.]{1,16})?)", version):
            raise ValueError("Use a software version number or unknown")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", profile):
        raise ValueError("Invalid local network profile")
    data = dict(
        cohort=cohort,
        tool_build=build,
        device=device,
        network=network,
        environment=environment,
        android=android,
        termux=termux,
        telegram=telegram,
        profile_hash=digest(profile),
    )
    key = digest(encoded(data))[:16]
    with db:
        db.execute("INSERT OR IGNORE INTO contexts VALUES (?,?)", (key, encoded(data)))
    return key


def context_data(db, key):
    row = db.execute("SELECT metadata FROM contexts WHERE id=?", (key,)).fetchone()
    if not row:
        raise ValueError("Unknown context")
    if digest(row[0])[:16] != key:
        raise ValueError("Changed field context")
    return json.loads(row[0])


def _evidence_hash(artifact):
    with Path(artifact).open("rb") as evidence:
        if not evidence.read(1):
            raise ValueError("Evidence file is empty")
        evidence.seek(0)
        return hashlib.file_digest(evidence, "sha256").hexdigest()


def record_case(db, context, scenario, status, artifact):
    context_data(db, context)
    if scenario not in CASES or status not in ("pass", "fail", "skipped"):
        raise ValueError("Invalid case or outcome")
    fingerprint = _evidence_hash(artifact)
    with db:
        db.execute(
            "INSERT INTO cases VALUES (?,?,?,?,?)", (context, scenario, status, fingerprint, time.time())
        )


def record_novice(db, context, participant, status, artifact):
    """One first-use trial per anonymous study alias, including unsuccessful attempts."""
    context_data(db, context)
    if not re.fullmatch(r"u[0-9]{2,4}", participant) or status not in ("pass", "fail"):
        raise ValueError("Use a participant alias such as u01 and pass or fail")
    fingerprint, now = _evidence_hash(artifact), time.time()
    try:
        with db:
            db.execute(
                "INSERT INTO novices VALUES (?,?,?,?,?)",
                (digest(participant), context, status, fingerprint, now),
            )
            db.execute(
                "INSERT INTO cases VALUES (?,?,?,?,?)",
                (context, "novice-first-connection", status, fingerprint, now),
            )
    except sqlite3.IntegrityError as exc:
        raise ValueError("Participant or artifact already recorded") from exc


def matrix(db, key=None):
    if key:
        context_data(db, key)
    contexts = [r[0] for r in db.execute("SELECT id FROM contexts ORDER BY id")]
    data = []
    for ident in [key] if key else contexts:
        metadata = context_data(db, ident)
        metadata.pop("profile_hash")
        events = db.execute(
            "SELECT scenario,status,artifact_sha,observed FROM cases WHERE context=? ORDER BY rowid", (ident,)
        ).fetchall()
        status = dict.fromkeys(CASES, "pending")
        for name, outcome, _, _ in events:
            # A skipped retry is visible in the evidence list, but does not
            # resolve an earlier failure or replace an actual observation.
            if outcome != "skipped" or status.get(name) == "pending":
                status[name] = outcome
        data.append(
            dict(
                id=ident,
                **metadata,
                cases=status,
                observations=len(events),
                evidence=[
                    dict(
                        scenario=n,
                        status=s,
                        sha256=h,
                        at_utc=datetime.fromtimestamp(t, timezone.utc).isoformat(),
                    )
                    for n, s, h, t in events
                ],
            )
        )
    return {
        "contexts": data,
        "required_cases": list(CASES),
        "physical_contexts": sum(c["environment"] == "physical" for c in data),
        "case_evidence": "operator-reported",
    }


def snapshot(doc, now):
    if (
        not isinstance(doc, dict)
        or doc.get("version") != 1
        or doc.get("mode") not in MODES
        or not isinstance(doc.get("rows"), list)
        or not isinstance(doc.get("summary"), dict)
    ):
        raise ValueError("Expected a Telegram snapshot.json")
    summary, rows, mode = doc["summary"], doc["rows"], doc["mode"]
    _validate_summary(summary)
    _validate_health(rows)
    if (
        not isinstance(summary.get("network"), str)
        or summary.get("verification_profile") != "telegram_session"
        or not re.fullmatch(r"[a-f0-9]{64}", str(summary.get("candidate_pool_digest", "")))
    ):
        raise ValueError("Strict Telegram scan with pool and network required")
    run = str(UUID(str(summary.get("run_id"))))
    start, end = _stamp(summary["started_at"]), _stamp(summary["completed_at"])
    if not start <= end <= now:
        raise ValueError("Scan or device time inconsistent")
    if "stage" not in summary:
        raise ValueError("Missing scan stage")
    incomplete = (
        summary.get("stage") != "complete"
        or summary.get("interrupted")
        or summary.get("coverage_limited")
        or summary.get("provisional")
        or summary.get("budget_exhausted")
        or summary.get("collection_complete") is False
    )
    if type(doc.get("version")) is not int or not isinstance(doc.get("source_reports"), list):
        raise ValueError("Invalid snapshot version or provenance")
    if (
        len(rows) != summary["eligible"]
        or min(10, len(rows)) != summary["displayed"]
        or summary["verified"] != summary.get("strict_verified")
        or summary["verified"] < len(rows)
        or not all(_strict_qualified(row) for row in rows)
    ):
        raise ValueError("Snapshot evidence and displayed counts disagree")
    policy = summary.get("ranking_policy")
    if policy not in ("v1", "v2-experimental"):
        raise ValueError("Unsupported ranking policy")
    top, rank_proof, links, states, seen = [], [], {}, Counter(), set()
    for raw in rows:
        family = "mtproto" if mode in ("mtproto", "telegram") else "webproxy"
        proxy = deserialize_proxy({**raw, "kind": family, "protocol": family})
        ident = digest(proxy.key())
        link = _safe_action(raw, mode, require_secret=True)
        if not ident or ident in seen or not link:
            raise ValueError("Invalid or duplicated snapshot candidate")
        seen.add(ident)
        state = saved_evidence_status(raw, now=now)
        states[state] += 1
        if len(top) < 10:
            top.append(ident)
            rank_proof.append(state)
            if state == "fresh" and not incomplete:
                links[ident] = link
    if incomplete:
        status = "incomplete-scan"
    elif not top:
        status = "no-result"
    elif links:
        status = "ranked"
    elif all(state == "expired" for state in rank_proof):
        status = "expired"
    else:
        status = "incomplete-evidence"
    ttl = summary.get("proof_max_age_seconds")
    if not isinstance(ttl, (int, float)) or isinstance(ttl, bool) or not 60 <= ttl <= 86400:
        raise ValueError("Invalid scan proof lifetime")
    if status == "no-result" and now >= end + ttl:
        status = "expired"
    usage = summary.get("data_budget")
    limit, measured = None, None
    if usage is not None:
        if not isinstance(usage, dict) or usage.get("scope") != "application_stream_bytes":
            raise ValueError("Invalid scan data accounting")
        limit, measured = usage.get("limit_bytes"), usage.get("used_bytes")
        if type(limit) is not int or type(measured) is not int or not 0 <= measured <= limit:
            raise ValueError("Invalid scan byte counters")
    return {
        "data_limit_bytes": limit,
        "application_bytes": measured,
        "run": run,
        "policy": policy,
        "snapshot_sha": digest(encoded(doc)),
        "status": status,
        "top": top,
        "rank_proof": rank_proof,
        "scan_seconds": round(end - start, 3),
        "proof_states": dict(states),
    }, links


def seal(db, context, baseline, candidate, *, baseline_build, candidate_build, now=None):
    now = time.time() if now is None else now
    metadata = context_data(db, context)
    for version in (baseline_build, candidate_build):
        if not BUILD_PATTERN.fullmatch(version):
            raise ValueError("Use a release version or a full Git commit for each build")
    arms = {}
    for arm, doc in zip(ARMS, (baseline, candidate), strict=True):
        arms[arm], _ = snapshot(doc, now)
        if digest(doc["summary"]["network"]) != metadata["profile_hash"]:
            raise ValueError("Snapshot and selected network context differ")
    for name, build in zip(ARMS, (baseline_build, candidate_build), strict=True):
        arms[name]["operator_build"] = build
    if arms["baseline"]["data_limit_bytes"] != arms["candidate"]["data_limit_bytes"]:
        raise ValueError("Pair differs in configured data limit")
    if baseline["mode"] != candidate["mode"]:
        raise ValueError("Pair must use the same mode")
    for field in (
        "candidate_pool_digest",
        "network",
        "selected",
        "retry_count",
        "requested_count",
        "time_budget_seconds",
        "data_budget_bytes",
        "verification_profile",
    ):
        if baseline["summary"].get(field) != candidate["summary"].get(field):
            raise ValueError(f"Pair differs in {field}")
    ends = [_stamp(d["summary"]["completed_at"]) for d in (baseline, candidate)]
    if max(ends) - min(ends) > 1800:
        raise ValueError("Paired scans finished more than 30 minutes apart")
    record = {
        "contract": CONTRACT,
        "mode": baseline["mode"],
        "context": context,
        "sealed": now,
        "pool": baseline["summary"]["candidate_pool_digest"],
        "arms": arms,
    }
    key, value = str(uuid4()), encoded(record)
    try:
        with db:
            db.execute("INSERT INTO pairs VALUES (?,?,?,?,?)", (key, context, now, value, digest(value)))
            for arm in arms.values():
                db.execute("INSERT INTO runs VALUES (?,?)", (arm["run"], key))
    except sqlite3.IntegrityError as exc:
        raise ValueError("Each scan may enter only one arm of one pair") from exc
    choices = {}
    for name, arm in arms.items():
        ranks = [i + 1 for i in range(len(arm["top"])) if unavailable_outcome(arm, i) is None]
        choices[name] = {"status": arm["status"], "count": len(ranks), "eligible_ranks": ranks}
    return {
        "pair": key,
        "seal_sha256": digest(value),
        "arms": choices,
    }


def pair_data(db, pair):
    row = db.execute("SELECT context,sealed,payload,checksum FROM pairs WHERE id=?", (pair,)).fetchone()
    if not row or digest(row[2]) != row[3]:
        raise ValueError("Unknown pair or changed seal")
    record = json.loads(row[2])
    if (record.get("contract"), record.get("context"), record.get("sealed")) != (CONTRACT, row[0], row[1]):
        raise ValueError("Inconsistent seal")
    return record


def unavailable_outcome(arm, index):
    """Return the reason a sealed rank cannot contribute a client observation."""
    if arm.get("status") == "incomplete-scan":
        return "incomplete-scan"
    if "rank_proof" in arm:
        state = arm["rank_proof"][index]
        if state != "fresh":
            return "expired" if state == "expired" else "incomplete-evidence"
    elif any(n for state, n in arm.get("proof_states", {}).items() if state != "fresh"):
        # Older seals removed stale candidates before numbering their choices.
        return "unknown-original-rank"
    return None


def selection(db, pair, arm, rank, minutes):
    record = pair_data(db, pair)
    if arm not in ARMS or minutes not in WINDOWS or not 1 <= rank <= len(record["arms"][arm]["top"]):
        raise ValueError("Rank or window is absent from sealed recommendations")
    sealed_arm = record["arms"][arm]
    if unavailable_outcome(sealed_arm, rank - 1):
        raise ValueError("Sealed rank has no eligible proof")
    return record, sealed_arm["top"][rank - 1]


def begin(db, pair, arm, rank, minutes, *, snapshot_path=None, now=None, monotonic=None):
    record, endpoint = selection(db, pair, arm, rank, minutes)
    link = None
    if snapshot_path is not None:
        doc = _read(snapshot_path)
        if digest(encoded(doc)) != record["arms"][arm]["snapshot_sha"]:
            raise ValueError("Original snapshot differs from seal")
        _, links = snapshot(doc, record["sealed"])
        link = links[endpoint]
    now = time.time() if now is None else now
    lo, hi = WINDOWS[minutes]
    if not lo <= now - record["sealed"] <= hi:
        raise ValueError("Outside the registered independent observation window")
    monotonic = time.monotonic() if monotonic is None else monotonic
    try:
        with db:
            db.execute(
                "INSERT INTO attempts VALUES (?,?,?,?,?,NULL,NULL)", (pair, endpoint, minutes, now, monotonic)
            )
    except sqlite3.IntegrityError as exc:
        raise ValueError("This endpoint already has an attempt in this window") from exc
    if link:
        try:
            subprocess.run(
                ["termux-open-url", link],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
        except (OSError, subprocess.SubprocessError):
            finish(db, pair, arm, rank, minutes, "unconfirmed", same_proxy=False)
            raise ValueError("Local link launcher failed; attempt recorded as unconfirmed") from None
    return {"started": True, "rank": rank, "window_minutes": minutes}


def finish(db, pair, arm, rank, minutes, outcome, *, same_proxy, now=None, monotonic=None):
    _, endpoint = selection(db, pair, arm, rank, minutes)
    if outcome not in OUTCOMES or outcome == "fresh-message" and not same_proxy:
        raise ValueError("Fresh-message success requires verification of the active proxy")
    now = time.time() if now is None else now
    monotonic = time.monotonic() if monotonic is None else monotonic
    row = db.execute(
        "SELECT started,monotonic_start FROM attempts WHERE pair=? AND endpoint=? AND minutes=?",
        (pair, endpoint, minutes),
    ).fetchone()
    if not row:
        raise ValueError("Start a new client attempt first")
    elapsed = monotonic - row[1]
    if elapsed < 0 or abs(elapsed - (now - row[0])) > 2:
        raise ValueError("Clock changed during client attempt")
    if outcome == "fresh-message" and elapsed > 30:
        outcome = "late-message"
    with db:
        changed = db.execute(
            "UPDATE attempts SET outcome=?, elapsed=? WHERE pair=? AND endpoint=? "
            "AND minutes=? AND outcome IS NULL",
            (outcome, round(elapsed, 3), pair, endpoint, minutes),
        )
        if changed.rowcount != 1:
            raise ValueError("Observation already closed")
    return {"outcome": outcome, "elapsed_seconds": round(elapsed, 3)}


KNOWN_FAILURES = {"failed", "late-message", "no-result", "expired"}


def top_outcome(arm, measured, depth):
    if not arm["top"]:
        return arm["status"]
    outcomes = [
        unavailable_outcome(arm, i) or measured.get(endpoint) or "missing"
        for i, endpoint in enumerate(arm["top"][:depth])
    ]
    if "fresh-message" in outcomes:
        return "fresh-message"
    if len(set(outcomes)) == 1:
        return outcomes[0]
    return "failed" if all(o in KNOWN_FAILURES for o in outcomes) else "unresolved"


def summarize(counts):
    total, successes = sum(counts.values()), counts["fresh-message"]
    unresolved = total - successes - sum(counts[o] for o in KNOWN_FAILURES)
    return {
        "all_pairs": total,
        "outcomes": dict(counts),
        "observed_successes": successes,
        "unresolved": unresolved,
        "success_bounds": [successes / total, (successes + unresolved) / total] if total else None,
    }


def paired_summary(days):
    values = [v for group in days.values() for v in group]
    info = {
        "resolved_pairs": len(values),
        "independent_days": len(days),
        "difference_percentage_points": None,
        "day_cluster_bootstrap_95_pp": None,
    }
    if values:
        info["difference_percentage_points"] = 100 * sum(values) / len(values)
    if len(days) >= MIN_DAYS and len(values) >= MIN_PAIRS:
        groups = list(days.values())
        rng = random.Random(541)
        means = []
        for _ in range(2000):
            samples = rng.choices(groups, k=len(groups))
            means.append(100 * sum(sum(s) for s in samples) / sum(len(s) for s in samples))
        means.sort()
        info["day_cluster_bootstrap_95_pp"] = [means[49], means[1949]]
    return info


def _observations(db, key, record):
    """Reject inconsistent timestamps or outcomes instead of counting corrupt rows."""
    endpoints = {e for arm in record["arms"].values() for e in arm["top"]}
    for minutes, endpoint, started, outcome, elapsed in db.execute(
        "SELECT minutes,endpoint,started,outcome,elapsed FROM attempts WHERE pair=? "
        "ORDER BY minutes,started,endpoint",
        (key,),
    ):
        if minutes not in WINDOWS or endpoint not in endpoints:
            raise ValueError("Inconsistent observation")
        lo, hi = WINDOWS[minutes]
        if (
            not lo <= started - record["sealed"] <= hi
            or (outcome is None) != (elapsed is None)
            or (outcome is not None and outcome not in (*OUTCOMES, "late-message"))
            or (elapsed is not None and (not math.isfinite(elapsed) or elapsed < 0))
            or (outcome == "fresh-message" and elapsed > 30)
        ):
            raise ValueError("Inconsistent observation")
        yield minutes, endpoint, started, outcome, elapsed


def report(db):
    groups = defaultdict(list)
    for (key,) in db.execute("SELECT id FROM pairs ORDER BY sealed,id"):
        record = pair_data(db, key)
        versions = tuple((record["arms"][a]["operator_build"], record["arms"][a]["policy"]) for a in ARMS)
        group = (record["context"], record["mode"], versions)
        measures = [(m, e, outcome) for m, e, _, outcome, _ in _observations(db, key, record)]
        groups[group].append((record, measures))
    results = []
    for (context, mode, versions), pairs in groups.items():
        metadata = context_data(db, context)
        metadata.pop("profile_hash")
        windows = {}
        complete = Counter()
        resolved_days = {}
        for minutes in WINDOWS:
            metrics = {a: {n: Counter() for n in (1, 3, 10)} for a in ARMS}
            slots = {a: Counter() for a in ARMS}
            days = defaultdict(list)
            for index, (record, measures) in enumerate(pairs):
                observed = {endpoint: outcome for m, endpoint, outcome in measures if m == minutes}
                first = []
                for arm in ARMS:
                    sealed = record["arms"][arm]
                    for i, endpoint in enumerate(sealed["top"]):
                        slot = unavailable_outcome(sealed, i) or observed.get(endpoint) or "missing"
                        slots[arm][slot] += 1
                    for depth, counts in metrics[arm].items():
                        outcome = top_outcome(record["arms"][arm], observed, depth)
                        counts[outcome] += 1
                        if depth == 1:
                            first.append(outcome)
                if all(o == "fresh-message" or o in KNOWN_FAILURES for o in first):
                    day = datetime.fromtimestamp(record["sealed"], timezone.utc).date().isoformat()
                    days[day].append(int(first[1] == "fresh-message") - int(first[0] == "fresh-message"))
                    if minutes in REQUIRED_WINDOWS:
                        complete[index] += 1
                        resolved_days[index] = day
            windows[minutes] = {
                "arms": {
                    a: {n: summarize(c) for n, c in by_depth.items()} for a, by_depth in metrics.items()
                },
                "paired_top1": paired_summary(days),
                "top10_slots": {arm: dict(counts) for arm, counts in slots.items()},
            }
        paired_days = [resolved_days[i] for i, count in complete.items() if count == len(REQUIRED_WINDOWS)]
        timing = {}
        for arm in ARMS:
            scans = [r["arms"][arm]["scan_seconds"] for r, _ in pairs]
            sizes = [
                r["arms"][arm]["application_bytes"]
                for r, _ in pairs
                if r["arms"][arm]["application_bytes"] is not None
            ]
            timing[arm] = {
                "scan_seconds_median": statistics.median(scans),
                "application_bytes_median": statistics.median(sizes) if sizes else None,
                "byte_observations": len(sizes),
            }
        results.append(
            {
                "scan_metrics": timing,
                "context": context,
                **metadata,
                "mode": mode,
                "build_and_policy": dict(zip(ARMS, versions)),
                "pairs": len(pairs),
                "paired_top1_all_required": {
                    "resolved_pairs": len(paired_days),
                    "independent_days": len(set(paired_days)),
                },
                "windows": windows,
            }
        )
    return {
        "contract": CONTRACT,
        "evidence": "operator-observed-telegram-client",
        "sealed_pairs": sum(len(records) for records in groups.values()),
        "strata": results,
    }


def audit(db):
    """Export rank-equivalence and observations using aliases local to each pair."""
    trials = []
    for key, checksum in db.execute("SELECT id,checksum FROM pairs ORDER BY sealed,id"):
        record = pair_data(db, key)
        arms = record["arms"]
        aliases = {}
        for name in ARMS:
            for endpoint in arms[name]["top"]:
                if endpoint not in aliases:
                    aliases[endpoint] = f"p{len(aliases) + 1:02d}"
        observations = []
        for minutes, endpoint, started, outcome, elapsed in _observations(db, key, record):
            observations.append(
                {
                    "minutes": minutes,
                    "candidate": aliases[endpoint],
                    "seconds_from_seal": round(started - record["sealed"], 3),
                    "outcome": outcome or "missing",
                    "elapsed_seconds": elapsed,
                }
            )
        trials.append(
            {
                "pair": key,
                "context": record["context"],
                "mode": record["mode"],
                "day_utc": datetime.fromtimestamp(record["sealed"], timezone.utc).date().isoformat(),
                "seal_sha256": checksum,
                "arms": {
                    name: {
                        "build": arm["operator_build"],
                        "policy": arm["policy"],
                        "status": arm["status"],
                        "top": [aliases[e] for e in arm["top"]],
                        "rank_outcomes_at_seal": [
                            unavailable_outcome(arm, i) or "eligible" for i in range(len(arm["top"]))
                        ],
                    }
                    for name, arm in arms.items()
                },
                "app_observations": observations,
            }
        )
    return {"contract": CONTRACT, "pairs": trials}


def cli(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    sub = parser.add_subparsers(dest="action", required=True)
    reg = sub.add_parser("register", help="Declare a local device/network context")
    for name in ("device", "network", "profile", "android", "termux", "telegram", "build"):
        reg.add_argument("--" + name, required=True)
    reg.add_argument("--environment", required=True, choices=("physical", "emulator", "host"))
    reg.add_argument("--cohort", default="pilot", choices=("pilot", "evaluation"))
    grid = sub.add_parser("matrix")
    grid.add_argument("--context")
    case = sub.add_parser("case")
    case.add_argument("context")
    case.add_argument("scenario", choices=CASES)
    case.add_argument("status", choices=("pass", "fail", "skipped"))
    case.add_argument("artifact", type=Path)
    novice = sub.add_parser("novice", help="Record one observed first use per alias and evidence file")
    novice.add_argument("context")
    novice.add_argument("participant", help="Study alias only, e.g. u01")
    novice.add_argument("status", choices=("pass", "fail"))
    novice.add_argument("artifact", type=Path)
    pair = sub.add_parser("seal")
    pair.add_argument("context")
    for a in ARMS:
        pair.add_argument(a, type=Path)
        pair.add_argument("--" + a + "-build", required=True)
    for action in ("begin", "finish", "guide"):
        trial = sub.add_parser(action)
        trial.add_argument("pair")
        trial.add_argument("arm", choices=ARMS)
        trial.add_argument("rank", type=int, choices=range(1, 11))
        trial.add_argument("minutes", type=int, choices=WINDOWS)
        if action in ("begin", "guide"):
            trial.add_argument(
                "--open-snapshot",
                type=Path,
                dest="snapshot_path",
                help="Open this sealed rank locally using termux-open-url",
            )
            if action == "guide":
                trial.add_argument("--wait", action="store_true", help="Count down to this window in Persian")
        else:
            trial.add_argument("outcome", choices=OUTCOMES)
            trial.add_argument("--same-proxy", action="store_true")
    sub.add_parser("audit", help="Export shareable paired ranks and independent app observations")
    sub.add_parser("report")
    ready = sub.add_parser(
        "readiness", help="Check release evidence for one candidate build, without promoting"
    )
    ready.add_argument("--build", help="Defaults to the running version")
    args = vars(parser.parse_args(argv))
    path, action = args.pop("db"), args.pop("action")
    try:
        with closing(open_db(path)) as db:
            if action == "register":
                result = {"context": register(db, **args)}
            elif action == "case":
                record_case(db, **args)
                result = {"recorded": True}
            elif action == "novice":
                record_novice(db, **args)
                result = {"recorded": True}
            elif action == "matrix":
                result = matrix(db, args["context"])
            elif action == "seal":
                for a in ARMS:
                    args[a] = _read(args[a])
                result = seal(db, **args)
            elif action == "begin":
                result = begin(db, **args)
            elif action == "finish":
                result = finish(db, **args)
            elif action == "guide":
                from benchmark.field_guide import guide

                result = guide(db, **args)
            elif action == "readiness":
                from benchmark.field_readiness import readiness

                result = readiness(db, **args)
            elif action == "audit":
                result = audit(db)
            else:
                result = report(db)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
        # Paths, URLs, raw input and per-user database contents stay local.
        print("Field command failed. Check the context, snapshots, observation window and command arguments.")
        if type(exc) is ValueError and exc.args and str(exc) in PUBLIC_ERRORS:
            print(str(exc))
        return 1
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


PUBLIC_ERRORS = {
    "Inconsistent observation",
    "Changed field context",
    "Evidence file is empty",
    "Use a participant alias such as u01 and pass or fail",
    "Participant or artifact already recorded",
    "Use a release version or a full Git commit",
    "Unknown context",
    "Pair must use the same mode",
    "Snapshot and selected network context differ",
    "Each scan may enter only one arm of one pair",
    "Outside the registered independent observation window",
    "This endpoint already has an attempt in this window",
    "Observation already closed",
    "Fresh-message success requires verification of the active proxy",
    "Local link launcher failed; attempt recorded as unconfirmed",
    "Clock changed during client attempt",
    "Original snapshot differs from seal",
    "Rank or window is absent from sealed recommendations",
    "Sealed rank has no eligible proof",
}


if __name__ == "__main__":
    raise SystemExit(cli())
