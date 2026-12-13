"""Run from the root of a clean REVMAMAD v5 checkout with its test packages.

python -m pytest -q path/to/test_revmamad_audit.py
All endpoints are controlled locally. No account or public proxy is required.
Failures describe user-visible acceptance conditions for a future fix.
"""

import json
import time

import pytest

import main
from config.loader import SourceConfig, WebSourceConfig
from dashboard.data import api_response, snapshot
from scan import network_folder, run_scan
from telegram_webproxy.models import TelegramWebProxy
from tests.test_data_budget import feed_server  # noqa: F401
from tests.test_staged import candidates, config, install_probes, passing_sample
from utils import user_sources
from utils.models import FailureReason
from utils.models import TestSample as Sample
from utils.quick_choice import compare_choices, quick_choice
from utils.scan_control import ScanController
from utils.user_sources import SourceStore


@pytest.fixture
def local(tmp_path, monkeypatch):
    cfg = config()
    cfg.output.folder = str(tmp_path / "output")
    cfg.sources = cfg.web_sources = cfg.webproxy_sources = []
    cfg.scan.network = "wifi"
    cfg.scan.prefilter = True
    cfg.scan.source_health_enabled = False
    cfg.scan.finalists = 3
    cfg._favourite_proxies = candidates(3)
    # Isolate both explicit and default user data directories.
    monkeypatch.setattr(user_sources, "__file__", str(tmp_path / "utils/user_sources.py"))
    install_probes(monkeypatch)
    return cfg


@pytest.mark.parametrize("mode", ["mtproto", "telegram", "webproxy"])
@pytest.mark.parametrize("reject_one", [False, True])
def test_completed_scan_is_readable(local, monkeypatch, mode, reject_one):
    async def screen(proxy, **kwargs):
        if reject_one and proxy.server == "proxy1.example":
            return Sample(False, failure_reason=FailureReason.TCP_TIMEOUT)
        return Sample(True, total_latency_ms=1)

    if mode == "webproxy":
        local._favourite_proxies = [TelegramWebProxy(p.server, p.secret) for p in candidates(3)]
    install_probes(monkeypatch, prefilter=screen)
    run = run_scan(local, mode)
    assert not run.summary["interrupted"]
    assert run.summary["strict_verified"] == 3 - int(reject_one)
    view = snapshot(network_folder(local), mode)
    assert view["state"] == "ready", view["message"]
    assert len(view["rows"]) == run.summary["strict_verified"]
    assert quick_choice(local, mode=mode)["status"] == "ready"
    assert compare_choices(local, mode=mode)["status"] == "ready"


@pytest.mark.parametrize("mode", ["mtproto", "telegram", "webproxy", "web"])
def test_feed_cap_is_not_corruption(local, feed_server, mode):  # noqa: F811
    url, _ = feed_server
    del local._favourite_proxies
    local.scan.data_budget_bytes = 4096
    cls = WebSourceConfig if mode == "web" else SourceConfig
    field = {"web": "web_sources", "webproxy": "webproxy_sources"}.get(mode, "sources")
    setattr(local, field, [cls(p, "http_txt", url + p) for p in ("/redirect", "/big", "/never")])
    run = run_scan(local, mode)
    assert run.summary["stop_reason"] == "feed_data_budget"
    assert run.summary["data_budget"]["feed_bytes"] <= 2048
    view = snapshot(network_folder(local), mode)
    assert view["state"] == "ready"
    assert view["summary"]["stop_reason"] == "feed_data_budget"


@pytest.mark.parametrize("separate", [False, True])
def test_recheck_only_touches_saved_candidates(local, tmp_path, monkeypatch, separate):
    local._favourite_proxies = candidates(1)
    original = run_scan(local, "mtproto")
    del local._favourite_proxies
    SourceStore(local).import_manual("mtproto", candidates(3)[2].tg_link(), "default-only")
    if separate:
        local._user_data_dir = tmp_path / "empty-profile"
    seen = set()

    async def watch(proxy, **kw):
        seen.add(proxy.server)
        return passing_sample(kw["dc_id"], kw["ping_count"])

    install_probes(monkeypatch, strict=watch)
    main.cmd_recheck(local)
    assert seen == {row.proxy.server for row in original.top}


def test_stats_do_not_claim_expired_connections_are_healthy(local, monkeypatch):
    run_scan(local, "mtproto")
    after = time.time() + 1801
    monkeypatch.setattr(time, "time", lambda: after)
    stats = api_response("/api/stats", network_folder(local), {})
    assert quick_choice(local)["status"] == "no_fresh_proof"
    assert stats["healthy_proxies"] == 0
    assert stats["best_proxy"] is None


def test_partial_results_remain_distinguishable_in_top(local, monkeypatch, capsys):
    local._favourite_proxies = candidates(1)
    local._scan_controller = ctl = ScanController()
    probes = []

    async def stop_after_four(proxy, **kw):
        probes.append(proxy.server)
        if len(probes) == 4:
            ctl.request_stop()
        return passing_sample(kw["dc_id"], kw["ping_count"])

    install_probes(monkeypatch, strict=stop_after_four)
    run = run_scan(local, "mtproto")
    rows = json.loads((run.folder / "proxy.json").read_text())
    assert rows[0]["provisional"] is True
    capsys.readouterr()
    main.cmd_top(local, 10)
    printed = capsys.readouterr().out.lower()
    assert "proxy0.example" not in printed or "provisional" in printed or "موقت" in printed


def test_malformed_snapshot_still_rejected(local):
    run = run_scan(local, "mtproto")
    path = run.folder / "snapshot.json"
    raw = json.loads(path.read_text())
    raw["summary"]["tested"] = raw["summary"]["selected"] + 1
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert snapshot(network_folder(local))["state"] == "corrupt"
    assert not quick_choice(local)["choices"]
