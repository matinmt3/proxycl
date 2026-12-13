"""Regression cases for reading saved protocol and optional-media observations."""

import json
import time

import pytest

from dashboard import data
from media_test.report import read_report
from tests.test_dashboard_strict import save, strict_row
from utils.evidence import saved_evidence_status
from utils.recheck_state import record_rechecks


def test_all_rejections_are_a_valid_completion_without_recommendations(tmp_path):
    save(tmp_path, [])
    path = tmp_path / "mtproto/snapshot.json"
    document = json.loads(path.read_text())
    summary = document["summary"]
    summary.update(
        selected=2,
        collected=2,
        skipped=2,
        strategy="staged",
        stage="complete",
        provisional=False,
        interrupted=False,
        prefilter_tested=2,
        prefilter_passed=0,
        baseline_tested=0,
        finalist_selected=0,
        finalist_completed=0,
        prefilter_failure_counts={"tls_error": 1, "tcp_timeout": 1},
        unexamined_candidates=0,
    )
    path.write_text(json.dumps(document))
    assert data.snapshot(tmp_path)["state"] == "ready"
    assert data.stats(tmp_path)["best_proxy"] is None
    for changes in (
        {"strategy": "single"},
        {"prefilter_tested": 1},
        {"prefilter_passed": 1},
        {"baseline_tested": 1},
        {"unexamined_candidates": 1},
        {"finalist_selected": 1},
        {"prefilter_failure_counts": {"tls_error": 1}},
        {"prefilter_failure_counts": {}},
        {"prefilter_failure_counts": {"tcp_timeout": True, "tls_error": 1}},
    ):
        path.write_text(json.dumps({**document, "summary": {**summary, **changes}}))
        assert data.snapshot(tmp_path)["state"] == "corrupt", changes


@pytest.mark.parametrize("status", ["budget_partial", "budget_skipped", "unknown"])
def test_complete_collection_cannot_hide_missing_sources(tmp_path, status):
    save(tmp_path, [])
    path = tmp_path / "mtproto/snapshot.json"
    doc = json.loads(path.read_text())
    doc["summary"].update(interrupted=False, collection_complete=True)
    doc["source_reports"].append({"name": "example", "status": status, "count": 0})
    path.write_text(json.dumps(doc))
    assert data.snapshot(tmp_path)["state"] == "corrupt"


def test_current_age_cap_expires_links_without_rewriting_snapshot(tmp_path, monkeypatch):
    row = strict_row()
    save(tmp_path, [row])
    path = tmp_path / "mtproto/snapshot.json"
    original = path.read_bytes()
    item = data.api_response("/api/snapshot", tmp_path, {}, max_age_seconds=60)["rows"][0]
    assert item["tg_link"] and saved_evidence_status(item) == "fresh"
    assert item["evidence_expires_at"] == row["oldest_observed_at"] + 60
    assert (
        data.proxies(tmp_path, max_age_seconds=86400)[0]["evidence_expires_at"] == row["evidence_expires_at"]
    )
    monkeypatch.setattr(time, "time", lambda: row["oldest_observed_at"] + 60)
    expired = data.api_response("/api/proxies", tmp_path, {}, max_age_seconds=60)[0]
    assert expired["evidence_status"] == "expired"
    assert expired["tg_link"] is expired["web_link"] is None
    assert data.api_response("/api/stats", tmp_path, {}, max_age_seconds=60)["healthy_proxies"] == 0
    assert data.stats(tmp_path, max_age_seconds=60)["best_proxy"] is None
    assert path.read_bytes() == original


def test_shorter_ttl_cannot_repair_forged_expiry(tmp_path):
    row = strict_row()
    row["evidence_expires_at"] += 1
    save(tmp_path, [row])
    assert data.snapshot(tmp_path, max_age_seconds=60)["rows"][0]["evidence_status"] == "invalid"
    assert data.stats(tmp_path, max_age_seconds=60)["best_proxy"] is None


def test_failed_recheck_revokes_actions_and_stats_until_new_observation(tmp_path):
    row = strict_row()
    save(tmp_path, [row])
    initial = data.snapshot(tmp_path)["rows"][0]
    assert initial["tg_link"] and data.stats(tmp_path)["healthy_proxies"] == 1
    record_rechecks(tmp_path / "mtproto", {initial["candidate_id"]: initial}, [])
    blocked = data.snapshot(tmp_path)["rows"][0]
    assert blocked["last_recheck_failed"] is True
    assert blocked["tg_link"] is blocked["web_link"] is None
    stats = data.stats(tmp_path)
    assert stats["healthy_proxies"] == 0
    assert stats["best_proxy"] is stats["worst_proxy"] is stats["average_latency_ms"] is None
    save(tmp_path, [{**row, "latest_observed_at": row["latest_observed_at"] + 1}])
    assert data.snapshot(tmp_path)["rows"][0]["tg_link"]
    assert data.stats(tmp_path)["healthy_proxies"] == 1


