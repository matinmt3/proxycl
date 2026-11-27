"""Synthetic observations validate accounting logic; they never enter the field ledger."""

import copy
import json
import time
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from benchmark import field
from tests.test_v4_engine import qualified


def snapshot(now, *, empty=False, host="proxy.example"):
    when = now - 15
    result = qualified(stamp=when)
    row = result.to_dict(now=when)
    for name in ("server", "tg_link", "web_link"):
        row[name] = row[name].replace("proxy.example", host)
    stamp = datetime.fromtimestamp(when, timezone.utc).isoformat()
    count = int(not empty)
    return {
        "version": 1,
        "mode": "mtproto",
        "source_reports": [],
        "summary": {
            "network": "wifi",
            "run_id": str(uuid4()),
            "ranking_policy": "v1",
            "started_at": stamp,
            "completed_at": stamp,
            "stage": "complete",
            "candidate_pool_digest": "f" * 64,
            "retry_count": 3,
            "verification_profile": "telegram_session",
            "collected": 1,
            "selected": 1,
            "tested": 1,
            "verified": count,
            "strict_verified": count,
            "eligible": count,
            "displayed": count,
            "failure_counts": {},
            "proof_max_age_seconds": 1800,
        },
        "rows": [] if empty else [row],
    }


@pytest.fixture
def study(tmp_path):
    with closing(field.open_db(tmp_path / "field.sqlite")) as db:
        key = field.register(
            db,
            device="d01",
            network="n01",
            environment="host",
            profile="wifi",
            android="unknown",
            termux="unknown",
            telegram="unknown",
        )
        yield db, key


def pair(study, left, right, now):
    return field.seal(*study, left, right, baseline_build="4.0.0-rc.3", candidate_build="5.0.0-dev", now=now)[
        "pair"
    ]


def test_matrix_requires_evidence_and_keeps_private_data_local(study, tmp_path):
    db, context = study
    assert set(field.matrix(db)["contexts"][0]["cases"].values()) == {"pending"}
    artifact = tmp_path / "private.txt"
    artifact.write_text("confidential")
    field.record_case(db, context, "ctrl-c-partial", "fail", artifact)
    field.record_case(db, context, "ctrl-c-partial", "pass", artifact)
    grid = field.matrix(db, context)
    assert grid["contexts"][0]["cases"]["ctrl-c-partial"] == "pass"
    assert grid["contexts"][0]["observations"] == 2 and grid["physical_contexts"] == 0
    assert "confidential" not in json.dumps(grid) and "private.txt" not in json.dumps(grid)
    with pytest.raises(FileNotFoundError):
        field.record_case(db, context, "fresh-message", "pass", tmp_path / "missing")


def test_no_result_and_missing_stay_in_denominator(study):
    now = time.time()
    left, right = snapshot(now, empty=True), snapshot(now)
    trial = pair(study, left, right, now)
    db, _ = study
    stats = field.report(db)["strata"][0]["windows"][0]
    assert stats["arms"]["baseline"][1]["outcomes"] == {"no-result": 1}
    assert stats["arms"]["candidate"][1]["outcomes"] == {"missing": 1}
    assert stats["paired_top1"]["resolved_pairs"] == 0
    field.begin(db, trial, "candidate", 1, 0, now=now, monotonic=11)
    with pytest.raises(ValueError, match="active proxy"):
        field.finish(
            db, trial, "candidate", 1, 0, "fresh-message", same_proxy=False, now=now + 7, monotonic=18
        )
    field.finish(db, trial, "candidate", 1, 0, "fresh-message", same_proxy=True, now=now + 7, monotonic=18)
    report = field.report(db)
    assert report["strata"][0]["windows"][0]["paired_top1"]["difference_percentage_points"] == 100
    assert report["strata"][0]["windows"][5]["arms"]["candidate"][1]["unresolved"] == 1
    assert "proxy.example" not in str(db.execute("SELECT payload FROM pairs").fetchone())
    assert not any(x in json.dumps(report) for x in ("tg://", "wifi", "proxy.example", "secret"))
    assert field.report(db) == report


