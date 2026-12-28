"""No account, network or system clipboard access in these sharing tests."""

import base64
import json
import os
import sys
import time
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

import main
from scan import mode_folder
from telegram_webproxy.models import TelegramWebProxy
from tests.test_v4_cli_integration import isolated
from tests.test_v4_media import qualified
from utils import telegram_share as share
from utils.recheck_state import record_rechecks


def rows(n=3):
    return [qualified(f"proxy-{i}.example", age=120 + i).to_dict() for i in range(1, n + 1)]


def test_farsi_post_uses_latest_observation_order_and_top_ten(tmp_path):
    sample = rows(11)
    text = share.share_text(sample, "mtproto", "MCI", tmp_path, 1800)
    clock = time.strftime("%H:%M", time.localtime(sample[0]["latest_observed_at"]))
    expected = clock.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
    assert text.startswith(
        "🚀 **پروکسی‌های تست‌شده تلگرام**\n\n📡 اپراتور: همراه اول\n"
        f"🕐 زمان تست: {expected}\n✅ هر ۱۰ پروکسی با موفقیت متصل شدند.\n\n"
        "**لیست پروکسی‌ها:**\n\n1️⃣ پروکسی شماره ۱\n"
    )
    assert "🔟 پروکسی شماره ۱۰\n" + sample[9]["web_link"] in text
    assert text.count("https://t.me/proxy?") == 10 and "proxy-11" not in text
    assert [x for x in text.splitlines() if x.startswith("https:")] == [r["web_link"] for r in sample[:10]]
    assert text.endswith(
        "⚠️ توجه: پروکسی‌ها در زمان تست فعال بوده‌اند؛ پایداری اتصال در ساعات آینده تضمین‌شده نیست."
        "\n\n📌 پروکسی‌های جدید و تست‌شده:\n@SymexVPN"
    )


@pytest.mark.parametrize(
    "network,label",
    [
        ("irancell", "ایرانسل"),
        ("rightel", "رایتل"),
        ("default", "نامشخص"),
        ("hamrah-aval", "همراه اول"),
        ("wifi", "وای‌فای"),
        ("home-5", "home-5"),
    ],
)
def test_operator_and_singular(tmp_path, network, label):
    item = rows(1)[0]
    text = share.share_text([item, item], "telegram", network, tmp_path, 1800)
    assert f"اپراتور: {label}\n" in text
    assert "✅ ۱ پروکسی با موفقیت متصل شد." in text and text.count(item["web_link"]) == 1


def test_webproxy_and_unshareable_rows(tmp_path):
    result = qualified()
    result.proxy = TelegramWebProxy("relay.example/one", "ac" * 16)
    web = result.to_dict()
    assert result.proxy.web_link() in share.share_text([web], "webproxy", "wifi", tmp_path, 1800)
    assert not share.share_text([web], "mtproto", "wifi", tmp_path, 1800)
    assert not share.share_text(rows(), "web", "wifi", tmp_path, 1800)
    item = rows(1)[0]
    for pair in (
        {"provisional": True},
        {"network": "other"},
        {"strict_eligible": False},
        {"verification_profile": "transport"},
        {"web_link": "https://evil.example"},
        {"web_link": item["web_link"] + "&extra=1"},
        {"latest_observed_at": time.time() + 600},
    ):
        assert not share.share_text([{**item, **pair}], "mtproto", "wifi", tmp_path, 1800)
    assert not share.share_text([item], "mtproto", "wifi", tmp_path, 60)


def fake_tty(monkeypatch, key, before=None):
    copied = []
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(share, "copy_text", lambda text: copied.append(text) or True)

    @contextmanager
    def reader():
        if before:
            before()
        yield lambda: key

    monkeypatch.setattr(share, "_key_reader", reader)
    return copied


def test_deferred_key_drops_new_failure_and_never_substitutes_an_unseen_proxy(tmp_path, monkeypatch):
    config = isolated(tmp_path)
    folder = mode_folder(config, "mtproto")
    sample = rows(2)
    identity = "a" * 64
    sample[0]["candidate_id"] = identity
    copied = fake_tty(monkeypatch, "\x13", lambda: record_rechecks(folder, {identity: sample[0]}, []))
    share.begin(config)
    share.remember(config, "mtproto", folder, sample)
    share.offer(config)
    share.offer(config)
    assert len(copied) == 1
    assert sample[0]["web_link"] not in copied[0] and sample[1]["web_link"] in copied[0]


