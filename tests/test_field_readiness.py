"""Synthetic, disposable field ledgers. These tests do not generate release evidence."""

import json
import time
from contextlib import closing
from pathlib import Path

import pytest

from benchmark import field, field_guide, field_readiness
from tests.test_v5_field import snapshot
from version import __version__

BASELINE = "5.0.0-beta.3"
NOW = 1735732800.0


@pytest.fixture
def db(tmp_path):
    with closing(field.open_db(tmp_path / "trials.sqlite")) as connection:
        yield connection


def context(db, **overrides):
    options = dict(
        device="d01",
        network="n01",
        environment="physical",
        profile="wifi",
        android="14",
        termux="0.118.3",
        telegram="11.1",
        build=__version__,
        cohort="evaluation",
    )
    return field.register(db, **(options | overrides))


def add_pair(db, key, now=NOW, baseline=BASELINE, candidate=__version__, profile="wifi", **overrides):
    left, right = snapshot(now), snapshot(now)
    left["summary"]["network"] = right["summary"]["network"] = profile
    right["summary"].update(overrides)
    return field.seal(db, key, left, right, baseline_build=baseline, candidate_build=candidate, now=now)[
        "pair"
    ]


def trials(db, key, count, *, windows=field.REQUIRED_WINDOWS, result="fresh-message", **kwargs):
    for i in range(count):
        now = NOW + (i % 3) * 86400 + i * 2400
        pair = add_pair(db, key, now=now, **kwargs)
        for minute in windows:
            start = now + minute * 60
            field.begin(db, pair, "baseline", 1, minute, now=start, monotonic=0)
            field.finish(db, pair, "baseline", 1, minute, result, same_proxy=True, now=start + 1, monotonic=1)


def test_empty_release_is_pending_and_agrees_with_public_criteria(tmp_path, capsys):
    assert field.cli(["--db", str(tmp_path / "field.sqlite"), "readiness"]) == 0
    result = json.loads(capsys.readouterr().out)
    gates = json.loads(
        (Path(__file__).resolve().parents[1] / "docs/RELEASE-GATES.json").read_text(encoding="utf-8")
    )
    assert result["build"] == gates["version"] == __version__
    assert result["thresholds"] == gates["field_thresholds"]
    assert result["default_ranking_policy"] == gates["default_ranking_policy"] == "v1"
    assert result["status"] == "needs_evidence"
    assert not result["stable_eligible"] and not result["automatic_promotion"]
    assert "physical_device_with_known_versions" in result["missing"]
    assert "case:public-install" in result["missing"]
    assert field.cli(["--db", str(tmp_path / "field.sqlite"), "readiness", "--build", "private-url"]) == 1
    assert "private-url" not in capsys.readouterr().out


def test_separate_networks_and_non_overlapping_windows_do_not_pool(db):
    wifi = context(db)
    trials(db, wifi, 9)
    trials(db, context(db, network="n02", profile="mobile"), 9, profile="mobile")
    # None of these observations cover all three primary windows in the same pair.
    for minute in field.REQUIRED_WINDOWS:
        trials(db, wifi, 9, windows=(minute,))
    result = field_readiness.readiness(db)
    assert result["largest_matching_network_count"] == 0
    assert len(result["evaluation_strata"]) == 2
    for group in result["evaluation_strata"]:
        assert group["additional_pairs_needed"] == 9
        assert group["paired_top1_all_required"] == {"resolved_pairs": 9, "independent_days": 3}
        assert "more_complete_pairs" in group["missing"]
        if group["network"] == "n01":
            assert "30m:observed_top3_below_target" in group["missing"]
            assert group["windows"][30]["candidate"][3]["unresolved"] == 18
        else:
            assert "30m:top1_non_regression_unconfirmed" in group["missing"]
    assert "proxy.example" not in json.dumps(result)
    assert "wifi" not in json.dumps(result)