def test_stale_seal_distinct_from_empty_and_no_reusing_runs(study):
    now = time.time()
    left, right = snapshot(now - 90000), snapshot(now - 90000)
    trial = pair(study, left, right, now)
    assert field.pair_data(study[0], trial)["arms"]["baseline"]["status"] == "expired"
    with pytest.raises(ValueError, match="only one"):
        pair(study, left, right, now)
    assert field.report(study[0])["sealed_pairs"] == 1


def test_matching_input_and_independent_window_required(study):
    db, _ = study
    now = time.time()
    left, right = snapshot(now), snapshot(now)
    right["summary"]["network"] = "mobile"
    with pytest.raises(ValueError, match="network context"):
        pair(study, left, right, now)
    right["summary"]["network"] = "wifi"
    trial = pair(study, left, right, now)
    with pytest.raises(ValueError, match="window"):
        field.begin(db, trial, "baseline", 1, 5, now=now + 180)
    field.begin(db, trial, "baseline", 1, 5, now=now + 295, monotonic=10)
    with pytest.raises(ValueError, match="already has"):
        field.begin(db, trial, "candidate", 1, 5, now=now + 296)
    with pytest.raises(ValueError, match="Clock"):
        field.finish(db, trial, "baseline", 1, 5, "failed", same_proxy=False, now=now + 344, monotonic=11)
    field.finish(db, trial, "baseline", 1, 5, "fresh-message", same_proxy=True, now=now + 331, monotonic=46)
    with pytest.raises(ValueError, match="already closed"):
        field.finish(db, trial, "candidate", 1, 5, "failed", same_proxy=False, now=now + 332, monotonic=47)
    stats = field.report(db)["strata"][0]["windows"][5]["arms"]
    assert stats["baseline"][1]["outcomes"] == stats["candidate"][1]["outcomes"] == {"late-message": 1}


@pytest.mark.parametrize(
    "flags",
    [
        {"interrupted": True, "stage": "stopped"},
        {"coverage_limited": True},
        {"provisional": True},
        {"budget_exhausted": True, "stop_reason": "data_budget"},
        {"collection_complete": False, "stop_reason": "feed_data_budget"},
    ],
)
def test_incomplete_arm_stays_in_denominator_even_if_other_arm_confirms_same_proxy(study, flags):
    now = time.time()
    db, _ = study
    left, right = snapshot(now), snapshot(now)
    right["summary"].update(flags)
    trial = pair(study, left, right, now)
    with pytest.raises(ValueError, match="no eligible proof"):
        field.begin(db, trial, "candidate", 1, 0, now=now)
    field.begin(db, trial, "baseline", 1, 0, now=now, monotonic=1)
    field.finish(db, trial, "baseline", 1, 0, "fresh-message", same_proxy=True, now=now + 1, monotonic=2)
    for window in field.report(db)["strata"][0]["windows"].values():
        for metrics in window["arms"]["candidate"].values():
            assert metrics["all_pairs"] == metrics["unresolved"] == 1
            assert metrics["outcomes"] == {"incomplete-scan": 1}
            assert metrics["success_bounds"] == [0, 1]
        assert window["paired_top1"]["resolved_pairs"] == 0
    assert field.audit(db)["pairs"][0]["arms"]["candidate"]["rank_outcomes_at_seal"] == ["incomplete-scan"]


