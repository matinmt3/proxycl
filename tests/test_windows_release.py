"""Regression cases for managed Windows releases. No downloads or local Git required."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

import launcher
from utils import updater
from utils import windows_release as windows

PUBLIC_HASH = "904d30b846605cbe6e94ce918c927743edecd1dd660756bebf182df80e06e921"
INSTALLER = Path(__file__).resolve().parents[1] / "install.ps1"


@pytest.mark.skipif(os.name != "nt", reason="Requires Windows PowerShell")
@pytest.mark.parametrize(
    "scenario", ["default", "blank", "missing_dashboard", "healthy", "wrong_tag", "bad_digest"]
)
def test_online_installer_fetches_pinned_beta_only_when_needed(tmp_path, scenario):
    """Stop at the download boundary, before any installation or access to the network."""
    target = tmp_path / "Revmamad-v5-beta4-win"
    if scenario in ("missing_dashboard", "healthy"):
        path, digest = build(tmp_path, "5.0.0-beta.4")
        target.mkdir()
        windows._extract(path, digest, target)
        windows._markers(target, PUBLIC_HASH, "5.0.0-beta.4")
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", target / ".venv"], check=True)
        if scenario == "missing_dashboard":
            (target / "dashboard/view.txt").unlink()
    script = r"""
$ErrorActionPreference = 'Stop'
if ($HOME -ne $env:TEST_HOME) { throw 'Unexpected test home' }
function Invoke-RestMethod {
    param($Uri, $TimeoutSec)
    if ($Uri -cne "https://api.github.com/repos/matinmt3/proxycl/releases/tags/v5.0.0-beta.4") {throw 'Unexpected tag'}
    $tag = "v$version"
    $digest = 'sha256:904d30b846605cbe6e94ce918c927743edecd1dd660756bebf182df80e06e921'
    if ($env:CASE -eq "wrong_tag") { $tag = "v4" }
    if ($env:CASE -eq "bad_digest") { $digest = "bad" }
    return @{draft=$false;tag_name=$tag;assets=@(@{name=$archiveName;browser_download_url=$archiveUrl;state='uploaded';digest=$digest})}
}
function Invoke-WebRequest {
    param([switch]$UseBasicParsing, $Uri, $OutFile, $TimeoutSec)
    Write-Output "request=$Uri hash=$archiveHash dir=$([IO.Path]::GetFileName($target))"
    [IO.File]::WriteAllBytes($OutFile, [byte[]]@())
}
$argsForTest = @{}
if ($env:CASE -eq 'blank') { $argsForTest = @{ArchivePath=''; ArchiveSHA256=''} }
try {
    & ([scriptblock]::Create([IO.File]::ReadAllText($env:INSTALLER))) @argsForTest -NoLaunch
} catch {
    Write-Output $_.Exception.Message
}
"""
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        cwd=tmp_path,
        env={
            **os.environ,
            "USERPROFILE": str(tmp_path),
            "TEST_HOME": str(tmp_path),
            "INSTALLER": str(INSTALLER),
            "CASE": scenario,
            "PIP_NO_INDEX": "1",
        },
        check=True,
        text=True,
        capture_output=True,
        timeout=30,
    )
    if scenario == "blank":
        assert "request=" not in result.stdout
        assert "Use -ArchivePath and -ArchiveSHA256 together" in result.stdout
    elif scenario in ("wrong_tag", "bad_digest"):
        assert "request=" not in result.stdout
        assert "Missing or invalid matching release" in result.stdout
    elif scenario == "healthy":
        assert "request=" not in result.stdout
        assert "5.0.0-beta.4 is installed" in result.stdout
    else:
        expected = (
            "https://github.com/matinmt3/proxycl/releases/download/v5.0.0-beta.4/REVMAMAD-v5.0.0-beta.4.zip"
        )
        assert f"request={expected} hash={PUBLIC_HASH} dir={target.name}" in result.stdout
        assert "checksum differs" in result.stdout
    assert not list(tmp_path.glob(".revmamad-stage-*"))
    assert target.exists() == (scenario in ("missing_dashboard", "healthy"))


def build(root, version, *, broken=False, extra=None):
    files = {
        "BUILD.json": json.dumps({"version": version}),
        "requirements-lite.txt": "",
        "main.py": "raise SystemExit(1)" if broken else f"print({version!r})",
        "launcher.py": "print('fixture')",
        "dashboard/view.txt": version,
        "utils/windows_release.py": "# test release",
        **(extra or {}),
    }
    files["MANIFEST.sha256"] = "".join(
        f"{hashlib.sha256(data.encode()).hexdigest()}  {name}\n" for name, data in files.items()
    )
    path = root / f"{version}.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(f"Revmamad-v{version}/{name}", content)
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def installed(tmp_path):
    root = tmp_path / "Windows installation"
    root.mkdir()
    original, digest = build(tmp_path, "5.0.0-alpha.1", extra={"old.py": "one"})
    windows._extract(original, digest, root)
    windows._markers(root, digest, "5.0.0-alpha.1")
    path, checksum = build(tmp_path, "5.0.0-beta.1", extra={"added.py": "two"})
    return root, dict(archive=path, sha256=checksum)


def test_update_and_rollback_preserve_user_data_and_never_require_git(installed, monkeypatch):
    root, args = installed
    monkeypatch.setattr(updater, "_git", lambda *_: pytest.fail("No Git for ZIP installations"))
    notes = [
        root / name for name in (".revmamad/user-data/settings.yaml", "output/latest.json", "my-data.txt")
    ]
    for note in notes:
        note.parent.mkdir(exist_ok=True, parents=True)
        note.write_text("unchanged")
    assert updater.update(root, check=True)["status"] == "verified"
    assert updater.update(root, check=True, **args)["status"] == "available"
    assert windows._version(root) == "5.0.0-alpha.1"
    assert updater.update(root, **args)["status"] == "updated"
    assert updater.update(root, check=True)["rollback_available"]
    assert (root / "added.py").is_file() and not (root / "old.py").exists()
    assert windows._version(root) == "5.0.0-beta.1"
    assert updater.update(root, rollback=True)["status"] == "rolled_back"
    assert windows._version(root) == "5.0.0-alpha.1"
    assert (root / "old.py").read_text() == "one" and not (root / "added.py").exists()
    assert not updater.update(root, check=True)["rollback_available"]
    assert all(p.read_text() == "unchanged" for p in notes)


def test_repair_missing_launcher_then_protect_local_edits(installed):
    root, args = installed
    updater.update(root, **args)
    (root / "launcher.py").unlink()
    assert updater.update(root, check=True)["missing"] == 1
    assert updater.update(root, **args)["status"] == "repaired"
    assert (root / "launcher.py").read_text() == "print('fixture')"
    (root / "launcher.py").write_text("print('my code')")
    with pytest.raises(updater.UpdateError, match="Local edits"):
        updater.update(root, **args)
    assert (root / "launcher.py").read_text() == "print('my code')"


def test_failed_digest_invalid_selftest_and_collision_leave_installation_intact(installed, tmp_path):
    root, args = installed
    bad, sha = build(tmp_path, "5.0.0-beta.2", broken=True)
    with pytest.raises(updater.UpdateError, match="checksum"):
        updater.update(root, archive=bad, sha256="0" * 64)
    with pytest.raises(updater.UpdateError, match="verification failed"):
        updater.update(root, archive=bad, sha256=sha)
    (root / "added.py").write_text("my code")
    with pytest.raises(updater.UpdateError, match="personal"):
        updater.update(root, **args)
    assert (root / "added.py").read_text() == "my code"
    assert windows._version(root) == "5.0.0-alpha.1"


def test_partial_switch_restores_original_files(installed, monkeypatch):
    root, args = installed
    replace = windows._replace

    def fail(path, content):
        if path == root / "dashboard/view.txt" and content == b"5.0.0-beta.1":
            raise PermissionError("locked")
        replace(path, content)

    monkeypatch.setattr(windows, "_replace", fail)
    with pytest.raises(PermissionError):
        updater.update(root, **args)
    assert windows._version(root) == "5.0.0-alpha.1"
    assert updater.update(root, check=True)["status"] == "verified"
    assert (root / "old.py").is_file() and not (root / "added.py").exists()


@pytest.mark.parametrize(
    "name",
    ["../outside.py", ".revmamad/user-data/settings.yaml", "output/note", "a:stream", "aux.txt", "a\\test"],
)
def test_unsafe_zip_member_rejected(installed, tmp_path, name):
    root, _ = installed
    archive, digest = build(tmp_path, "5.0.0-beta.3", extra={name: "bad"})
    with pytest.raises(updater.UpdateError):
        updater.update(root, archive=archive, sha256=digest)
    assert windows._version(root) == "5.0.0-alpha.1"


@pytest.mark.skipif(os.name != "nt", reason="Requires Windows console control events")
def test_windows_ctrl_c_child_can_save_and_exit_cleanly(tmp_path):
    """Generate an actual Ctrl+C in a private console, never the caller's."""
    shutil.copyfile(launcher.__file__, tmp_path / "launcher.py")
    (tmp_path / "main.py").write_text(
        "import time\n"
        "try:\n"
        "    print('ready', flush=True)\n"
        "    time.sleep(20)\n"
        "except KeyboardInterrupt:\n"
        "    print('saved', flush=True)\n"
        "    assert input() == 'exit'\n"
        "    print('bye')\n"
    )
    driver = r"""
import ctypes, os, signal, subprocess, sys
api = ctypes.windll.kernel32
pids = (ctypes.c_ulong * 8)()
assert api.GetConsoleProcessList(pids, 8) == 1 and pids[0] == os.getpid()
signal.signal(signal.SIGINT, lambda *_: None)
p = subprocess.Popen([sys.executable,'launcher.py'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.STDOUT, text=True)
try:
    assert p.stdout.readline().strip() == 'ready'
    assert api.GenerateConsoleCtrlEvent(0, 0)
    assert p.stdout.readline().strip() == 'saved'
    # Give the wrapper time to process the interrupt before normal menu exit.
    import time
    time.sleep(0.5)
    output, _ = p.communicate(input='exit\n',timeout=10)
    assert p.returncode == 0 and output.strip() == 'bye', (p.returncode,output)
finally:
    if p.poll() is None: p.kill()
"""
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = subprocess.SW_HIDE
    subprocess.run(
        [sys.executable, "-c", driver],
        cwd=tmp_path,
        creationflags=subprocess.CREATE_NEW_CONSOLE,
        startupinfo=info,
        capture_output=True,
        timeout=35,
        check=True,
    )


