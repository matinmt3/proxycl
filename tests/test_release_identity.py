"""Prevent the installer, dashboard or release gates silently targeting a different build."""

import json
from pathlib import Path

from version import __version__


def test_distributed_version_labels():
    root = Path(__file__).resolve().parents[1]

    def source(name):
        return (root / name).read_text(encoding="utf-8")

    assert f"$version = '{__version__}'" in source("install.ps1")
    assert f">{__version__}</span>" in source("dashboard/index.html")
    assert source("README.md").startswith("# REVMAMAD " + __version__ + "\n")
    assert json.loads(source("docs/RELEASE-GATES.json"))["version"] == __version__
    if (root / "BUILD.json").is_file():
        assert json.loads(source("BUILD.json"))["version"] == __version__
    if "-beta." in __version__:
        revision = __version__.split("-beta.")[1]
        assert "REVMAMAD_BRANCH-codex/telegram-v5-beta" + revision + "}" in source("install.sh")
        assert "Revmamad-v5-beta" + revision + "-win" in source("install.ps1")
