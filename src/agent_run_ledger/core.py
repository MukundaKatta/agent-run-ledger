"""Append-only event ledger for agent runs with JSONL serialization.

:class:`RunLedger` records a stream of typed :class:`LedgerEntry` events for
a single agent run.  Entries are immutable once appended; the ledger can be
serialised to JSONL and reloaded without loss.

Example::

    from agent_run_ledger import RunLedger, EventKind

    ledger = RunLedger(run_id="run-001")
    ledger.record(EventKind.RUN_START)
    ledger.record(EventKind.LLM_CALL, model="claude-opus-4-5", input_tokens=120)
    ledger.record(EventKind.TOOL_CALL, tool="search", args={"q": "weather"})
    ledger.record(EventKind.TOOL_RESULT, tool="search", ok=True)
    ledger.record(EventKind.RUN_END, status="completed")

    print(ledger.summary())
    # {"total": 5, "run_id": "run-001", "counts": {...}}

    jsonl = ledger.to_jsonl()
    ledger2 = RunLedger.from_jsonl(jsonl)
    assert len(ledger2.entries()) == 5
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EventKind(str, Enum):
    """Type of a ledger event."""

    RUN_START = "run_start"
    RUN_END = "run_end"
    LLM_CALL = "llm_call"
    LLM_RESPONSE = "llm_response"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    ERROR = "error"
    NOTE = "note"


@dataclass
class LedgerEntry:
    """An immutable event record in a :class:`RunLedger`.

    Attributes:
        entry_id:  Sequential integer identifier (1-based).
        run_id:    Identifier of the owning run.
        kind:      :class:`EventKind` of this event.
        timestamp: Unix timestamp (seconds) when the entry was recorded.
        data:      Arbitrary key/value payload.
    """

    entry_id: int
    run_id: str
    kind: EventKind
    timestamp: float
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict."""
        return {
            "entry_id": self.entry_id,
            "run_id": self.run_id,
            "kind": self.kind.value,
            "timestamp": self.timestamp,
            "data": self.data,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> LedgerEntry:
        """Reconstruct from a :meth:`to_dict` payload."""
        return cls(
            entry_id=d["entry_id"],
            run_id=d["run_id"],
            kind=EventKind(d["kind"]),
            timestamp=d["timestamp"],
            data=d.get("data", {}),
        )

    def __repr__(self) -> str:
        return (
            f"LedgerEntry(id={self.entry_id},"
            f" kind={self.kind.value!r},"
            f" run={self.run_id!r})"
        )


class RunLedger:
    """Append-only event ledger for a single agent run.

    Args:
        run_id: Identifier for this run (defaults to empty string).
        clock:  Optional callable returning current time in seconds.
                Defaults to :func:`time.time`.
    """

    def __init__(self, run_id: str = "", *, clock: Any = None) -> None:
        self._run_id = run_id
        self._clock = clock if clock is not None else time.time
        self._entries: list[LedgerEntry] = []

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------

    def record(self, kind: EventKind, **data: Any) -> LedgerEntry:
        """Append an event to the ledger and return the new entry.

        Args:
            kind:   :class:`EventKind` of the event.
            **data: Arbitrary key/value payload stored in the entry.
        """
        entry = LedgerEntry(
            entry_id=len(self._entries) + 1,
            run_id=self._run_id,
            kind=kind,
            timestamp=self._clock(),
            data=dict(data),
        )
        self._entries.append(entry)
        return entry

    # ------------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------------

    @property
    def run_id(self) -> str:
        """The run identifier."""
        return self._run_id

    def entries(self, *, kind: EventKind | None = None) -> list[LedgerEntry]:
        """Return all entries, optionally filtered by *kind*."""
        if kind is None:
            return list(self._entries)
        return [e for e in self._entries if e.kind == kind]

    def last(self, *, kind: EventKind | None = None) -> LedgerEntry | None:
        """Return the most recent entry, optionally filtered by *kind*."""
        es = self.entries(kind=kind)
        return es[-1] if es else None

    def first(self, *, kind: EventKind | None = None) -> LedgerEntry | None:
        """Return the earliest entry, optionally filtered by *kind*."""
        es = self.entries(kind=kind)
        return es[0] if es else None

    def count(self, *, kind: EventKind | None = None) -> int:
        """Return the number of entries, optionally filtered by *kind*."""
        return len(self.entries(kind=kind))

    def is_empty(self) -> bool:
        """``True`` when no events have been recorded."""
        return len(self._entries) == 0

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        """Return a JSON-serialisable summary."""
        counts = {k.value: 0 for k in EventKind}
        for entry in self._entries:
            counts[entry.kind.value] += 1

        start_ts: float | None = None
        end_ts: float | None = None
        if self._entries:
            start_ts = self._entries[0].timestamp
            end_ts = self._entries[-1].timestamp

        elapsed = (
            (end_ts - start_ts)
            if (start_ts is not None and end_ts is not None)
            else None
        )

        return {
            "run_id": self._run_id,
            "total": len(self._entries),
            "counts": counts,
            "started_at": start_ts,
            "ended_at": end_ts,
            "elapsed_s": elapsed,
        }

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_jsonl(self) -> str:
        """Serialise all entries as a JSONL string (one JSON object per line)."""
        lines = [json.dumps(e.to_dict()) for e in self._entries]
        return "\n".join(lines)

    @classmethod
    def from_jsonl(cls, text: str, *, clock: Any = None) -> RunLedger:
        """Reconstruct a ledger from a JSONL string produced by :meth:`to_jsonl`.

        The *run_id* is taken from the first entry; later entries may have
        different run_ids (stored faithfully but ``ledger.run_id`` reflects
        the first).
        """
        entries: list[LedgerEntry] = []
        run_id = ""
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            entry = LedgerEntry.from_dict(d)
            entries.append(entry)
            if not run_id:
                run_id = entry.run_id

        ledger = cls(run_id=run_id, clock=clock)
        ledger._entries = entries
        return ledger

    def to_list(self) -> list[dict[str, Any]]:
        """Return all entries as a list of dicts."""
        return [e.to_dict() for e in self._entries]

    # ------------------------------------------------------------------
    # Dunder
    # ------------------------------------------------------------------

    def __len__(self) -> int:
        return len(self._entries)

    def __repr__(self) -> str:
        n = len(self._entries)
        return f"RunLedger(run_id={self._run_id!r}, entries={n})"
