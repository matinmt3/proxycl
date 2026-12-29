"""Network-local decisions, bounded fallback, and redacted feedback on synthetic sessions."""

import json
import time

import pytest

from dashboard import data
from dashboard.control import ControlError, ScanController
from scan import mode_folder, network_folder, run_scan
from tests.test_staged import candidates, config, install_probes
from utils import connect, experience, quick_choice
from utils.doctor import advice


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    cfg = config()
    cfg._user_data_dir = tmp_path / "personal"
    cfg.output.folder = str(tmp_path / "output")
    cfg.scan.network = "wifi"
    cfg.scan.source_health_enabled = cfg.scan.prefilter = False
    cfg.scan.finalists = 3
    cfg._favourite_proxies = candidates(3)
    install_probes(monkeypatch)
    run_scan(cfg, "mtproto")
    return cfg


def test_feedback_auth_context_without_links(prepared):
    ctl = ScanController(prepared, lambda *args: None)
    root = network_folder(prepared)
    row = data.snapshot(root)["rows"][0]
    event = dict(
        action="feedback",
        rank=1,
        mode="mtproto",
        network="wifi",
        candidate_id=row["candidate_id"],
        outcome="drops",
    )
    for patch in (
        {"rank": 2},
        {"network": "default"},
        {"candidate_id": "wrong"},
        {"outcome": "send"},
        {"rank": True},
        {"mode": "web"},
        {"user": "x"},
    ):
        with pytest.raises(ControlError):
            ctl.library({**event, **patch})
    assert ctl.library(event)["saved"]
    assert data.snapshot(root)["experience"]["month"]["drops"] == 1
    assert data.snapshot(root.parent / "other")["experience"]["week"]["reports"] == 0
    body = (root / "mtproto" / experience.NAME).read_text()
    assert row["server"] not in body and row["secret"] not in body and "tg://" not in body
    doc = json.loads((root / "mtproto/snapshot.json").read_text())
    doc["summary"]["provisional"] = True
    (root / "mtproto/snapshot.json").write_text(json.dumps(doc))
    with pytest.raises(ControlError):
        ctl.library(event)


def test_same_network_history_and_expiry(prepared, monkeypatch):
    folder = mode_folder(prepared, "mtproto")
    identity = data.snapshot(network_folder(prepared))["rows"][1]["candidate_id"]
    selected = prepared._favourite_proxies
    now = time.time()
    for seconds in (-31 * 86400, -8 * 86400, -1801, -899, 0):
        monkeypatch.setattr(time, "time", lambda: now + seconds)
        experience.feedback(folder, identity, "ok")
        experience.measured(folder, [identity], {identity})
    info = experience.report(folder)
    assert info["week"]["reports"] == 3 and info["month"]["reports"] == 4
    assert experience.stability(folder)[identity] == {"observations": 3, "span_minutes": 30}
    assert experience.prioritize(selected, prepared, "mtproto", 3)[0] == selected[1]
    experience.measured(folder, [identity], set())
    assert identity not in experience.stability(folder)
    prepared.scan.network = "another"
    assert experience.prioritize(selected, prepared, "mtproto", 3) == selected


def test_monitor_fixed_pool_and_preserved_queue(prepared, monkeypatch):
    folder = mode_folder(prepared, "mtproto")
    before = (folder / "snapshot.json").read_bytes()
    sleeps = []
    monkeypatch.setattr(connect, "time", type("Clock", (), {"sleep": sleeps.append}))
    assert connect.monitor(prepared, interval=5, rounds=2)
    assert sleeps == [300]
    assert experience.report(folder)["week"]["qualified"] == 6
    assert (folder / "snapshot.json").read_bytes() == before
    for interval, rounds in [(1, 1), (60, 0), (60, 26), (30, True)]:
        with pytest.raises(ValueError):
            connect.monitor(prepared, interval=interval, rounds=rounds)


@pytest.mark.parametrize("goal", ["message", "balanced", "stability", "lite"])
def test_recheck_then_new_network_discovery(prepared, goal):
    result = connect.connect(prepared, goal=goal)
    assert len(result["choices"]) == (1 if goal == "lite" else 3)
    assert all(c["link"] and c["protocol_evidence"] for c in result["choices"])
    prepared.scan.network = "new"
    folder = mode_folder(prepared, "mtproto")
    result = connect.connect(prepared, goal=goal)
    assert len(result["choices"]) == (1 if goal == "lite" else 3)
    assert not (folder / "snapshot.json").exists()


@pytest.mark.parametrize("goal", ["video", "download"])
def test_media_never_inferred_from_ping(prepared, monkeypatch, goal):
    monkeypatch.setattr(connect, "_measure", lambda *a: pytest.fail("unnecessary scan"))
    assert connect.connect(prepared, goal=goal)["status"] == "no_fresh_media"


