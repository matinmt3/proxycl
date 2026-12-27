"""Spot checks can restore a protocol route, but cannot repeat a media download."""

import hashlib
import json
import time

from dashboard.control import ScanController
from media_test.models import REPORT_SCHEMA
from media_test.report import write_report
from scan import mode_folder, run_scan
from tests.test_staged import candidates, config, install_probes
from utils import quick_choice as choice
from utils.models import TestSample
from utils.recheck_state import NAME, failures_since, record_rechecks


def test_protocol_recovery_does_not_restore_download_rank(tmp_path, monkeypatch):
    cfg = config()
    cfg._user_data_dir = tmp_path / "personal"
    cfg.output.folder = str(tmp_path / "output")
    cfg.scan.network = "wifi"
    cfg.scan.prefilter = cfg.scan.source_health_enabled = False
    cfg._favourite_proxies = candidates(1)
    install_probes(monkeypatch)
    run_scan(cfg, "mtproto")
    key = hashlib.sha256(cfg._favourite_proxies[0].key().encode()).hexdigest()
    folder = mode_folder(cfg, "mtproto")
    path = folder / "media-report.json"
    transfer = dict(status="complete", bytes=512, mbps=2, ttfb_ms=10, stalls=1, sha256="d" * 64)
    row = dict(
        candidate_id=key,
        network_profile="wifi",
        proof_expires_at=time.time() + 300,
        status="complete",
        completed_rounds=2,
        rounds=[transfer, dict(transfer)],
    )
    report = dict(
        schema_version=REPORT_SCHEMA,
        status="complete",
        network_profile="wifi",
        created_at=time.time() - 1,
        ranked_candidate_ids=[key],
        results=[row],
    )
    write_report(path, report)
    original = path.read_bytes()
    controller = ScanController(cfg, lambda *args: None)

    def ranks():
        response = controller.library(dict(action="media_report", mode="mtproto", network="wifi"))
        return response["report"]["ranked_candidate_ids"]

    assert ranks() == [key]

    async def offline(*args, **kwargs):
        return TestSample(False)

    install_probes(monkeypatch, strict=offline)
    assert choice.quick_choice(cfg)["status"] == "recheck_failed"
    assert ranks() == []
    install_probes(monkeypatch)
    run_scan(cfg, "mtproto")
    assert choice.quick_choice(cfg)["status"] == "ready"
    assert ranks() == []
    assert choice.quick_choice(cfg, goal="download")["status"] == "no_fresh_media"
    assert path.read_bytes() == original

    write_report(path, {**report, "created_at": time.time()})
    assert ranks() == [key]
    assert choice.quick_choice(cfg, goal="download")["status"] == "ready"


def test_repeated_success_keeps_legacy_failure_cutoff_scoped_to_candidate(tmp_path):
    key, other = "a" * 64, "b" * 64
    now = time.time()
    old = {"at": now - 20, "failed": True, "sample": now - 30, "p95": None}
    (tmp_path / NAME).write_text(json.dumps({key: old}))
    saved = {k: {"latest_observed_at": now - 5} for k in (key, other)}
    good = [{"candidate_id": k, "telegram_p95_ms": 100} for k in saved]
    for _ in range(2):
        record_rechecks(tmp_path, saved, good)
        assert failures_since(tmp_path, now - 25) == {key}
        assert failures_since(tmp_path, now - 10) == set()


def test_vetoed_route_leaves_a_slot_for_the_next_saved_candidate(tmp_path, monkeypatch):
    cfg = config()
    cfg._user_data_dir = tmp_path / "personal"
    cfg.output.folder = str(tmp_path / "output")
    cfg.scan.network = "wifi"
    cfg.scan.prefilter = cfg.scan.source_health_enabled = False
    cfg.scan.finalists = 4
    cfg._favourite_proxies = candidates(4)
    install_probes(monkeypatch)
    run_scan(cfg, "mtproto")
    keys = [hashlib.sha256(p.key().encode()).hexdigest() for p in cfg._favourite_proxies]

    async def offline(*args, **kwargs):
        return TestSample(False)

    install_probes(monkeypatch, strict=offline)
    assert choice.compare_choices(cfg, candidate_ids=keys[:1])["status"] == "recheck_failed"
    install_probes(monkeypatch)
    result = choice.quick_choice(cfg)
    assert {row["candidate_id"] for row in result["choices"]} == set(keys[1:])
