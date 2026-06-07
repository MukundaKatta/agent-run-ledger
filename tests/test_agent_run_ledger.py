"""Tests for agent-run-ledger."""

from __future__ import annotations

import json

import pytest

from agent_run_ledger import EventKind, LedgerEntry, RunLedger

# ---------------------------------------------------------------------------
# EventKind
# ---------------------------------------------------------------------------


def test_event_kind_values():
    assert EventKind.RUN_START.value == "run_start"
    assert EventKind.RUN_END.value == "run_end"
    assert EventKind.LLM_CALL.value == "llm_call"
    assert EventKind.LLM_RESPONSE.value == "llm_response"
    assert EventKind.TOOL_CALL.value == "tool_call"
    assert EventKind.TOOL_RESULT.value == "tool_result"
    assert EventKind.ERROR.value == "error"
    assert EventKind.NOTE.value == "note"


def test_event_kind_is_str():
    assert isinstance(EventKind.RUN_START, str)


# ---------------------------------------------------------------------------
# LedgerEntry
# ---------------------------------------------------------------------------


def test_entry_to_dict():
    e = LedgerEntry(
        entry_id=1,
        run_id="run-1",
        kind=EventKind.NOTE,
        timestamp=1000.0,
        data={"msg": "hello"},
    )
    d = e.to_dict()
    assert d["entry_id"] == 1
    assert d["run_id"] == "run-1"
    assert d["kind"] == "note"
    assert d["timestamp"] == 1000.0
    assert d["data"]["msg"] == "hello"


def test_entry_from_dict_roundtrip():
    e = LedgerEntry(
        entry_id=3,
        run_id="run-x",
        kind=EventKind.TOOL_CALL,
        timestamp=999.5,
        data={"tool": "search"},
    )
    e2 = LedgerEntry.from_dict(e.to_dict())
    assert e2.entry_id == 3
    assert e2.run_id == "run-x"
    assert e2.kind == EventKind.TOOL_CALL
    assert e2.timestamp == 999.5
    assert e2.data["tool"] == "search"


def test_entry_from_dict_no_data():
    d = {
        "entry_id": 1,
        "run_id": "r",
        "kind": "run_start",
        "timestamp": 0.0,
    }
    e = LedgerEntry.from_dict(d)
    assert e.data == {}


def test_entry_repr():
    e = LedgerEntry(entry_id=2, run_id="r1", kind=EventKind.ERROR, timestamp=0.0)
    r = repr(e)
    assert "2" in r
    assert "error" in r


# ---------------------------------------------------------------------------
# RunLedger — construction
# ---------------------------------------------------------------------------


def test_ledger_default_run_id():
    ledger = RunLedger()
    assert ledger.run_id == ""


def test_ledger_custom_run_id():
    ledger = RunLedger("my-run")
    assert ledger.run_id == "my-run"


def test_ledger_empty_on_creation():
    ledger = RunLedger()
    assert ledger.is_empty()
    assert len(ledger) == 0


# ---------------------------------------------------------------------------
# RunLedger — record
# ---------------------------------------------------------------------------


def test_record_returns_entry():
    ledger = RunLedger("r1")
    e = ledger.record(EventKind.RUN_START)
    assert isinstance(e, LedgerEntry)
    assert e.kind == EventKind.RUN_START
    assert e.run_id == "r1"


def test_record_increments_entry_id():
    ledger = RunLedger()
    e1 = ledger.record(EventKind.NOTE)
    e2 = ledger.record(EventKind.NOTE)
    e3 = ledger.record(EventKind.NOTE)
    assert e1.entry_id == 1
    assert e2.entry_id == 2
    assert e3.entry_id == 3


def test_record_stores_data():
    ledger = RunLedger()
    e = ledger.record(EventKind.TOOL_CALL, tool="search", args={"q": "test"})
    assert e.data["tool"] == "search"
    assert e.data["args"] == {"q": "test"}


def test_record_uses_clock():
    calls = [100.0, 200.0]
    idx = 0

    def fake_clock():
        nonlocal idx
        v = calls[min(idx, len(calls) - 1)]
        idx += 1
        return v

    ledger = RunLedger(clock=fake_clock)
    e1 = ledger.record(EventKind.NOTE)
    e2 = ledger.record(EventKind.NOTE)
    assert e1.timestamp == 100.0
    assert e2.timestamp == 200.0


def test_is_not_empty_after_record():
    ledger = RunLedger()
    ledger.record(EventKind.NOTE)
    assert not ledger.is_empty()


# ---------------------------------------------------------------------------
# RunLedger — entries / first / last / count
# ---------------------------------------------------------------------------


def test_entries_all():
    ledger = RunLedger()
    ledger.record(EventKind.RUN_START)
    ledger.record(EventKind.TOOL_CALL)
    ledger.record(EventKind.RUN_END)
    assert len(ledger.entries()) == 3


def test_entries_filter_by_kind():
    ledger = RunLedger()
    ledger.record(EventKind.NOTE)
    ledger.record(EventKind.TOOL_CALL)
    ledger.record(EventKind.NOTE)
    notes = ledger.entries(kind=EventKind.NOTE)
    assert len(notes) == 2
    assert all(e.kind == EventKind.NOTE for e in notes)


def test_entries_filter_no_match():
    ledger = RunLedger()
    ledger.record(EventKind.NOTE)
    assert ledger.entries(kind=EventKind.ERROR) == []


def test_last_returns_most_recent():
    ledger = RunLedger()
    ledger.record(EventKind.NOTE, msg="first")
    ledger.record(EventKind.NOTE, msg="second")
    last = ledger.last()
    assert last is not None
    assert last.data["msg"] == "second"


