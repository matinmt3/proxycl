"""Launcher process ownership must preserve terminal Ctrl+C handling."""

import os
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import launcher


def test_posix_launcher_replaces_wrapper_and_preserves_arguments(tmp_path, monkeypatch):
    calls = []

    class ReplacedProcess(BaseException):
        pass

    def replace(executable, arguments):
        calls.append((executable, arguments))
        raise ReplacedProcess

    monkeypatch.setattr(launcher, "__file__", str(tmp_path / "launcher.py"))
    monkeypatch.setattr(launcher.sys, "argv", ["launcher.py", "--config", "a b.yaml", "update", "--rollback"])
    monkeypatch.setattr(
        launcher,
        "os",
        SimpleNamespace(name="posix", chdir=lambda directory: calls.append(directory), execv=replace),
        raising=False,
    )
    monkeypatch.setattr(
        launcher.subprocess, "call", lambda *a, **kw: pytest.fail("Left a signal-owning wrapper")
    )
    with pytest.raises(ReplacedProcess):
        launcher.main()
    assert calls == [
        tmp_path,
        (
            sys.executable,
            [sys.executable, str(tmp_path / "main.py"), "--config", "a b.yaml", "update", "--rollback"],
        ),
    ]


def test_windows_launcher_keeps_child_status_and_cwd(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(launcher, "__file__", str(tmp_path / "launcher.py"))
    monkeypatch.setattr(launcher.sys, "argv", ["launcher.py", "selftest"])
    monkeypatch.setattr(launcher, "os", SimpleNamespace(name="nt"), raising=False)
    monkeypatch.setattr(launcher.subprocess, "call", lambda argv, **kw: calls.append((argv, kw)) or 7)
    assert launcher.main() == 7
    assert calls == [([sys.executable, str(tmp_path / "main.py"), "selftest"], {"cwd": tmp_path})]


def test_posix_launcher_reports_exec_failure(tmp_path, monkeypatch, capsys):
    def unavailable(*args):
        raise OSError("candidate interpreter unavailable")

    monkeypatch.setattr(launcher, "__file__", str(tmp_path / "launcher.py"))
    monkeypatch.setattr(
        launcher,
        "os",
        SimpleNamespace(name="posix", chdir=lambda directory: None, execv=unavailable),
        raising=False,
    )
    monkeypatch.setattr(launcher.subprocess, "call", lambda *a, **kw: pytest.fail("Unexpected child process"))
    assert launcher.main() == 1
    assert "candidate interpreter unavailable" in capsys.readouterr().err


@pytest.mark.skipif(os.name != "posix", reason="Requires a real POSIX controlling terminal")
def test_terminal_ctrl_c_reaches_app_without_killing_menu(tmp_path):
    import errno
    import pty
    import select
    import signal
    import time

    # This is an actual terminal-generated SIGINT, not signal.raise_signal or
    # a mocked subprocess. Both wrapper and application share the foreground
    # group in the old launcher; only the application should own its lifetime.
    shutil.copyfile(Path(launcher.__file__), tmp_path / "launcher.py")
    # Model a running scan first: Termux readline can defer a non-raising
    # Python signal callback while input() is waiting for a complete line.
    (tmp_path / "main.py").write_text(
        "import signal, sys, time\n"
        "from pathlib import Path\n"
        "assert Path.cwd() == Path(__file__).parent\n"
        "assert sys.argv[1:] == ['--fixture', 'argument with spaces']\n"
        "stop_requested = False\n"
        "def stopped(signum, frame):\n"
        "    global stop_requested\n"
        "    stop_requested = True\n"
        "signal.signal(signal.SIGINT, stopped)\n"
        "print('APP_READY', flush=True)\n"
        "while not stop_requested:\n"
        "    time.sleep(0.02)\n"
        "print('STOPPED_AND_SAVED', flush=True)\n"
        "while True:\n"
        "    command = input()\n"
        "    if command == 'exit':\n"
        "        print('MENU_EXIT_OK', flush=True)\n"
        "        break\n",
        encoding="utf-8",
    )
    child, terminal = pty.fork()
    if child == 0:
        try:
            os.execv(
                sys.executable,
                [sys.executable, str(tmp_path / "launcher.py"), "--fixture", "argument with spaces"],
            )
        finally:
            os._exit(127)
    output = bytearray()
    reaped = False

    def receive_until(marker):
        deadline = time.monotonic() + 10
        while marker not in output and time.monotonic() < deadline:
            if not select.select([terminal], [], [], 0.1)[0]:
                continue
            try:
                chunk = os.read(terminal, 8192)
            except OSError as exc:
                if exc.errno == errno.EIO:
                    break
                raise
            if not chunk:
                break
            output.extend(chunk)
        assert marker in output, output.decode(errors="replace")

    try:
        receive_until(b"APP_READY")
        os.write(terminal, b"\x03")
        receive_until(b"STOPPED_AND_SAVED")
        os.write(terminal, b"exit\n")
        receive_until(b"MENU_EXIT_OK")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            waited, status = os.waitpid(child, os.WNOHANG)
            if waited:
                reaped = True
                assert os.waitstatus_to_exitcode(status) == 0, output.decode(errors="replace")
                break
            time.sleep(0.05)
        assert reaped, "Launcher did not exit after the application completed"
        assert b"Traceback" not in output and b"KeyboardInterrupt" not in output
    finally:
        try:
            os.killpg(child, signal.SIGKILL)
        except ProcessLookupError:
            pass
        if not reaped:
            os.waitpid(child, 0)
        os.close(terminal)
