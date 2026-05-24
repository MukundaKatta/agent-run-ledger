# agent-run-ledger

Append-only event ledger for agent runs with JSONL serialization. Zero dependencies.

## Install

```bash
pip install agent-run-ledger
```

## Quick start

```python
from agent_run_ledger import RunLedger, EventKind

ledger = RunLedger(run_id="run-001")
ledger.record(EventKind.RUN_START)
ledger.record(EventKind.LLM_CALL, model="claude-opus-4-5", input_tokens=120)
ledger.record(EventKind.TOOL_CALL, tool="search", args={"q": "weather"})
ledger.record(EventKind.TOOL_RESULT, tool="search", ok=True)
ledger.record(EventKind.RUN_END, status="completed")

print(ledger.summary())
# {"run_id": "run-001", "total": 5, "counts": {...}, ...}

# Save to disk
with open("run.jsonl", "w") as f:
    f.write(ledger.to_jsonl())

# Reload
from agent_run_ledger import RunLedger
ledger2 = RunLedger.from_jsonl(open("run.jsonl").read())
```

## Event kinds

| Kind | Description |
|---|---|
| `RUN_START` | Agent run started |
| `RUN_END` | Agent run ended |
| `LLM_CALL` | An LLM request was sent |
| `LLM_RESPONSE` | An LLM response was received |
| `TOOL_CALL` | A tool was invoked |
| `TOOL_RESULT` | A tool returned a result |
| `ERROR` | An error occurred |
| `NOTE` | Free-form annotation |

## API

### `RunLedger`

| Method | Description |
|---|---|
| `record(kind, **data)` | Append an event; returns the `LedgerEntry` |
| `entries(kind=None)` | All entries, optionally filtered by kind |
| `first(kind=None)` | Earliest entry, or `None` |
| `last(kind=None)` | Most recent entry, or `None` |
| `count(kind=None)` | Entry count, optionally filtered |
| `is_empty()` | `True` when no events recorded |
| `summary()` | Dict with totals, per-kind counts, timestamps |
| `to_jsonl()` | Serialise to JSONL string |
| `from_jsonl(text)` | Reconstruct from JSONL string |
| `to_list()` | All entries as list of dicts |

## License

MIT
