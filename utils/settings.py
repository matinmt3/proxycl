"""Save validated configuration separately from shipped files, with a backup."""

import hashlib
import json
import os
import tempfile
from dataclasses import asdict
from pathlib import Path

# Option 17 in alpha stored a full copy of the bundled remote lists. Match
# exact values and order so that custom and disabled sources remain untouched.
_ALPHA_REMOTES = {
    "sources": "3c901760ede2f6d618de62f5a6a43499074a390f6f4ee095c498fffa00cbf0e3",
    "web_sources": "c00525078e4a31f5b22e1c4a45d1f72ec929543f903bc7544ecf3e09ff187754",
}


def refresh_alpha_catalog(config):
    """Refresh unmodified saved defaults in memory, retaining local files."""
    from config.loader import AppConfig

    bundled = None
    for field, expected in _ALPHA_REMOTES.items():
        saved = getattr(config, field)
        remote = [asdict(item) for item in saved if not item.url.startswith("file://")]
        if hashlib.sha256(json.dumps(remote, sort_keys=True).encode()).hexdigest() != expected:
            continue
        if bundled is None:
            bundled = AppConfig.load()
        current = [item for item in getattr(bundled, field) if not item.url.startswith("file://")]
        local = [item for item in saved if item.url.startswith("file://")]
        setattr(config, field, current + local)


def save_settings(config):
    import yaml

    from config.loader import AppConfig
    from utils.process_lock import OutputRootLock
    from utils.user_sources import data_dir

    folder = data_dir(config)
    path = folder / "settings.yaml"
    document = asdict(config)
    document.pop("_path", None)
    # All paths in a loaded AppConfig are absolute; a relocated settings file
    # must not silently change the origin of a relative source/output path.
    body = yaml.safe_dump(document, allow_unicode=True, sort_keys=False)
    if len(body.encode("utf-8")) > 4 * 1024 * 1024:
        raise ValueError("Personal configuration exceeds 4 MiB")
    with OutputRootLock(config.output.folder, operation="settings"):
        folder.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", suffix=".yaml", dir=folder, delete=False
            ) as stream:
                temporary = Path(stream.name)
                os.chmod(temporary, 0o600)
                stream.write(body)
                stream.flush()
                os.fsync(stream.fileno())
            AppConfig.load(temporary)
            if path.exists():
                backup = path.with_suffix(".backup.yaml")
                with backup.open("wb") as stream:
                    stream.write(path.read_bytes())
                os.chmod(backup, 0o600)
            os.replace(temporary, path)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
    return path
