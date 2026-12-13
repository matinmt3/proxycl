"""Install explicitly pinned Windows release ZIPs without a Git checkout.

Only manifest files participate in the transaction. Candidate verification
uses the installed interpreter and cannot modify that environment. Keep the
old files until the new release and its installation markers are in place.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path
from uuid import uuid4

if __name__ == "__main__":
    # install.ps1 runs this file from a hash-verified stage using python -I.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils.process_lock import OutputRootLock
from utils.updater import UpdateError, _atomic, _managed, _read, _run

MARKER = ".revmamad-windows-release"
READY = ".revmamad-windows-ready"
MANIFEST = "MANIFEST.sha256"
DIGEST = re.compile(r"[0-9a-f]{64}")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-z]+\.[0-9]+)?")
REQUIRED = {"launcher.py", "main.py", "requirements-lite.txt", "BUILD.json"}
LIMIT = 64 * 1024 * 1024


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _member(root, name):
    """Refuse redirects, NTFS aliases and any program path overlapping user data."""
    parts = name.split("/")
    forbidden = {".git", ".venv", "venv", ".revmamad", "output", "logs", MARKER, READY, "run-revmamad.cmd"}
    if parts[0].lower() in forbidden or any(
        not re.fullmatch(r"[a-zA-Z0-9_.-][a-zA-Z0-9_. -]*", part)
        or part.endswith((".", " "))
        or re.fullmatch(r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])", part.split(".")[0])
        for part in parts
    ):
        raise UpdateError("Unsafe release file name")
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink() or path.is_junction():
            raise UpdateError("Release files cannot be redirected")
    if path.exists() and not path.is_file():
        raise UpdateError("A directory occupies a release file")
    return path


def _manifest(root):
    path = _member(root, MANIFEST)
    if not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise UpdateError("Missing or oversized release manifest. Restore the original ZIP first.")
    files = {MANIFEST: _digest(path)}
    seen = {MANIFEST.casefold()}
    for line in path.read_text(encoding="utf-8").splitlines():
        checksum, _, name = line.partition("  ")
        if name.casefold() in seen or not DIGEST.fullmatch(checksum):
            raise UpdateError("Invalid or duplicate release manifest entry")
        _member(root, name)
        files[name] = checksum
        seen.add(name.casefold())
    if not REQUIRED.issubset(files):
        raise UpdateError("Incomplete release manifest")
    return files


def _version(root):
    document = _read(_member(root, "BUILD.json"))
    version = document.get("version") if document else None
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise UpdateError("Invalid release metadata")
    return version


def _extract(archive, expected, stage):
    # Use one open descriptor for hashing and parsing. Only extract after
    # verifying the SHA-256 supplied separately by the operator.
    with Path(archive).open("rb") as stream:
        if (
            os.fstat(stream.fileno()).st_size > LIMIT
            or hashlib.file_digest(stream, "sha256").hexdigest() != expected
        ):
            raise UpdateError("ZIP checksum mismatch or archive too large")
        stream.seek(0)
        with zipfile.ZipFile(stream) as z:
            if len(z.infolist()) > 4096 or sum(i.file_size for i in z.infolist()) > LIMIT:
                raise UpdateError("Release archive is too large")
            names = set()
            prefix = None
            for item in z.infolist():
                if item.is_dir():
                    continue
                parent, _, name = item.filename.partition("/")
                if prefix is None:
                    prefix = parent
                if parent != prefix or name.casefold() in names:
                    raise UpdateError("Invalid ZIP root or duplicate entry")
                names.add(name.casefold())
                path = _member(stage, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as target:
                    target.write(z.read(item))
    files = _manifest(stage)
    if names != {name.casefold() for name in files} or any(_digest(stage / k) != v for k, v in files.items()):
        raise UpdateError("Release files differ from the manifest")
    if prefix != "Revmamad-v" + _version(stage):
        raise UpdateError("Unexpected release folder")
    return files


def _replace(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            handle.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _switch(root, stage, before, after):
    """Only overwrite the preceding release or a partially switched file."""
    names = sorted(before.keys() | after.keys())

    def needs_change(name):
        dest = _member(root, name)
        current = _digest(dest) if dest.exists() else None
        if current == after.get(name):
            return False
        if current != before.get(name):
            raise UpdateError("Release files changed locally. Preserve your edits before switching versions.")
        return True

    # A user edit in a later file must not cause a half-restored installation.
    changes = [name for name in names if needs_change(name)]
    for name in changes:
        dest = _member(root, name)
        if not needs_change(name):
            continue
        if name not in after:
            dest.unlink()
        else:
            body = _member(stage, name).read_bytes()
            if hashlib.sha256(body).hexdigest() != after[name]:
                raise UpdateError("Staged release file changed during update")
            _replace(dest, body)


def _markers(root, checksum, version):
    _replace(root / MARKER, (checksum + "\n").encode("ascii"))
    _replace(root / READY, (version + "\n").encode("ascii"))


def _restore(root, store, record):
    if not record or not re.fullmatch(r"win-[0-9a-f]{32}", record.get("folder", "")):
        raise UpdateError("No previous Windows ZIP installation is available for rollback")
    folder = store / record["folder"]
    if folder.resolve() != folder or folder.is_junction():
        raise UpdateError("Invalid rollback directory")
    for key in ("before", "after", "original", "candidate"):
        if not DIGEST.fullmatch(record.get(key, "")):
            raise UpdateError("Invalid rollback metadata")
    old, new = folder / "old", folder / "new"
    for src, key in [(old, "original"), (new, "candidate")]:
        if src.resolve() != src or _digest(_member(src, MANIFEST)) != record[key]:
            raise UpdateError("Rollback manifest was modified")
    previous, current = _manifest(old), _manifest(new)
    if any(_digest(old / name) != checksum for name, checksum in previous.items()):
        raise UpdateError("Rollback copy failed verification")
    if (root / MARKER).read_text().strip().lower() not in (record["after"], record["before"]):
        raise UpdateError("This backup does not match the installed release")
    _switch(root, old, current, previous)
    _markers(root, record["before"], _version(old))
    return {
        "status": "rolled_back",
        "version": _version(old),
        "user_data_preserved": True,
        "restart_required": True,
    }


def update_zip(root, *, check=False, rollback=False, archive=None, sha256=None, output_folder=None):
    root = Path(root).resolve()
    if rollback and (archive or sha256 or check):
        raise UpdateError("Rollback cannot be combined with a candidate or --check")
    if (archive is None) != (sha256 is None) or (sha256 is not None and not DIGEST.fullmatch(sha256.lower())):
        raise UpdateError("Provide both --file ZIP and --sha256 HASH")
    if (root / ".git").exists() or any((root / k).is_symlink() for k in (MARKER, READY)):
        raise UpdateError("This is not a managed Windows ZIP installation")
    store = _managed(root) / "updates"
    pending, previous = store / "windows-pending.json", store / "windows-previous.json"
    with (
        OutputRootLock(store, operation="update"),
        OutputRootLock(output_folder or root / "output", operation="update"),
    ):
        installed = (root / MARKER).read_text(encoding="ascii").strip().lower()
        if not DIGEST.fullmatch(installed):
            raise UpdateError("Invalid installation marker")
        if rollback:
            record = _read(pending) if pending.is_file() else _read(previous)
            result = _restore(root, store, record)
            if _read(previous) == record:
                previous.unlink(missing_ok=True)
            pending.unlink(missing_ok=True)
            return result
        if pending.exists():
            raise UpdateError("Interrupted Windows installation. Run update --rollback before retrying.")
        # A pinned same-version ZIP can restore even a missing manifest.
        if (
            archive is not None
            and not check
            and installed == sha256.lower()
            and not (root / MANIFEST).exists()
        ):
            with tempfile.TemporaryDirectory(dir=store, prefix="repair-") as directory:
                source = Path(directory)
                _extract(archive, installed, source)
                _replace(root / MANIFEST, (source / MANIFEST).read_bytes())
        old = _manifest(root)
        missing = [k for k in old if not (root / k).is_file()]
        changed = [k for k, v in old.items() if k not in missing and _digest(root / k) != v]
        if archive is None:
            if not check:
                raise UpdateError("Use update --file ZIP --sha256 HASH for a verified Windows ZIP update")
            return {
                "format": "windows-zip",
                "scope": "local_files",
                "version": None if "BUILD.json" in missing + changed else _version(root),
                "sha256": installed,
                "status": "repair_required" if missing or changed else "verified",
                "missing": len(missing),
                "modified": len(changed),
                "rollback_available": previous.is_file(),
                "next": "Check a release with update --check --file ZIP --sha256 HASH",
            }
        sha256 = sha256.lower()
        if changed or (missing and installed != sha256):
            raise UpdateError(
                "Local edits or missing files found. Preserve edits and repair the original release first."
            )
        with tempfile.TemporaryDirectory(dir=store, prefix="candidate-") as stage_name:
            stage = Path(stage_name)
            new = _extract(archive, sha256, stage)
            if installed == sha256 and old != new:
                raise UpdateError("The installed manifest does not match this archive")
            if installed != sha256 and "utils/windows_release.py" not in new:
                raise UpdateError("Candidate lacks ZIP recovery. Use --rollback for a previous installation.")
            if old["requirements-lite.txt"] != new["requirements-lite.txt"]:
                raise UpdateError("Runtime requirements changed. Install this ZIP into a separate directory.")
            for k in new.keys() - old.keys():
                if _member(root, k).exists():
                    raise UpdateError("Candidate would overwrite an existing personal file")
            status = "available" if installed != sha256 else "repair_required" if missing else "up_to_date"
            version = _version(stage)
            if check or status == "up_to_date":
                return {"format": "windows-zip", "version": version, "status": status}
            _run([sys.executable, "-B", "main.py", "selftest", "--network", "update-validation"], cwd=stage)
            if installed == sha256:
                # Restore only missing files, so edited and personal data survive.
                _switch(root, stage, {k: v for k, v in old.items() if k not in missing}, new)
                _markers(root, sha256, version)
                return {"status": "repaired", "version": version, "restored": len(missing)}
            backup = store / ("win-" + uuid4().hex)
            old_dir, new_dir = backup / "old", backup / "new"
            new_dir.mkdir(parents=True)
            _replace(new_dir / MANIFEST, (stage / MANIFEST).read_bytes())
            for k, v in old.items():
                body = _member(root, k).read_bytes()
                if hashlib.sha256(body).hexdigest() != v:
                    raise UpdateError("The installed files changed during staging")
                _replace(old_dir / k, body)
            record = {
                "folder": backup.name,
                "before": installed,
                "after": sha256,
                "original": old[MANIFEST],
                "candidate": new[MANIFEST],
            }
            _atomic(pending, record)
            try:
                _switch(root, stage, old, new)
                _markers(root, sha256, version)
                _atomic(previous, record)
            except BaseException:
                _restore(root, store, record)
                pending.unlink()
                raise
            pending.unlink()
            return {
                "status": "updated",
                "version": version,
                "user_data_preserved": True,
                "restart_required": True,
            }


if __name__ == "__main__":
    try:
        root = Path(sys.argv[1]).resolve()
        pending = root / ".revmamad" / "updates" / "windows-pending.json"
        if pending.is_file():
            print(json.dumps(update_zip(root, rollback=True)))
        print(json.dumps(update_zip(root, archive=sys.argv[2], sha256=sys.argv[3])))
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        sys.exit(str(exc))