def test_last_empty_returns_none():
    ledger = RunLedger()
    assert ledger.last() is None


def test_last_with_kind_filter():
    ledger = RunLedger()
    ledger.record(EventKind.TOOL_CALL, tool="a")
    ledger.record(EventKind.NOTE, msg="note")
    ledger.record(EventKind.TOOL_CALL, tool="b")
    last_tool = ledger.last(kind=EventKind.TOOL_CALL)
    assert last_tool is not None
    assert last_tool.data["tool"] == "b"


def test_first_returns_earliest():
    ledger = RunLedger()
    ledger.record(EventKind.NOTE, msg="first")
    ledger.record(EventKind.NOTE, msg="second")
    first = ledger.first()
    assert first is not None
    assert first.data["msg"] == "first"


def test_first_empty_returns_none():
    ledger = RunLedger()
    assert ledger.first() is None


def test_count_all():
    ledger = RunLedger()
    for _ in range(5):
        ledger.record(EventKind.NOTE)
    assert ledger.count() == 5


def test_count_filtered():
    ledger = RunLedger()
    ledger.record(EventKind.ERROR)
    ledger.record(EventKind.NOTE)
    ledger.record(EventKind.ERROR)
    assert ledger.count(kind=EventKind.ERROR) == 2


def test_len():
    ledger = RunLedger()
    ledger.record(EventKind.NOTE)
    ledger.record(EventKind.NOTE)
    assert len(ledger) == 2


# ---------------------------------------------------------------------------
# RunLedger — summary
# ---------------------------------------------------------------------------


def test_summary_empty():
    ledger = RunLedger("r1")
    s = ledger.summary()
    assert s["run_id"] == "r1"
    assert s["total"] == 0
    assert s["started_at"] is None
    assert s["elapsed_s"] is None


def test_summary_counts():
    ledger = RunLedger()
    ledger.record(EventKind.RUN_START)
    ledger.record(EventKind.TOOL_CALL)
    ledger.record(EventKind.TOOL_CALL)
    ledger.record(EventKind.RUN_END)
    s = ledger.summary()
    assert s["total"] == 4
    assert s["counts"]["tool_call"] == 2
    assert s["counts"]["run_start"] == 1


def test_summary_has_elapsed():
    times = [1.0, 2.0, 3.0]
    idx = 0

    def fake_clock():
        nonlocal idx
        v = times[min(idx, len(times) - 1)]
        idx += 1
        return v

    ledger = RunLedger(clock=fake_clock)
    ledger.record(EventKind.RUN_START)
    ledger.record(EventKind.RUN_END)
    s = ledger.summary()
    assert s["started_at"] == 1.0
    assert s["ended_at"] == 2.0
    assert s["elapsed_s"] == pytest.approx(1.0)


def test_summary_elapsed_with_epoch_start():
    # A first timestamp of 0.0 is a valid time and must not be treated as
    # "missing": elapsed should still be computed.
    times = [0.0, 5.0]
    idx = 0

    def fake_clock():
        nonlocal idx
        v = times[min(idx, len(times) - 1)]
        idx += 1
        return v

    ledger = RunLedger(clock=fake_clock)
    ledger.record(EventKind.RUN_START)
    ledger.record(EventKind.RUN_END)
    s = ledger.summary()
    assert s["started_at"] == 0.0
    assert s["ended_at"] == 5.0
    assert s["elapsed_s"] == pytest.approx(5.0)


def test_summary_single_entry_zero_elapsed():
    ledger = RunLedger(clock=lambda: 42.0)
    ledger.record(EventKind.RUN_START)
    s = ledger.summary()
    assert s["started_at"] == 42.0
    assert s["ended_at"] == 42.0
    assert s["elapsed_s"] == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# RunLedger — serialisation
# ---------------------------------------------------------------------------


def test_to_jsonl_each_line_is_valid_json():
    ledger = RunLedger("r1")
    ledger.record(EventKind.RUN_START)
    ledger.record(EventKind.NOTE, msg="hello")
    lines = ledger.to_jsonl().splitlines()
    assert len(lines) == 2
    for line in lines:
        obj = json.loads(line)
        assert "entry_id" in obj
        assert "kind" in obj


def test_from_jsonl_roundtrip():
    ledger = RunLedger("run-42")
    ledger.record(EventKind.RUN_START)
    ledger.record(EventKind.TOOL_CALL, tool="fetch")
    ledger.record(EventKind.RUN_END, status="ok")

    jsonl = ledger.to_jsonl()
    ledger2 = RunLedger.from_jsonl(jsonl)
    assert len(ledger2) == 3
    assert ledger2.run_id == "run-42"
    assert ledger2.entries()[1].kind == EventKind.TOOL_CALL
    assert ledger2.entries()[2].data["status"] == "ok"


def test_from_jsonl_empty_string():
    ledger = RunLedger.from_jsonl("")
    assert ledger.is_empty()


def test_from_jsonl_skips_blank_lines():
    ledger = RunLedger("r")
    ledger.record(EventKind.NOTE, msg="x")
    raw = "\n" + ledger.to_jsonl() + "\n\n"
    ledger2 = RunLedger.from_jsonl(raw)
    assert len(ledger2) == 1


def test_to_list():
    ledger = RunLedger()
    ledger.record(EventKind.RUN_START)
    lst = ledger.to_list()
    assert isinstance(lst, list)
    assert lst[0]["kind"] == "run_start"


# ---------------------------------------------------------------------------
# RunLedger — repr
# ---------------------------------------------------------------------------


def test_repr():
    ledger = RunLedger("my-run")
    ledger.record(EventKind.NOTE)
    r = repr(ledger)
    assert "my-run" in r
    assert "RunLedger" in r
