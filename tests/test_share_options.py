"""Terminal template, preview, freshness and copy history. No system clipboard or real network."""

import base64
import sys
import time
from contextlib import contextmanager
from datetime import date

import pytest

from scan import mode_folder, run_scan
from telegram_webproxy.models import TelegramWebProxy
from tests.test_staged import candidates, install_probes, passing_sample
from tests.test_telegram_share import rows
from tests.test_v4_cli_integration import isolated
from tests.test_v4_media import qualified
from utils import share_options, telegram_share
from utils.models import TestSample
from utils.share_options import ShareOptions


@pytest.mark.parametrize(
    "params",
    [
        {"limit": True},
        {"limit": 20},
        {"title": "https://example.org"},
        {"title": "abc\x1b]52;xyz"},
        {"title": "a" * 81},
        {"label": "proxy {n} {n}"},
        {"label": "proxy"},
        {"label": "{n}{oops}"},
        {"channel": "@foo"},
        {"channel": "@okname\n@secret"},
        {"channel": "@a" + "b" * 32},
        {"channel": "@1channel"},
        {"show_date": 1},
        {"skip_previous": "yes"},
    ],
)
def test_invalid_or_misleading_settings_rejected(params):
    with pytest.raises(ValueError):
        ShareOptions(**params)


@pytest.mark.parametrize(
    "gregorian,expected",
    [
        ("2024-03-20", "1403/01/01"),
        ("2024-09-21", "1403/06/31"),
        ("2024-09-22", "1403/07/01"),
        ("2025-03-20", "1403/12/30"),
        ("2025-03-21", "1404/01/01"),
        ("2026-03-20", "1404/12/29"),
        ("2026-03-21", "1405/01/01"),
    ],
)
def test_jalali(gregorian, expected):
    assert share_options.jalali(date.fromisoformat(gregorian)) == expected


@pytest.mark.parametrize("limit", [3, 5, 10])
def test_filters_before_count_and_formats_only_selected(tmp_path, limit):
    options = ShareOptions(
        limit=limit, title="آزمایش", label="لینک {n}", channel="", show_latency=True, show_type=True
    )
    sample = rows(11)
    sample[0]["provisional"] = True
    sample[1]["network"] = "mobile"
    text = telegram_share.share_text(sample, "mtproto", "wifi", tmp_path, 1800, options=options)
    assert [line for line in text.splitlines() if line.startswith("https:")] == [
        r["web_link"] for r in sample[2:10][:limit]
    ]
    assert text.startswith("🚀 **آزمایش**")
    assert "1️⃣ لینک ۱ · MTProto · P95 22 ms" in text
    assert "@SymexVPN" not in text and "⚠️" in text


def test_custom_webproxy_post_uses_date_of_actual_test(tmp_path, monkeypatch):
    # Test just after midnight. Day must reflect the most recent included observation.
    now = time.mktime((2025, 3, 21, 0, 0, 30, 0, 0, -1))
    monkeypatch.setattr(time, "time", lambda: now)
    result = qualified(age=90)
    result.proxy = TelegramWebProxy("relay.example/one", "ac" * 16)
    text = telegram_share.share_text(
        [result.to_dict()],
        "webproxy",
        "wifi",
        tmp_path,
        1800,
        options=ShareOptions(channel="@my_Test9", show_date=True, show_type=True),
    )
    assert "۲۳:۵۹ · ۱۴۰۳/۱۲/۳۰" in text and "Telegram WEB" in text
    assert text.endswith("@my_Test9")


def prompt(monkeypatch, cfg, keys, sample, *, mode="mtproto", success=True, before=None):
    keys = iter(keys)
    copied = []
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(telegram_share, "copy_text", lambda text: copied.append(text) or success)

    @contextmanager
    def reader():
        def step():
            key = next(keys)
            if before:
                before(key)
            return key

        yield step

    monkeypatch.setattr(telegram_share, "_key_reader", reader)
    telegram_share.begin(cfg)
    telegram_share.remember(cfg, mode, mode_folder(cfg, mode), sample)
    telegram_share.offer(cfg)
    return copied