def test_pilot_or_other_build_cannot_be_evaluation_evidence(db):
    trials(db, context(db, cohort="pilot"), 1)
    trials(db, context(db, environment="emulator"), 1)
    trials(db, context(db, telegram="unknown"), 1)
    trials(db, context(db, build=BASELINE), 1)
    trials(db, context(db), 1, candidate=BASELINE)
    trials(db, context(db), 1, ranking_policy="v2-experimental")
    trials(db, context(db), 1, baseline=__version__)
    result = field_readiness.readiness(db)
    assert result["evaluation_strata"] == []
    assert result["pilot_complete_pairs"] == 1
    assert sum(result["excluded_pairs"].values()) == 6
    assert result["largest_matching_network_count"] == 0
    assert result["status"] == "needs_evidence"


def test_no_combining_different_comparators(db):
    trials(db, context(db), 18)
    trials(db, context(db, network="n02", profile="mobile"), 18, baseline="4.0.0-rc.3", profile="mobile")
    result = field_readiness.readiness(db)
    assert result["largest_matching_network_count"] == 1
    assert "independent_evaluation_on_two_networks_same_mode_and_baseline" in result["missing"]


@pytest.mark.parametrize("alias,profile", [("n02", "wifi"), ("n01", "mobile")])
def test_alias_or_profile_reuse_does_not_inflate_network_count(db, alias, profile):
    trials(db, context(db), 18)
    trials(db, context(db, network=alias, profile=profile), 18, profile=profile)
    result = field_readiness.readiness(db)
    assert result["largest_matching_network_count"] == 1
    assert "independent_evaluation_on_two_networks_same_mode_and_baseline" in result["missing"]
    assert all(value not in json.dumps(result) for value in (profile, field.digest(profile)))


def test_skipped_case_does_not_hide_unresolved_failure(db, tmp_path):
    first, other = context(db), context(db, device="d02")
    evidence = tmp_path / "observation"
    evidence.write_text("test")
    field.record_case(db, first, "media-logout", "fail", evidence)
    field.record_case(db, first, "media-logout", "skipped", evidence)
    field.record_case(db, other, "media-logout", "pass", evidence)
    result = field_readiness.readiness(db)
    assert result["cases"]["media-logout"] == "fail"
    assert "case:media-logout" in result["missing"]
    field.record_case(db, first, "media-logout", "pass", evidence)
    assert "case:media-logout" not in field_readiness.readiness(db)["missing"]


def test_days_and_success_targets_checked_independently(db):
    key = context(db)
    trials(db, key, 18, result="failed")
    item = field_readiness.readiness(db)["evaluation_strata"][0]
    assert item["additional_pairs_needed"] == item["additional_days_needed"] == 0
    assert "0m:observed_top1_below_target" in item["missing"]
    assert "5m:observed_top3_below_target" in item["missing"]
    assert item["windows"][30]["candidate"][10]["success_bounds"] == [0.0, 0.0]
    assert item["windows"][30]["candidate_top10_slots"] == {"failed": 18}


@pytest.mark.parametrize("broken", ["started=0", "elapsed=31", "elapsed=NULL", "outcome='invalid'"])
def test_inconsistent_success_does_not_qualify(db, broken):
    trials(db, context(db), 1)
    db.execute(f"UPDATE attempts SET {broken} WHERE minutes=5")
    with pytest.raises(ValueError, match="Inconsistent observation"):
        field_readiness.readiness(db)


def test_corrupt_device_context_does_not_qualify(db):
    context(db, environment="host")
    db.execute("UPDATE contexts SET metadata=replace(metadata,'host','physical')")
    with pytest.raises(ValueError, match="Changed field context"):
        field_readiness.readiness(db)