def test_expired_first_slot_is_not_replaced_or_filled_from_beyond_top_ten(study):
    db, context = study
    now = time.time()
    src = snapshot(now)
    src["rows"] = [
        snapshot(now if i else now - 4000, host=f"rank{i+1}.example")["rows"][0] for i in range(11)
    ]
    src["summary"].update(
        collected=11, selected=11, tested=11, verified=11, strict_verified=11, eligible=11, displayed=10
    )
    baseline = copy.deepcopy(src)
    baseline["summary"]["run_id"] = str(uuid4())
    baseline["rows"][0] = snapshot(now, host="rank1.example")["rows"][0]
    result = field.seal(db, context, baseline, src, baseline_build="4.0.0", candidate_build="5.0.0", now=now)
    trial = result["pair"]
    assert result["arms"]["candidate"]["eligible_ranks"] == list(range(2, 11))
    arm, links = field.snapshot(src, now)
    assert len(arm["top"]) == 10 and len(links) == 9
    assert all("rank11.example" not in link for link in links.values())
    with pytest.raises(ValueError, match="no eligible proof"):
        field.begin(db, trial, "candidate", 1, 0, now=now)
    field.begin(db, trial, "baseline", 1, 0, now=now, monotonic=1)
    field.finish(db, trial, "baseline", 1, 0, "fresh-message", same_proxy=True, now=now + 1, monotonic=2)
    field.begin(db, trial, "candidate", 2, 0, now=now + 2, monotonic=3)
    field.finish(db, trial, "candidate", 2, 0, "fresh-message", same_proxy=True, now=now + 3, monotonic=4)
    stats = field.report(db)["strata"][0]["windows"][0]["arms"]["candidate"]
    assert stats[1]["outcomes"] == {"expired": 1}
    assert stats[3]["outcomes"] == stats[10]["outcomes"] == {"fresh-message": 1}
    audit = field.audit(db)["pairs"][0]["arms"]
    assert audit["baseline"]["top"] == audit["candidate"]["top"]
    assert audit["candidate"]["rank_outcomes_at_seal"] == ["expired"] + ["eligible"] * 9


def test_old_filtered_seal_has_unknown_original_position():
    arm = {"top": ["endpoint"], "status": "ranked", "proof_states": {"fresh": 1, "expired": 1}}
    assert field.top_outcome(arm, {"endpoint": "fresh-message"}, 1) == "unknown-original-rank"


def test_integrity_and_local_telegram_link_handoff(study, tmp_path, monkeypatch):
    now = time.time()
    left, right = snapshot(now), snapshot(now)
    trial = pair(study, left, right, now)
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(right))
    with pytest.raises(ValueError, match="differs from seal"):
        field.begin(study[0], trial, "baseline", 1, 0, snapshot_path=path, now=now)
    expected = left["rows"][0]["tg_link"]
    invoked = []
    monkeypatch.setattr(field.subprocess, "run", lambda args, **kwargs: invoked.append(args))
    path.write_text(json.dumps(left))
    field.begin(study[0], trial, "baseline", 1, 0, snapshot_path=path, now=now)
    assert invoked == [["termux-open-url", expected]]
    study[0].execute("UPDATE pairs SET payload='{}'")
    with pytest.raises(ValueError, match="changed seal"):
        field.report(study[0])


def test_quantiles_and_top_three_missing():
    days = defaultdict(list, {str(i): [1, 0, 0, 1, 0, -1] for i in range(3)})
    first = field.paired_summary(days)
    assert first == field.paired_summary(days)
    assert first["day_cluster_bootstrap_95_pp"] is not None
    arm = {"top": ["a", "b"]}
    assert field.top_outcome(arm, {"a": "failed"}, 3) == "unresolved"
    assert field.top_outcome(arm, {"b": "fresh-message"}, 3) == "fresh-message"


def test_nonmatching_data_budgets_and_byte_reporting(study):
    now = time.time()
    left, right = snapshot(now), snapshot(now)
    right["summary"]["data_budget"] = {
        "scope": "application_stream_bytes",
        "limit_bytes": 1000,
        "used_bytes": 800,
    }
    with pytest.raises(ValueError, match="data limit"):
        pair(study, left, right, now)
    left["summary"]["data_budget"] = copy.deepcopy(right["summary"]["data_budget"])
    left["summary"]["data_budget"]["used_bytes"] = 900
    pair(study, left, right, now)
    metrics = field.report(study[0])["strata"][0]["scan_metrics"]
    assert metrics["baseline"]["application_bytes_median"] == 900
    assert metrics["candidate"]["application_bytes_median"] == 800


def test_empty_cli_and_validation(tmp_path, capsys):
    path = str(tmp_path / "field.sqlite")
    assert field.cli(["--db", path, "report"]) == 0
    assert json.loads(capsys.readouterr().out)["strata"] == []
    assert field.cli(["--db", path, "matrix", "--context", "secret-account-url"]) == 1
    assert "secret-account-url" not in capsys.readouterr().out