def test_edit_preview_and_confirm(monkeypatch, tmp_path, capsys):
    cfg = isolated(tmp_path)
    answers = iter(["1", "5", "2", "خبر", "3", "لینک {n}", "4", "@News98", "5", "6", "7", "s"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    (post,) = prompt(monkeypatch, cfg, "TP\x13", rows(8))
    assert post in capsys.readouterr().out
    assert share_options.load(cfg).limit == 5 and post.count("https://") == 5
    assert "🚀 **خبر**" in post and "لینک ۵ · MTProto · P95" in post and post.endswith("@News98")
    assert not share_options.previous(cfg, "mtproto")
    discard = iter(["9", ""])
    monkeypatch.setattr("builtins.input", lambda prompt: next(discard))
    telegram_share.configure(cfg)
    assert share_options.load(cfg).limit == 5


def test_copy_history_is_previous_success_only_per_network_and_family(tmp_path, monkeypatch):
    cfg = isolated(tmp_path)
    options = ShareOptions(limit=3, skip_previous=True)
    share_options.save(cfg, options)
    sample = rows(6)
    assert not prompt(monkeypatch, cfg, "p\r", sample)
    assert not share_options.previous(cfg, "mtproto")
    (first,) = prompt(monkeypatch, cfg, "C", sample)
    assert sample[0]["web_link"] in first and sample[3]["web_link"] not in first
    old = share_options.previous(cfg, "mtproto")
    assert len(old) == 3 and not share_options.previous(cfg, "webproxy")
    (failed,) = prompt(monkeypatch, cfg, "c", sample, mode="telegram", success=False)
    assert share_options.previous(cfg, "mtproto") == old
    (second,) = prompt(monkeypatch, cfg, "pc", sample, mode="telegram")
    assert second == failed and sample[3]["web_link"] in second and sample[0]["web_link"] not in second
    assert not old & share_options.previous(cfg, "mtproto")
    for f in cfg._user_data_dir.rglob("*.json"):
        persisted = f.read_text(encoding="utf8")
        assert all(x not in persisted for x in ("t.me", "proxy-1", "secret", "12" * 16))
    cfg.scan.network = "wifi"
    assert share_options.load(cfg) == ShareOptions() and not share_options.previous(cfg, "mtproto")
    cfg.scan.network = "mobile"
    share_options.save(cfg, ShareOptions())
    assert not share_options.previous(cfg, "mtproto")


def test_changed_preview_is_not_copied(tmp_path, monkeypatch):
    cfg = isolated(tmp_path)
    sample = rows(2)

    def change(key):
        if key == "c":
            sample[0]["provisional"] = True

    assert not prompt(monkeypatch, cfg, "pc", sample, before=change)


def test_expired_while_previewing(tmp_path, monkeypatch):
    cfg = isolated(tmp_path)
    sample = rows(2)
    later = time.time() + 86401

    def expire(key):
        if key == "c":
            monkeypatch.setattr(time, "time", lambda: later)

    assert not prompt(monkeypatch, cfg, "pc", sample, before=expire)


def test_retest_only_shown_entries_without_replacement(tmp_path, monkeypatch, capsys):
    cfg = isolated(tmp_path)
    cfg.scan.prefilter = cfg.scan.source_health_enabled = False
    cfg.scan.finalists = 4
    cfg.scan.finalist_ping_interval_seconds = 0.1
    cfg.scan.finalist_reconnect_delay_seconds = 0
    cfg._favourite_proxies = candidates(4)
    install_probes(monkeypatch)
    original = [result.to_dict() for result in run_scan(cfg, "mtproto").eligible]
    assert len(original) == 4
    calls = []

    async def check(proxy, **options):
        calls.append(proxy.server)
        if proxy.server == original[0]["server"]:
            return TestSample(False)
        return passing_sample(options["dc_id"], options["ping_count"], latency=140)

    share_options.save(cfg, ShareOptions(show_latency=True))
    install_probes(monkeypatch, strict=check)
    (post,) = prompt(monkeypatch, cfg, "Rc", original)
    assert post in capsys.readouterr().out
    assert set(calls) == {item["server"] for item in original[:3]}
    assert post.count("P95 140 ms") == 2
    assert [line for line in post.splitlines() if line.startswith("https:")] == [
        row["web_link"] for row in original[1:3]
    ]


def test_no_copy_on_unavailable_retest_or_corrupted_settings(tmp_path, monkeypatch):
    cfg = isolated(tmp_path)
    assert not prompt(monkeypatch, cfg, "rc", rows())
    share_options.save(cfg, ShareOptions())
    path = next(cfg._user_data_dir.rglob("options.json"))
    path.write_text('{"limit":999}', encoding="utf8")
    assert not prompt(monkeypatch, cfg, "c", rows())
    answers = iter(["9", "s"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    telegram_share.configure(cfg)
    assert share_options.load(cfg) == ShareOptions()


def test_previous_copy_ignores_alternate_secret_spelling(tmp_path, monkeypatch):
    cfg = isolated(tmp_path)
    share_options.save(cfg, ShareOptions(skip_previous=True))
    row = rows(1)[0]
    encoded = base64.urlsafe_b64encode(bytes.fromhex(row["secret"])).decode().rstrip("=")
    alternative = {**row, "secret": encoded, "web_link": row["web_link"].replace(row["secret"], encoded)}
    (post,) = prompt(monkeypatch, cfg, "c", [alternative, row])
    assert post.count("https://") == 1 and alternative["web_link"] in post
    assert not prompt(monkeypatch, cfg, "c", [row])


def test_change_network_after_preview_aborts(tmp_path, monkeypatch):
    cfg = isolated(tmp_path)

    def switch(key):
        if key == "c":
            cfg.scan.network = "wifi"

    assert not prompt(monkeypatch, cfg, "pc", rows(), before=switch)


def test_new_template_after_preview_is_shown_before_copy(tmp_path, monkeypatch, capsys):
    cfg = isolated(tmp_path)
    answers = iter(["4", "NewChannel", "s"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    (post,) = prompt(monkeypatch, cfg, "ptc", rows())
    output = capsys.readouterr().out
    assert post.endswith("@NewChannel") and post in output and "@SymexVPN" in output
