import json
from pathlib import Path

import pytest

from collector.collector import Collector
from config.loader import AppConfig
from main import transfer_pool
from scan import _resume_pointer, run_scan
from tester.runner import ParallelTester
from tests.proxy_fixtures import qualified_result
from utils.interruption import ScanInterrupted
from utils.models import Proxy


def interrupted_pool(config, monkeypatch):
    candidates = [Proxy("8.8.8.8", 443, "01" * 16), Proxy("1.1.1.1", 443, "02" * 16)]
    monkeypatch.setattr(Collector, "collect", lambda self: candidates)

    def interrupt(self, pool):
        raise ScanInterrupted([qualified_result(pool[0], 45)])

    monkeypatch.setattr(ParallelTester, "run", interrupt)
    result = run_scan(config, "mtproto")
    assert result.summary["interrupted"]
    return candidates


@pytest.fixture
def config(tmp_path):
    source = tmp_path / "config.yaml"
    source.write_text("sources: []\nscan:\n  strategy: single\n  network: wifi\n")
    return AppConfig.load(source)


def test_transfer_retests_entire_pool_without_importing_source_success(config, monkeypatch):
    pool = interrupted_pool(config, monkeypatch)
    pointer = _resume_pointer(config, "mtproto")
    saved = pointer.read_bytes()
    config.scan.network = "mobile"
    observed = []
    monkeypatch.setattr(Collector, "collect", lambda self: pytest.fail("fetched feeds on queue transfer"))

    def probe(self, proxies):
        assert not getattr(self, "initial_results", [])
        observed.extend(p.key() for p in proxies)
        return []

    monkeypatch.setattr(ParallelTester, "run", probe)
    assert transfer_pool(config, "wifi", mode="mtproto")
    assert observed == [p.key() for p in pool]
    snapshot = next(Path(config.output.folder).glob("**/mobile/mtproto/snapshot.json"))
    assert json.loads(snapshot.read_text())["rows"] == []
    assert pointer.read_bytes() == saved
    assert json.loads(_resume_pointer(config, "mtproto").read_text())["run_id"] != json.loads(saved)["run_id"]
    assert transfer_pool(config, "wifi", mode="mtproto")


def test_transfer_preserves_existing_interrupted_destination(config, monkeypatch):
    interrupted_pool(config, monkeypatch)
    with pytest.raises(ValueError, match="different destination"):
        transfer_pool(config, "wifi", mode="mtproto")
    config.scan.network = "mobile"
    interrupted_pool(config, monkeypatch)
    pointer = _resume_pointer(config, "mtproto")
    saved = pointer.read_bytes()
    with pytest.raises(ValueError, match="interrupted scan"):
        transfer_pool(config, "wifi", mode="mtproto")
    assert pointer.read_bytes() == saved