@pytest.mark.parametrize("key", ["\x13", "c", "\r"])
def test_real_saved_top_command_can_copy_or_leave(tmp_path, monkeypatch, key):
    cfg = isolated(tmp_path)
    sample = rows()
    folder = mode_folder(cfg, "telegram")
    folder.mkdir(parents=True)
    (folder / "proxy.json").write_text(json.dumps(sample))
    copied = fake_tty(monkeypatch, key)
    monkeypatch.setattr(main, "load_config", lambda *a: cfg)
    monkeypatch.setattr(main, "setup_logger", lambda **kw: None)
    assert main.main(["top", "2", "--mode", "telegram"]) == 0
    if key == "\r":
        assert not copied
    else:
        assert len(copied) == 1 and copied[0].count("https://t.me/proxy?") == 2
        assert sample[2]["web_link"] not in copied[0]


def test_new_scan_and_menu_copy_once(tmp_path, monkeypatch):
    cfg = isolated(tmp_path)
    copied = fake_tty(monkeypatch, "\x13")
    monkeypatch.setattr(main, "run_pipeline", lambda *a, **kw: [qualified()])
    answers = iter(["8", "mci", "1", "1", "6"])
    monkeypatch.setattr("builtins.input", lambda *a: next(answers))
    main.interactive_menu(cfg)
    assert len(copied) == 1 and "اپراتور: همراه اول" in copied[0]


def test_pipe_does_not_wait_and_expiry_during_keypress_is_checked(tmp_path, monkeypatch):
    cfg = isolated(tmp_path)
    sample = rows()
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    share.begin(cfg)
    share.remember(cfg, "mtproto", tmp_path, sample)
    assert cfg._share_pending is None
    expired = time.time() + 2000
    copied = fake_tty(monkeypatch, "\x13", lambda: monkeypatch.setattr(time, "time", lambda: expired))
    share.begin(cfg)
    share.remember(cfg, "mtproto", tmp_path, sample)
    share.offer(cfg)
    assert not copied


def test_windows_uses_utf8_stdin_and_keeps_links_out_of_arguments(monkeypatch):
    text = "🚀 همراه اول\nhttps://t.me/proxy?secret=private"

    def run(command, **options):
        assert "Set-Clipboard" in command[-1] and "private" not in str(command)
        assert options["input"].decode("utf-8") == text
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(share.subprocess, "run", run)
    assert share.copy_text(text)


def test_termux_osc52_copy_is_utf8_and_long_posts_use_api(monkeypatch, capsys):
    text = "📡 اپراتور: همراه اول\n@SymexVPN"
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setenv("TERMUX_VERSION", "0.118.3")
    for name in ("TMUX", "STY", "SSH_CONNECTION"):
        monkeypatch.delenv(name, raising=False)
    assert share.copy_text(text)
    assert capsys.readouterr().out == "\x1b]52;c;" + base64.b64encode(text.encode()).decode() + "\a"
    monkeypatch.setattr(share.shutil, "which", lambda name: name)
    monkeypatch.setattr(
        share, "_pipe", lambda cmd, payload: cmd == ["termux-clipboard-set"] and payload == text * 300
    )
    assert share.copy_text(text * 300)
    assert not capsys.readouterr().out


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX terminal settings")
def test_ctrl_s_key_bypasses_xoff_and_restores_terminal(monkeypatch):
    import pty
    import termios

    master, slave = pty.openpty()
    try:
        with os.fdopen(slave, "r", encoding="utf-8") as stream:
            monkeypatch.setattr(sys, "stdin", stream)
            initial = termios.tcgetattr(slave)
            initial[0] |= termios.IXON
            termios.tcsetattr(slave, termios.TCSANOW, initial)
            original = termios.tcgetattr(slave)
            with share._key_reader() as read:
                assert not termios.tcgetattr(slave)[0] & termios.IXON
                os.write(master, b"\x13\n")
                assert read() == "\x13"
            assert termios.tcgetattr(slave) == original
    finally:
        os.close(master)


@pytest.mark.parametrize("prefix,scan", [("\0", "C"), ("\0", "\x13"), ("\xe0", "c")])
def test_windows_extended_keys_cannot_trigger_copy(prefix, scan, monkeypatch, tmp_path):
    cfg = isolated(tmp_path)
    copied = []
    keys = iter([prefix, scan, "\r"])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "msvcrt", SimpleNamespace(getwch=lambda: next(keys)))
    monkeypatch.setattr(share, "copy_text", lambda text: copied.append(text) or True)
    share.begin(cfg)
    share.remember(cfg, "mtproto", tmp_path, rows())
    share.offer(cfg)
    assert not copied
    assert next(keys, None) is None
