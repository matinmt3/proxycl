import hashlib
import json
import time

import pytest

from media_test.models import REPORT_SCHEMA
from scan import mode_folder, run_scan
from tests.test_staged import candidates, config, install_probes, passing_sample
from utils import quick_choice as choice
from utils.models import TestSample


@pytest.fixture
def saved(tmp_path, monkeypatch):
    cfg = config()
    cfg._user_data_dir = tmp_path / "personal"
    cfg.output.folder = str(tmp_path / "output")
    cfg.scan.network = "wifi"
    cfg.scan.prefilter = cfg.scan.source_health_enabled = False
    cfg.scan.finalists = 4
    cfg._favourite_proxies = candidates(4)
    install_probes(monkeypatch)
    run_scan(cfg, "mtproto")
    return cfg


def ids(cfg):
    return [hashlib.sha256(p.key().encode()).hexdigest() for p in cfg._favourite_proxies]


def test_quick_fresh_fallbacks_without_overwriting_scan(saved, monkeypatch):
    snapshot = mode_folder(saved, "mtproto") / "snapshot.json"
    original = snapshot.read_bytes()
    calls = []

    async def check(proxy, **options):
        calls.append(proxy.server)
        if proxy.server == "proxy0.example":
            return TestSample(False)
        return passing_sample(options["dc_id"], options["ping_count"])

    install_probes(monkeypatch, strict=check)
    result = choice.quick_choice(saved)
    assert result["status"] == "ready"
    assert result["run_id"] != json.loads(original)["summary"]["run_id"]
    assert {row["candidate_id"] for row in result["choices"]} == set(ids(saved)[1:3])
    assert all(row["link"] == row["proof"]["tg_link"] for row in result["choices"])
    assert snapshot.read_bytes() == original
    rounds = [calls[n : n + 3] for n in range(0, 9, 3)]
    assert len(set(rounds[0])) == 3
    assert rounds[1] == rounds[0][1:] + rounds[0][:1]
    assert rounds[2] == rounds[1][1:] + rounds[1][:1]


def test_compare_only_selected_and_no_open_links(saved, monkeypatch):
    selected = [ids(saved)[3], ids(saved)[1]]
    result = choice.compare_choices(saved, candidate_ids=selected)
    assert {r["candidate_id"] for r in result["choices"]} == set(selected)
    assert all("link" not in r and "proof" not in r for r in result["choices"])
    with pytest.raises(ValueError):
        choice.compare_choices(saved, candidate_ids=selected * 2)
    saved.scan.network = "mobile"
    monkeypatch.setattr(choice, "run_scan", lambda *a, **k: pytest.fail("cross-network recheck"))
    assert choice.quick_choice(saved)["choices"] == []


def test_download_requires_two_matching_rounds_and_unexpired_media(saved):
    assert choice.quick_choice(saved, goal="download")["status"] == "no_fresh_media"
    now = time.time()
    members = ids(saved)
    rows = []
    for i, member in enumerate(members):
        transfer = {
            "status": "complete",
            "bytes": 1024,
            "ttfb_ms": 25,
            "stalls": 0,
            "short_sample": True,
            "mbps": i + 1,
            "sha256": "a" * 64,
        }
        rows.append(
            {
                "candidate_id": member,
                "network_profile": "wifi",
                "status": "complete",
                "proof_expires_at": now + 60 if i != 3 else now - 1,
                "completed_rounds": 2,
                "rounds": [transfer, {**transfer, "sha256": "f" * 64 if i == 2 else "a" * 64}],
            }
        )
    report = {
        "schema_version": REPORT_SCHEMA,
        "network_profile": "wifi",
        "created_at": now,
        "status": "complete",
        "results": rows,
        "ranked_candidate_ids": members,
    }
    (mode_folder(saved, "mtproto") / "media-report.json").write_text(json.dumps(report))
    result = choice.compare_choices(saved, goal="download")
    assert [r["candidate_id"] for r in result["choices"]] == [members[1], members[0]]
    assert all(r["expires_at"] <= now + 60 and r["short_sample"] for r in result["choices"])


@pytest.mark.parametrize("field,value", [("provisional", True), ("network", "other")])
def test_saved_context_is_required_before_network_io(saved, monkeypatch, field, value):
    path = mode_folder(saved, "mtproto") / "snapshot.json"
    doc = json.loads(path.read_bytes())
    doc["summary"][field] = value
    path.write_text(json.dumps(doc))
    monkeypatch.setattr(choice, "run_scan", lambda *a, **k: pytest.fail("unqualified inputs"))
    assert not choice.quick_choice(saved)["choices"]


def test_expiry_enforced_even_after_recheck(saved, monkeypatch):
    result = choice.quick_choice(saved)
    assert result["choices"]
    now = max(r["expires_at"] for r in result["choices"])
    monkeypatch.setattr(choice.time, "time", lambda: now)
    assert choice.live_choice(result)["status"] == "expired"
    assert not choice.print_choice(result, open_first=True)