def test_cancel_is_final_and_discovery_honours_remaining_budget(prepared, monkeypatch):
    prior = dict(status="recheck_incomplete", choices=[], used_bytes=300)
    monkeypatch.setattr(connect, "quick_choice", lambda *a, **k: prior)
    prepared.scan.data_budget_bytes = 900
    seen = []

    def discover(cfg, *args):
        seen.append(cfg.scan.data_budget_bytes)
        return {"used_bytes": 40}

    monkeypatch.setattr(connect, "_measure", discover)
    assert connect.connect(prepared) is prior and not seen
    prior["status"] = "recheck_failed"
    assert connect.connect(prepared)["used_bytes"] == 340
    assert seen == [600]
    prior["used_bytes"] = None
    assert connect.connect(prepared) is prior
    assert seen == [600]


def test_monitor_shared_limit(prepared, monkeypatch):
    prepared.scan.data_budget_bytes = 700
    seen = []

    def measure(cfg, *args):
        seen.append(cfg.scan.data_budget_bytes)
        return {"used_bytes": 350, "status": "ready", "choices": []}

    monkeypatch.setattr(connect, "_measure", measure)
    monkeypatch.setattr(connect, "time", type("Clock", (), {"sleep": lambda _: None}))
    assert not connect.monitor(prepared, interval=5, rounds=4)
    assert seen == [700, 350]


def test_bad_local_history_safe_and_diagnostics(prepared):
    folder = mode_folder(prepared, "mtproto")
    (folder / experience.NAME).write_text('{"server":"PRIVATE"}')
    assert experience.report(folder)["week"]["reports"] == 0
    assert quick_choice.quick_choice(prepared)["history_unavailable"] is True
    hints = advice(
        {"failure_counts": {"PRIVATE": 8, "dns_error": 2, "tls_error": 1}, "stop_reason": "budget"}
    )
    assert len(hints) == 3 and "PRIVATE" not in str(hints)
    assert "DNS" in hints[1] and "TLS" in hints[2]


def test_connect_samples_few_sources_and_does_not_demote_good_baselines(prepared, monkeypatch):
    from collector.collector import Collector
    from utils import experience as history

    prepared.scan.network = "fresh"
    del prepared._favourite_proxies
    prepared.scan.finalist_workers = 3
    pool = candidates(7)
    seen = []

    def collect(self):
        seen.append(len(self.config.sources))
        return pool

    monkeypatch.setattr(Collector, "collect", collect)
    original = history.prioritize

    def verify_preferences(items, cfg, mode, limit):
        assert cfg.scan.history_enabled
        seen.append("history")
        return original(items, cfg, mode, limit)

    monkeypatch.setattr(history, "prioritize", verify_preferences)
    result = connect.connect(prepared)
    assert result["status"] == "ready"
    assert seen == [9, "history"]
    assert history.report(mode_folder(prepared, "mtproto"))["week"]["checks"] == 3


def test_monitor_stops_when_new_snapshot_replaces_original(prepared, monkeypatch):
    def rescan(_):
        run_scan(prepared, "mtproto")

    monkeypatch.setattr(connect, "time", type("Clock", (), {"sleep": rescan}))
    assert not connect.monitor(prepared, interval=5, rounds=2)
    assert experience.report(mode_folder(prepared, "mtproto"))["week"]["qualified"] == 3


def test_connect_caps_concurrency_and_exposes_copy_before_handoff(prepared, monkeypatch):
    from utils import quick_choice as qc
    from utils import telegram_share

    seen = []
    real = qc.run_scan

    def watch(config, *args, **kwargs):
        seen.append((config._scan_command, config.testing.mtproto_workers, config.scan.finalist_workers))
        return real(config, *args, **kwargs)

    monkeypatch.setattr(qc, "run_scan", watch)
    prepared.scan.finalist_workers = 4
    monkeypatch.setattr("builtins.input", lambda prompt: "0")
    monkeypatch.setattr(telegram_share, "offer", lambda c: seen.append(len(c._share_pending[-1][0])))
    prepared._share_pending = []
    connect.interact(prepared, open_browser=False)
    assert seen == [("connect-recheck", 2, 2), 3]


def test_media_goal_high_speed_claim_alone_insufficient(prepared):
    from media_test.models import REPORT_SCHEMA
    from tests.test_media_video import sample

    key = data.snapshot(network_folder(prepared))["rows"][0]["candidate_id"]
    row = dict(
        candidate_id=key,
        network_profile="wifi",
        status="complete",
        proof_expires_at=time.time() + 180,
        completed_rounds=2,
        rounds=[sample(), sample()],
    )
    doc = dict(
        schema_version=REPORT_SCHEMA,
        status="complete",
        network_profile="wifi",
        created_at=time.time(),
        ranked_candidate_ids=[key],
        results=[row],
    )
    path = mode_folder(prepared, "mtproto") / "media-report.json"
    path.write_text(json.dumps(doc))
    assert connect.connect(prepared, goal="video")["status"] == "ready"
    row["rounds"][0]["mbps"] = 100000
    path.write_text(json.dumps(doc))
    assert connect.connect(prepared, goal="video")["status"] == "no_fresh_media"
