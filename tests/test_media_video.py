"""Verify sustained file evidence without opening a network connection."""

import time

import pytest

from media_test.models import CHUNK_BYTES, MIB, REPORT_SCHEMA
from media_test.report import safe_report, trusted_video_round


def sample(size=8 * MIB, elapsed=4.0):
    return {
        "status": "complete",
        "sha256": "a" * 64,
        "bytes": size,
        "elapsed_seconds": round(elapsed, 6),
        "ttfb_ms": 100.0,
        "mbps": round(size * 8 / elapsed / 1_000_000, 6),
        "stalls": 0,
        "short_sample": False,
    }


@pytest.mark.parametrize("size", [CHUNK_BYTES, 2 * CHUNK_BYTES, 8 * MIB])
@pytest.mark.parametrize("seconds", [2, 2.00000049, 2.00000051, 123.01122, 600])
def test_video_accepts_independent_timing_and_rate_rounding(size, seconds):
    assert trusted_video_round(sample(size, seconds))


@pytest.mark.parametrize(
    "patch",
    [
        {"bytes": 1, "mbps": 50_000, "elapsed_seconds": None},
        {"bytes": 8 * MIB + CHUNK_BYTES},
        {"bytes": True},
        {"elapsed_seconds": 1.999999},
        {"elapsed_seconds": 601},
        {"elapsed_seconds": float("inf")},
        {"ttfb_ms": float("nan")},
        {"ttfb_ms": -1},
        {"ttfb_ms": 4001},
        {"ttfb_ms": False},
        {"stalls": 16},
        {"stalls": -1},
        {"stalls": 1, "ttfb_ms": 3999},
        {"mbps": 30},
        {"mbps": float("nan")},
        {"mbps": False},
        {"mbps": 10**400},
        {"short_sample": True},
        {"short_sample": 0},
        {"short_sample": None},
        {"status": "cancelled"},
        {"sha256": "X" * 64},
    ],
)
def test_video_rejects_bad_evidence(patch):
    assert not trusted_video_round({**sample(), **patch})


def test_video_requires_complete_timing_even_when_rate_is_consistent():
    assert not trusted_video_round(sample(CHUNK_BYTES + 1))
    assert not trusted_video_round(sample(CHUNK_BYTES, 1.5))
    assert not trusted_video_round(None)
    for key in sample():
        incomplete = sample()
        del incomplete[key]
        assert not trusted_video_round(incomplete)


@pytest.mark.parametrize("bad", [{"short_sample": 0}, {"elapsed_seconds": None}, {"mbps": 100}])
def test_safe_report_keeps_legacy_download_and_marks_unverified_video_sample(bad):
    now = time.time()
    key = "a" * 64
    result = {
        "candidate_id": key,
        "network_profile": "wifi",
        "status": "complete",
        "completed_rounds": 2,
        "proof_expires_at": now + 60,
        "rounds": [sample(), {**sample(), **bad}],
    }
    doc = dict(
        schema_version=REPORT_SCHEMA,
        network_profile="wifi",
        status="complete",
        created_at=now,
        ranked_candidate_ids=[key],
        results=[result],
    )
    saved = safe_report(safe_report(doc))
    assert saved["ranked_candidate_ids"] == [key]
    rounds = saved["results"][0]["rounds"]
    assert [r["short_sample"] for r in rounds] == [False, True]
    assert not all(map(trusted_video_round, rounds))