def test_rollback_preflights_every_path_before_replacing_code(installed):
    root, args = installed
    updater.update(root, **args)
    (root / "old.py").write_text("private change")
    with pytest.raises(updater.UpdateError, match="Preserve your edits"):
        updater.update(root, rollback=True)
    assert (root / "old.py").read_text() == "private change"
    assert (root / "added.py").read_text() == "two"
    assert windows._version(root) == "5.0.0-beta.1"
    assert updater.update(root, check=True)["status"] == "verified"


def test_repair_missing_manifest_from_identical_zip(installed):
    root, args = installed
    updater.update(root, **args)
    (root / windows.MANIFEST).unlink()
    (root / "main.py").unlink()
    assert updater.update(root, **args)["status"] == "repaired"
    assert updater.update(root, check=True)["status"] == "verified"


def test_zip_updates_respect_active_scan(installed):
    from concurrent.futures import ThreadPoolExecutor

    from utils.process_lock import OutputRootBusy, OutputRootLock

    root, args = installed
    with OutputRootLock(root / "output"), ThreadPoolExecutor(1) as pool:
        future = pool.submit(updater.update, root, **args)
        with pytest.raises(OutputRootBusy):
            future.result(timeout=10)
    assert windows._version(root) == "5.0.0-alpha.1"
