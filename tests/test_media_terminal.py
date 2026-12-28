"""Terminal regression checks using exclusively synthetic input and no account access."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import main
from media_test import runner
from tests.test_v4_cli_integration import isolated
from tests.test_v4_media import qualified

POST = "https://t.me/example/13"


@pytest.fixture
def config(tmp_path, monkeypatch):
    cfg = isolated(tmp_path)
    monkeypatch.setattr(main, "load_config", lambda *args: cfg)
    monkeypatch.setattr(main, "setup_logger", lambda **kwargs: None)
    return cfg


def output(capsys):
    streams = capsys.readouterr()
    return " ".join((streams.out + streams.err).split())


def test_bad_public_link_is_distinct_from_missing_scan_and_never_echoed(config, capsys):
    for url in ("https://t.me/proxy?secret=hidden", "https://[hidden", "https://t.me/c/123/hidden"):
        assert main.main(["media-test", "--link", url]) == 1
        text = output(capsys)
        assert "https://t.me/CHANNEL/123" in text
        assert "hidden" not in text and "ValueError" not in text
    assert main.main(["media-test", "--link", POST]) == 1
    text = output(capsys)
    assert "best10" in text and "mobile" in text and POST not in text


@pytest.mark.parametrize("flag,value", [("--top", "6"), ("--budget-mib", "101"), ("--minutes", "11")])
def test_command_explains_limit_before_login(config, capsys, flag, value):
    assert main.main(["media-test", "--link", POST, flag, value]) == 1
    assert flag in output(capsys)


def test_missing_dependency_shows_install_command_before_account_prompt(config, monkeypatch, capsys):
    monkeypatch.setattr(main, "_media_candidates", lambda *a: [qualified()])
    monkeypatch.setitem(runner.sys.modules, "telethon", None)
    monkeypatch.setattr(runner, "_hidden_input", lambda *a: pytest.fail("unexpected prompt"))
    assert main.main(["media-test", "--link", POST]) == 1
    assert "requirements-media.txt" in output(capsys)


def test_terminal_bad_field_only_repeats_that_field(monkeypatch, capsys):
    prompts = []
    values = iter(["bad-id", "۱۲۳", "bad-hash", "d" * 32, "bad-phone", "+۹۸ ۹۱۲-۳۴۵-۶۷۸۹"])

    def read(label):
        prompts.append(label)
        return next(values)

    monkeypatch.setattr(runner, "_hidden_input", read)
    data = runner._credentials()
    assert data.api_id == 123 and data.api_hash == "d" * 32 and data.phone == "+989123456789"
    assert len(prompts) == 6 and prompts[::2] == prompts[1::2]
    text = output(capsys)
    assert all(field in text for field in ("API ID", "API hash", "country code"))
    assert all(value not in text for value in ("bad-id", "bad-phone", "bad-hash", data.phone, data.api_hash))


def test_credential_validation_is_bounded_and_stops_before_next_field(monkeypatch, capsys):
    prompts = []
    monkeypatch.setattr(runner, "_hidden_input", lambda label: prompts.append(label) or "bad-private")
    with pytest.raises(ValueError, match="API ID"):
        runner._credentials()
    assert len(prompts) == 3 and all("API ID" in p for p in prompts)
    assert "bad-private" not in output(capsys)


def test_blank_credential_cancels_without_asking_for_another_field(monkeypatch):
    answers = iter(["123", ""])
    monkeypatch.setattr(runner, "_hidden_input", lambda *a: next(answers))
    with pytest.raises(EOFError):
        runner._credentials()


def test_interactive_link_retries_then_cancels_before_account(config, monkeypatch, capsys):
    monkeypatch.setattr(main, "_media_candidates", lambda *a: [qualified()])
    monkeypatch.setattr(runner, "require_telethon", lambda: None)
    inputs = iter(["https://t.me/c/123/hidden", "0"])
    monkeypatch.setattr(runner, "_hidden_input", lambda prompt: next(inputs))
    monkeypatch.setattr(runner, "run_media_test", lambda *a, **kw: pytest.fail("must not perform login"))
    assert main.main(["media-test"]) == 130
    text = output(capsys)
    assert "https://t.me/CHANNEL/123" in text and "/c/123/hidden" not in text


def test_menu_rejects_missing_scan_before_requesting_post(config, monkeypatch, capsys):
    replies = iter(["16", "1", "6"])
    monkeypatch.setattr("builtins.input", lambda label: next(replies))
    main.interactive_menu(config)
    text = output(capsys)
    assert "best10" in text and "Bye!" in text


def test_runtime_exception_text_and_type_do_not_reach_output(config, monkeypatch, capsys):
    class PrivateIdentifierError(ValueError):
        pass

    def fail(*args, **kwargs):
        raise PrivateIdentifierError("account-private")

    monkeypatch.setattr(main, "cmd_media_test", fail)
    assert main.main(["media-test", "--link", POST]) == 1
    text = output(capsys)
    assert "PrivateIdentifier" not in text and "account-private" not in text and POST not in text


@pytest.mark.parametrize(
    "status,expected", [("complete", 0), ("partial", 1), ("cancelled", 130), ("authentication_failed", 1)]
)
def test_media_exit_status_and_unconfirmed_logout(config, monkeypatch, capsys, status, expected):
    def result(*a, **kw):
        return {"status": status, "logout_status": "not_confirmed", "ranked_candidate_ids": ["a" * 64]}

    monkeypatch.setattr(main, "_media_candidates", lambda *a: [qualified()])
    monkeypatch.setattr(runner, "run_media_test", result)
    monkeypatch.setattr("media_test.report.write_report", lambda *a: None)
    assert main.main(["media-test", "--link", POST]) == expected
    assert output(capsys).count("Devices") == 1


def test_unconfirmed_logout_survives_write_error(config, monkeypatch, capsys):
    def fail(*a):
        raise OSError("private-report-path")

    report = {"status": "complete", "logout_status": "not_confirmed"}
    monkeypatch.setattr(main, "_media_candidates", lambda *a: [qualified()])
    monkeypatch.setattr(runner, "run_media_test", lambda *a, **kw: report)
    monkeypatch.setattr("media_test.report.write_report", fail)
    assert main.main(["media-test", "--link", POST]) == 1
    text = output(capsys)
    assert text.count("Devices") == 1 and "save" in text
    assert "private-report-path" not in text and POST not in text


@pytest.mark.parametrize("module", [None, SimpleNamespace(__version__="0.1")])
def test_windows_installer_guidance_uses_app_python(config, monkeypatch, capsys, module):
    interpreter = Path(".venv/Scripts/python.exe").absolute()
    monkeypatch.setattr(runner.sys, "executable", str(interpreter))
    assert main.main(["media-test", "--link", POST]) == 1
    assert r".\.venv\Scripts\python.exe launcher.py best10" in output(capsys)
    monkeypatch.setattr(main, "_media_candidates", lambda *a: [qualified()])
    monkeypatch.setitem(runner.sys.modules, "telethon", module)
    assert main.main(["media-test", "--link", POST]) == 1
    assert r".\.venv\Scripts\python.exe -m pip install -r requirements-media.txt" in output(capsys)


def test_unsafe_terminal_fails_closed_in_cli(config, monkeypatch, capsys):
    monkeypatch.setattr(main, "_media_candidates", lambda *a: [qualified()])
    monkeypatch.setattr(runner, "require_telethon", lambda: None)
    monkeypatch.setattr(runner.sys, "stdin", SimpleNamespace(isatty=lambda: False))
    monkeypatch.setattr(runner.getpass, "getpass", lambda prompt: pytest.fail("unexpected prompt"))
    assert main.main(["media-test"]) == 1
    assert "interactive terminal" in output(capsys)


@pytest.mark.parametrize("interrupt", ["", "  ", EOFError(), KeyboardInterrupt()])
async def test_cancel_login_never_submits_empty_code_and_still_cleans_up(interrupt):
    pytest.importorskip("telethon")
    client = SimpleNamespace(
        connect=AsyncMock(),
        disconnect=AsyncMock(),
        send_code_request=AsyncMock(),
        sign_in=AsyncMock(),
        log_out=AsyncMock(return_value=True),
        session=SimpleNamespace(
            dc_id=2, server_address="dc.example", port=443, auth_key=SimpleNamespace(key=b"x" * 256)
        ),
    )

    def read(label):
        if isinstance(interrupt, BaseException):
            raise interrupt
        return interrupt

    report = await runner.run_media_test_async(
        [qualified()],
        network_profile="mobile",
        message_link=POST,
        _client_factory=lambda *a: client,
        _account=runner.Credentials(123, "a" * 32, "+123456789"),
        _prompt=read,
    )
    client.sign_in.assert_not_awaited()
    client.send_code_request.assert_awaited_once()
    client.log_out.assert_awaited_once()
    client.disconnect.assert_awaited_once()
    assert report["status"] == "cancelled" and report["logout_status"] == "confirmed"


def test_post_delimiters_and_embedded_controls_cannot_be_silently_stripped(config, capsys):
    for suffix in ("?", "#", "?single", "#fragment", "\n/extra", "\t0"):
        assert main.main(["media-test", "--link", POST + suffix]) == 1
        assert "https://t.me/CHANNEL/123" in output(capsys)


def test_localized_digits_only_apply_to_login_code():
    assert runner._login_input(lambda _: " ۱۲۳٤٥ ", "code") == "12345"
    assert runner._login_input(lambda _: " ۱۲۳٤٥ ", "password", password=True) == " ۱۲۳٤٥ "
    with pytest.raises(runner.asyncio.CancelledError):
        runner._login_input(lambda _: "", "password", password=True)
