"""End-to-end regressions for the phone and Windows flows, with local probes."""

import os
import subprocess
from types import SimpleNamespace

import pytest

import main
from dashboard import data, server
from scan import mode_folder, network_folder, run_scan, select_candidates
from tests.test_staged import candidates, config, install_probes, passing_sample
from utils import quick_choice as choice
from utils.models import FailureReason, TestSample
from utils.recheck_state import NAME
from utils.updater import UpdateError


@pytest.fixture
def saved(tmp_path, monkeypatch):
    cfg = config()
    cfg._user_data_dir = tmp_path / "personal"
    cfg.output.folder = str(tmp_path / "output")
    cfg.scan.network = "wifi"
    cfg.scan.source_health_enabled = False
    cfg.scan.finalists = 3
    cfg._favourite_proxies = candidates(3)
    install_probes(monkeypatch)
    run_scan(cfg, "mtproto")
    return cfg


def test_failed_recheck_removes_actions_until_new_scan(saved, monkeypatch, capsys):
    folder = mode_folder(saved, "mtproto")
    before = (folder / "snapshot.json").read_bytes()
    assert len(main._media_candidates(saved, "mtproto")) == 3

    async def timeout(*args, **kwargs):
        return TestSample(False, failure_reason=FailureReason.TCP_TIMEOUT)

    install_probes(monkeypatch, strict=timeout)
    assert choice.quick_choice(saved)["status"] == "recheck_failed"
    assert (folder / "snapshot.json").read_bytes() == before
    persisted = (folder / NAME).read_text()
    assert "proxy0.example" not in persisted and "a" * 32 not in persisted
    rows = data.snapshot(network_folder(saved))["rows"]
    assert len(rows) == 3
    assert all(r["last_recheck_failed"] and not r["tg_link"] and not r["web_link"] for r in rows)
    capsys.readouterr()
    main.cmd_top(saved, 10)
    printed = capsys.readouterr().out
    assert "Omitting failed rechecks" in printed and "tg://" not in printed
    assert not main._media_candidates(saved, "mtproto")
    install_probes(monkeypatch)
    run_scan(saved, "mtproto")
    assert all(r["tg_link"] for r in data.snapshot(network_folder(saved))["rows"])
    assert len(main._media_candidates(saved, "mtproto")) == 3


@pytest.mark.parametrize(
    ("reason", "expected", "hint"),
    [
        ("budget", "budget", "time limit"),
        ("data_budget", "data_budget", "data limit"),
        ("user", "user", "stopped"),
        ("other", "incomplete", "incomplete"),
    ],
)
def test_incomplete_recheck_neither_offers_links_nor_records_failure(
    saved, monkeypatch, capsys, reason, expected, hint
):
    folder = mode_folder(saved, "mtproto")
    before = (folder / "snapshot.json").read_bytes()
    summary = dict(run_id="partial", interrupted=True, provisional=True, stop_reason=reason)
    monkeypatch.setattr(choice, "run_scan", lambda *a, **kw: SimpleNamespace(summary=summary, eligible=[]))
    for action in (choice.compare_choices, choice.quick_choice):
        capsys.readouterr()
        result = choice.live_choice(action(saved))
        assert result["status"] == "recheck_incomplete"
        assert result["stop_reason"] == expected
        assert result["run_id"] == "partial" and not result["choices"]
        assert choice.print_choice(result, open_first=True) is False
        text = capsys.readouterr().out
        assert hint in text and "tg://" not in text and "did not qualify" not in text
    assert (folder / "snapshot.json").read_bytes() == before
    assert not (folder / NAME).exists()


def test_slower_recheck_warns_without_renewing_saved_proof(saved, monkeypatch, capsys):
    before = data.snapshot(network_folder(saved))["rows"]

    async def slower(proxy, **kwargs):
        return passing_sample(kwargs["dc_id"], kwargs["ping_count"], 420)

    install_probes(monkeypatch, strict=slower)
    result = choice.quick_choice(saved)
    assert result["choices"] and all(r["recheck_high_latency"] for r in result["choices"])
    after = data.snapshot(network_folder(saved))["rows"]
    for original, row in zip(before, after, strict=True):
        assert row["recheck_high_latency"] and row["recheck_p95_ms"] == 420
        assert row["score"] == original["score"]
        assert row["evidence_expires_at"] == original["evidence_expires_at"]
    monkeypatch.setattr(server, "open_dashboard", lambda link: False)
    choice.print_choice(result, open_first=True)
    printed = capsys.readouterr().out
    assert "Slower than last check" in printed and "https://t.me/proxy?" in printed
    # Another slow measurement is not a new deterioration.
    repeated = choice.quick_choice(saved)
    assert repeated["choices"] and all(not row["recheck_high_latency"] for row in repeated["choices"])
    assert all(not row["recheck_high_latency"] for row in data.snapshot(network_folder(saved))["rows"])


def test_cancelled_recheck_cannot_veto_saved_recommendations(saved, monkeypatch):
    def interrupted(*args, **kwargs):
        return SimpleNamespace(eligible=[], summary={"run_id": "stopped", "interrupted": True})

    monkeypatch.setattr(choice, "run_scan", interrupted)
    assert not choice.quick_choice(saved)["choices"]
    assert not (mode_folder(saved, "mtproto") / NAME).exists()
    assert all(r["tg_link"] for r in data.snapshot(network_folder(saved))["rows"])