@pytest.fixture
def download():
    stamp = time.time()
    sample = dict(status="complete", bytes=512, mbps=2, ttfb_ms=10, stalls=1, sha256="d" * 64)
    row = dict(
        candidate_id="a" * 64,
        network_profile="wifi",
        proof_expires_at=stamp + 300,
        status="complete",
        completed_rounds=2,
        rounds=[sample, dict(sample)],
    )
    return dict(
        schema_version=1,
        status="complete",
        network_profile="wifi",
        created_at=stamp,
        ranked_candidate_ids=[row["candidate_id"]],
        results=[row],
    )


@pytest.mark.parametrize(
    "change",
    [
        {"sha256": "b" * 64},
        {"sha256": ""},
        {"bytes": 1024},
        {"bytes": 0},
        {"bytes": True},
        {"status": "cancelled"},
        {"stalls": -1},
        {"mbps": 0},
        {"ttfb_ms": None},
    ],
)
def test_bad_second_round_cannot_retain_rank(tmp_path, download, change):
    download["results"][0]["rounds"][1].update(change)
    path = tmp_path / "report.json"
    path.write_text(json.dumps(download))
    report = read_report(path)
    assert report["status"] != "complete"
    assert report["results"][0]["status"] != "complete"
    assert report["ranked_candidate_ids"] == []


@pytest.mark.parametrize("n", [0, 1, 3])
def test_claimed_two_rounds_requires_two_observations(tmp_path, download, n):
    row = download["results"][0]
    row["rounds"] = row["rounds"][:1] * n
    path = tmp_path / "report.json"
    path.write_text(json.dumps(download))
    report = read_report(path)
    assert report is None or not report["ranked_candidate_ids"]


def test_media_order_and_totals_recomputed_from_measured_rounds(tmp_path, download):
    row = download["results"][0]
    row.update(median_mbps=1e6, stalls=0)
    faster = dict(row, candidate_id="b" * 64, rounds=[dict(r, mbps=4) for r in row["rounds"]])
    download["results"].append(faster)
    download["ranked_candidate_ids"].append(faster["candidate_id"])
    path = tmp_path / "report.json"
    path.write_text(json.dumps(download))
    result = read_report(path)
    assert result["ranked_candidate_ids"] == ["b" * 64, "a" * 64]
    assert result["results"][0]["median_mbps"] == 2 and result["results"][0]["stalls"] == 2
    for part in faster["rounds"]:
        part["sha256"] = "e" * 64
    path.write_text(json.dumps(download))
    assert read_report(path)["ranked_candidate_ids"] == []


def test_live_media_rank_respects_tighter_profile_and_recheck_veto(tmp_path, download):
    from dashboard.control import ScanController
    from scan import mode_folder
    from tests.test_staged import config
    from utils.quick_choice import _media_rows

    cfg = config()
    cfg._user_data_dir = tmp_path / "personal"
    cfg.output.folder = str(tmp_path / "output")
    cfg.scan.network = "wifi"
    folder = mode_folder(cfg, "mtproto")
    folder.mkdir(parents=True)
    path = folder / "media-report.json"
    download["created_at"] -= 121
    path.write_text(json.dumps(download))
    original = path.read_bytes()
    key = download["ranked_candidate_ids"][0]

    def dashboard_ranks():
        controller = ScanController(cfg, lambda *args: None)
        response = controller.library(dict(action="media_report", mode="mtproto", network="wifi"))
        return response["report"]["ranked_candidate_ids"]

    assert dashboard_ranks() == [key] and key in _media_rows(cfg, "mtproto", time.time())
    cfg.output.proof_max_age_minutes = 1
    assert not dashboard_ranks() and not _media_rows(cfg, "mtproto", time.time())
    cfg.output.proof_max_age_minutes = 30
    record_rechecks(folder, {key: {"latest_observed_at": time.time() - 150}}, [])
    assert not dashboard_ranks() and not _media_rows(cfg, "mtproto", time.time())
    assert path.read_bytes() == original
