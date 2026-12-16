"""Tests for timestamp parsing in the expiry guard and signal aggregator.

Run with: python -m pytest test_timestamps.py
"""
import json
from datetime import datetime, timedelta, timezone

import risk_manager
import signal_aggregator
from timeutil import parse_utc


def _iso(dt):
    return dt.isoformat()


def test_parse_utc_handles_z_offsets_naive_and_epoch():
    base = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    assert parse_utc("2026-12-16T12:00:00Z") == base
    assert parse_utc("2026-12-16T07:00:00-05:00") == base
    assert parse_utc("2026-12-16T12:00:00") == base
    assert parse_utc(base.timestamp()) == base
    assert parse_utc(str(int(base.timestamp() * 1000))) == base
    assert parse_utc("not a date") is None
    assert parse_utc("") is None
    assert parse_utc(None) is None


def test_expiry_guard_reads_non_utc_offsets():
    rm = risk_manager.RiskManager(expiry_buffer_seconds=75)
    soon = datetime.now(timezone(timedelta(hours=-5))) + timedelta(seconds=30)
    result = rm.check_expiry(_iso(soon))
    assert result["safe"] is False
    assert 0 < result["seconds_remaining"] <= 30


def test_expiry_guard_fails_closed_on_unreadable_date():
    rm = risk_manager.RiskManager()
    result = rm.check_expiry("tomorrow-ish")
    assert result["safe"] is False
    assert result["seconds_remaining"] is None


def test_expiry_guard_passes_far_dates():
    rm = risk_manager.RiskManager(expiry_buffer_seconds=75)
    later = datetime.now(timezone.utc) + timedelta(hours=2)
    assert rm.check_expiry(_iso(later).replace("+00:00", "Z"))["safe"] is True


def test_signal_reader_keeps_fresh_and_drops_stale_or_unreadable(tmp_path):
    now = datetime.now(timezone.utc)
    lines = [
        {"id": "fresh-offset", "timestamp": _iso((now - timedelta(minutes=5)).astimezone(timezone(timedelta(hours=5, minutes=30))))},
        {"id": "fresh-epoch", "ts": (now - timedelta(minutes=5)).timestamp()},
        {"id": "stale", "timestamp": _iso(now - timedelta(hours=3))},
        {"id": "unreadable", "timestamp": "yesterday"},
        {"id": "no-time"},
    ]
    path = tmp_path / "decisions.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    ids = [e["id"] for e in signal_aggregator._read_jsonl(str(path), max_age_seconds=3600)]
    assert ids == ["fresh-offset", "fresh-epoch", "no-time"]