@pytest.mark.parametrize("timeout", [True, False])
def test_android_opener_fails_quietly_without_handler(monkeypatch, timeout, caplog):
    def opener(args, **kw):
        assert kw["timeout"] == 6 and kw["stderr"] == subprocess.DEVNULL
        if timeout:
            raise subprocess.TimeoutExpired(args, 6)
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(server.shutil, "which", lambda name: "/bin/termux-open-url")
    monkeypatch.setattr(server.subprocess, "run", opener)
    assert not server.open_dashboard("tg://proxy?secret=privatevalue")
    assert "privatevalue" not in caplog.text


def test_compact_home_and_bounds(monkeypatch, capsys):
    cfg = config()
    cfg.scan.time_budget_seconds = 30
    cfg.scan.data_budget_bytes = 2 * 1048576
    monkeypatch.setattr(main.shutil, "get_terminal_size", lambda **kw: os.terminal_size((32, 16)))
    main.print_banner()
    main._show_home(cfg)
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) <= 15 and max(map(len, lines)) <= 32
    assert "1) MTProto" in " ".join(lines) and "30s / 2 MiB" in " ".join(lines)
    monkeypatch.setattr(main, "cmd_best10", lambda c, mode, limit: (c.scan, mode, limit))
    scan, mode, limit = main._quick_scan(cfg)
    assert (scan.time_budget_seconds, scan.data_budget_bytes) == (30, 2 * 1048576)
    assert mode == "mtproto" and limit == 30
    cfg.scan.time_budget_seconds = cfg.scan.data_budget_bytes = None
    scan, *_ = main._quick_scan(cfg)
    assert (scan.time_budget_seconds, scan.data_budget_bytes) == (120, 8 * 1048576)
    assert cfg.scan.time_budget_seconds is None and cfg.scan.data_budget_bytes is None


def test_telegram_only_menu_does_not_offer_http(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda prompt: "3")
    with pytest.raises(ValueError):
        main._menu_mode(telegram_only=True)
    assert "HTTP" not in capsys.readouterr().out
    assert main._menu_mode() == "web"


def test_sampling_rotates_publishers_then_feeds():
    proxies = candidates(6)
    sources = ["a", "a", "b", "b", "c", "c"]
    for proxy, source in zip(proxies, sources, strict=True):
        proxy.source_memberships = [source]
    reports = [
        {"source_id": key, "publisher_id": publisher}
        for key, publisher in [("a", "one"), ("b", "one"), ("c", "two")]
    ]
    ordered = select_candidates(proxies + [proxies[0]], None, reports=reports)
    assert ordered == [proxies[i] for i in [0, 4, 2, 5, 1, 3]]
    assert select_candidates(proxies, 3, reports=reports) == ordered[:3]


def test_interrupted_windows_update_does_not_start_mixed_code(tmp_path, monkeypatch):
    pending = tmp_path / ".revmamad/updates/windows-pending.json"
    pending.parent.mkdir(parents=True)
    pending.write_text("{}")
    monkeypatch.setattr(main, "PROJECT_ROOT", tmp_path)
    with pytest.raises(UpdateError, match="update --rollback"):
        main._activate_managed_runtime([])


@pytest.mark.parametrize("during", ["headers", "body"])
def test_tab_cancellation_ends_only_the_cancelled_response(during):
    def disconnected(*args):
        raise ConnectionAbortedError

    handler = SimpleNamespace(
        end_headers=disconnected if during == "headers" else lambda: None,
        wfile=SimpleNamespace(write=disconnected),
        close_connection=False,
    )
    server.Handler._write_content(handler, b"{}")
    assert handler.close_connection


def test_option_latest_reads_only_the_requested_saved_mode(monkeypatch):
    commands = iter(["l", "4", "6"])
    calls = []
    monkeypatch.setattr("builtins.input", lambda prompt: next(commands))
    monkeypatch.setattr(main, "cmd_top", lambda cfg, count, mode: calls.append((count, mode)))
    main.interactive_menu(config())
    assert calls == [(10, "webproxy")]


def test_upgrade_only_replaces_the_unmodified_alpha_remote_catalog():
    from copy import deepcopy

    from utils.settings import refresh_alpha_catalog

    cfg = config()
    original = deepcopy(cfg)
    outbound = next(s for s in cfg.sources if s.name.startswith("Naeamwen/"))
    outbound.name = "tgproxypink/telegram-proxy-list/mtproto.txt"
    outbound.url = "https://raw.githubusercontent.com/tgproxypink/telegram-proxy-list/main/mtproto.txt"
    for index, src in enumerate(cfg.web_sources[-4:]):
        proto = ("http", "https", "socks4", "socks5")[index]
        src.name = f"Moleway/Free-Proxy-List/{proto} (webfeed-{index + 12})"
        src.url = f"https://raw.githubusercontent.com/Moleway/Free-Proxy-List/main/{proto}.txt"
    cfg.web_sources[11:11] = cfg.web_sources[-4:]
    del cfg.web_sources[-4:]
    custom = deepcopy(cfg)
    custom.sources[0].enabled = False
    custom.web_sources[0].name = "Personal"
    untouched = deepcopy(custom)
    refresh_alpha_catalog(custom)
    assert custom.sources == untouched.sources and custom.web_sources == untouched.web_sources
    refresh_alpha_catalog(cfg)
    assert cfg.sources == original.sources and cfg.web_sources == original.web_sources
