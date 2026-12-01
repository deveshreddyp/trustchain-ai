from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.engine.canonical import canonical_bytes

GENESIS_HASH = "0" * 64

LEDGER_SCHEMA_SQL = """
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS ledger (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    record_type TEXT NOT NULL CHECK (record_type IN ('DECISION', 'OUTCOME')),
    trace_id TEXT NOT NULL,
    payload_canonical BLOB NOT NULL,
    record_sha256 TEXT NOT NULL UNIQUE,
    prev_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS one_outcome_per_trace
ON ledger(trace_id) WHERE record_type = 'OUTCOME';

CREATE TRIGGER IF NOT EXISTS ledger_no_update
BEFORE UPDATE ON ledger
BEGIN
    SELECT RAISE(ABORT, 'ledger is append-only: UPDATE forbidden');
END;

CREATE TRIGGER IF NOT EXISTS ledger_no_delete
BEFORE DELETE ON ledger
BEGIN
    SELECT RAISE(ABORT, 'ledger is append-only: DELETE forbidden');
END;

CREATE TABLE IF NOT EXISTS manifests (
    trace_id TEXT PRIMARY KEY,
    manifest_json TEXT NOT NULL
);
"""


class DuplicateOutcomeError(Exception):
    pass


class AuditLedger:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(LEDGER_SCHEMA_SQL)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def get_latest_hash(self) -> str:
        with self._connect() as conn:
            row = conn.execute("SELECT record_sha256 FROM ledger ORDER BY seq DESC LIMIT 1").fetchone()
            return str(row["record_sha256"]) if row else GENESIS_HASH

    def append_decision(
        self,
        trace_dict: dict[str, Any],
        manifest: dict[str, Any],
        trace_sha256: str,
        prev_sha256: str,
    ) -> int:
        now = datetime.now(timezone.utc).isoformat()
        payload = canonical_bytes(trace_dict)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO ledger (record_type, trace_id, payload_canonical, record_sha256, prev_sha256, created_at)
                VALUES ('DECISION', ?, ?, ?, ?, ?)
                """,
                (trace_dict["trace_id"], payload, trace_sha256, prev_sha256, now),
            )
            conn.execute(
                "INSERT INTO manifests (trace_id, manifest_json) VALUES (?, ?)",
                (trace_dict["trace_id"], json.dumps(manifest)),
            )
            return int(cur.lastrowid)

    def append_outcome(self, trace_id: str, outcome_dict: dict[str, Any]) -> tuple[int, str]:
        with self._connect() as conn:
            dec = conn.execute(
                "SELECT record_sha256 FROM ledger WHERE trace_id = ? AND record_type = 'DECISION'",
                (trace_id,),
            ).fetchone()
            if dec is None:
                raise KeyError(f"Decision trace not found: {trace_id}")
            decision_sha256 = str(dec["record_sha256"])

            existing = conn.execute(
                "SELECT 1 FROM ledger WHERE trace_id = ? AND record_type = 'OUTCOME'",
                (trace_id,),
            ).fetchone()
            if existing is not None:
                raise DuplicateOutcomeError(f"Outcome already recorded for trace_id={trace_id}")

            prev_row = conn.execute(
                "SELECT record_sha256 FROM ledger ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            prev_ledger_hash = str(prev_row["record_sha256"]) if prev_row else GENESIS_HASH

            # Hash outcome payload WITHOUT outcome_record_sha256 (self-referential)
            clean_outcome = {k: v for k, v in outcome_dict.items() if k != "outcome_record_sha256"}
            payload = canonical_bytes(clean_outcome)
            hash_input = f"{prev_ledger_hash}:{decision_sha256}:".encode("utf-8") + payload
            outcome_sha256 = hashlib.sha256(hash_input).hexdigest()

            now = datetime.now(timezone.utc).isoformat()
            cur = conn.execute(
                """
                INSERT INTO ledger (record_type, trace_id, payload_canonical, record_sha256, prev_sha256, created_at)
                VALUES ('OUTCOME', ?, ?, ?, ?, ?)
                """,
                (trace_id, payload, outcome_sha256, prev_ledger_hash, now),
            )
            return int(cur.lastrowid), outcome_sha256

    def get_decision_record(self, trace_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM ledger WHERE trace_id = ? AND record_type = 'DECISION'",
                (trace_id,),
            ).fetchone()
            if row is None:
                return None
            man = conn.execute(
                "SELECT manifest_json FROM manifests WHERE trace_id = ?", (trace_id,)
            ).fetchone()
            return {
                "seq": int(row["seq"]),
                "trace_id": row["trace_id"],
                "trace_dict": json.loads(bytes(row["payload_canonical"]).decode("utf-8")),
                "record_sha256": row["record_sha256"],
                "prev_sha256": row["prev_sha256"],
                "manifest": json.loads(man["manifest_json"]) if man else None,
            }

    def export_trace(self, trace_id: str) -> dict[str, Any] | None:
        rec = self.get_decision_record(trace_id)
        if rec is None:
            return None
        trace = dict(rec["trace_dict"])
        with self._connect() as conn:
            out_row = conn.execute(
                "SELECT payload_canonical, record_sha256 FROM ledger WHERE trace_id = ? AND record_type = 'OUTCOME' ORDER BY seq DESC LIMIT 1",
                (trace_id,),
            ).fetchone()
            if out_row is not None:
                outcome_obj = json.loads(bytes(out_row["payload_canonical"]).decode("utf-8"))
                outcome_obj["outcome_record_sha256"] = out_row["record_sha256"]
                trace["7_post_decision_outcome"] = outcome_obj
        return trace

    def verify_chain(self) -> dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM ledger ORDER BY seq ASC").fetchall()
            expected_prev = GENESIS_HASH
            for row in rows:
                if row["prev_sha256"] != expected_prev:
                    return {
                        "valid": False,
                        "first_broken_seq": int(row["seq"]),
                        "total_records": len(rows),
                    }
                expected_prev = str(row["record_sha256"])
            return {"valid": True, "first_broken_seq": None, "total_records": len(rows)}