def test_novice_requires_unique_alias_and_artifact_with_no_private_data(db, tmp_path):
    item = tmp_path / "private-file"
    key = context(db)
    item.write_text("")
    with pytest.raises(ValueError, match="empty"):
        field.record_novice(db, key, "u01", "pass", item)
    item.write_text("private content")
    with pytest.raises(ValueError, match="alias"):
        field.record_novice(db, key, "personal", "pass", item)
    field.record_novice(db, key, "u01", "fail", item)
    with pytest.raises(ValueError, match="already recorded"):
        field.record_novice(db, key, "u02", "pass", item)
    item.write_text("private update")
    with pytest.raises(ValueError, match="already recorded"):
        field.record_novice(db, context(db, network="n02"), "u01", "pass", item)
    field.record_case(db, key, "novice-first-connection", "pass", item)
    field.record_novice(db, context(db, environment="host"), "u02", "pass", item)
    report = field_readiness.readiness(db)
    assert report["novices"] == {"observed": 1, "pass": 0, "fail": 1}
    assert "review_failed_first_connections" in report["missing"]
    assert "ten_distinct_novice_trials" in report["missing"]
    assert all(x not in json.dumps(report) for x in ("u01", "private-file", "private content"))


def test_complete_synthetic_evidence_still_requires_review(db, tmp_path):
    key = context(db)
    artifact = tmp_path / "local.txt"
    trials(db, context(db, cohort="pilot"), 1)
    trials(db, key, 18)
    trials(db, context(db, network="n02", profile="mobile"), 18, profile="mobile")
    for name in field.CASES:
        artifact.write_text(name)
        field.record_case(db, key, name, "pass", artifact)
    for n in range(10):
        artifact.write_text(f"sample {n}")
        field.record_novice(db, key, f"u{n:02}", "pass", artifact)
    result = field_readiness.readiness(db)
    assert result["status"] == "independent_review_required" and result["missing"] == []
    assert not result["stable_eligible"] and not result["automatic_promotion"]
    item = result["evaluation_strata"][0]
    assert item["windows"][5]["paired_top1"]["day_cluster_bootstrap_95_pp"] == [0, 0]
    assert set(item["windows"]) == {0, 5, 30}
    other = context(db, device="d02")
    field.record_case(db, other, "media-logout", "fail", artifact)
    assert "case:media-logout" in field_readiness.readiness(db)["missing"]


@pytest.mark.parametrize(
    "answer, expected",
    [
        ("۱", "fresh-message"),
        ("٢", "failed"),
        ("3", "network-outage"),
        ("۴", "unconfirmed"),
        ("0", "cancelled"),
        (KeyboardInterrupt(), "cancelled"),
        (EOFError(), "cancelled"),
    ],
)
def test_guide_records_only_explicit_confirmation(db, monkeypatch, capsys, answer, expected):
    pair = add_pair(db, context(db), now=time.time())
    replies = iter(["private string", answer])

    def read():
        choice = next(replies)
        if isinstance(choice, BaseException):
            raise choice
        return choice

    monkeypatch.setattr("builtins.input", read)
    result = field_guide.guide(db, pair, "candidate", 1, 0)
    assert result["outcome"] == expected
    assert "private string" not in capsys.readouterr().err
    with pytest.raises(ValueError, match="already has"):
        field_guide.guide(db, pair, "baseline", 1, 0)


def test_guide_wait_and_optional_window_do_not_replace_required_rounds(db, monkeypatch):
    pair = add_pair(db, context(db))

    class Clock:
        now = NOW

        def time(self):
            return self.now

        def monotonic(self):
            return self.now - NOW

        def sleep(self, duration):
            self.now += duration

    clock = Clock()
    monkeypatch.setattr(field, "time", clock)
    monkeypatch.setattr(field_guide, "time", clock)

    def late():
        clock.sleep(31)
        return "1"

    monkeypatch.setattr("builtins.input", late)
    with pytest.raises(ValueError, match="window"):
        field_guide.guide(db, pair, "candidate", 1, 120)
    result = field_guide.guide(db, pair, "candidate", 1, 120, wait=True)
    assert result["outcome"] == "late-message"
    assert clock.monotonic() == 7200 + 31
    stats = field.report(db)["strata"][0]
    assert stats["paired_top1_all_required"]["resolved_pairs"] == 0
    assert stats["windows"][120]["paired_top1"]["resolved_pairs"] == 1
    with pytest.raises(ValueError, match="window"):
        field_guide.guide(db, pair, "candidate", 1, 30)
