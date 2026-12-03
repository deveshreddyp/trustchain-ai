from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.schemas import SOURCE_TYPE_PRIORS, SourceType

DEFAULT_DOMAIN = "b2b_credit_underwriting"


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS sources (
    source_id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,
    alpha REAL NOT NULL,
    beta REAL NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    alpha REAL NOT NULL,
    beta REAL NOT NULL,
    reliability REAL NOT NULL,
    at_seq INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS calibration_state (
    domain TEXT PRIMARY KEY,
    temperature REAL NOT NULL,
    alpha_t REAL NOT NULL,
    q_hat REAL NOT NULL,
    cold_start INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS calibration_window (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL DEFAULT 'b2b_credit_underwriting',
    trace_id TEXT NOT NULL,
    z REAL NOT NULL,
    c REAL NOT NULL,
    y INTEGER NOT NULL,
    set_json TEXT NOT NULL,
    nonconformity REAL NOT NULL,
    scale REAL NOT NULL DEFAULT 1.0
);

CREATE TABLE IF NOT EXISTS metrics_history (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL DEFAULT 'b2b_credit_underwriting',
    ece REAL NOT NULL,
    brier REAL NOT NULL,
    coverage REAL NOT NULL,
    temperature REAL NOT NULL,
    alpha_t REAL NOT NULL,
    recorded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scoring_model (
    domain TEXT PRIMARY KEY,
    weights_json TEXT NOT NULL,
    feature_means_json TEXT NOT NULL
);
"""


class StateStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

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

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            cal_cols = {r["name"] for r in conn.execute("PRAGMA table_info(calibration_state)").fetchall()}
            if "domain" not in cal_cols:
                old_row = conn.execute("SELECT temperature, alpha_t, q_hat, cold_start FROM calibration_state LIMIT 1").fetchone()
                conn.execute("DROP TABLE calibration_state")
                conn.execute(
                    """
                    CREATE TABLE calibration_state (
                        domain TEXT PRIMARY KEY,
                        temperature REAL NOT NULL,
                        alpha_t REAL NOT NULL,
                        q_hat REAL NOT NULL,
                        cold_start INTEGER NOT NULL DEFAULT 1
                    )
                    """
                )
                if old_row is not None:
                    conn.execute(
                        "INSERT INTO calibration_state (domain, temperature, alpha_t, q_hat, cold_start) VALUES (?, ?, ?, ?, ?)",
                        (
                            DEFAULT_DOMAIN,
                            float(old_row["temperature"]),
                            float(old_row["alpha_t"]),
                            float(old_row["q_hat"]),
                            int(old_row["cold_start"]),
                        ),
                    )
            win_cols = {r["name"] for r in conn.execute("PRAGMA table_info(calibration_window)").fetchall()}
            if "scale" not in win_cols:
                conn.execute("ALTER TABLE calibration_window ADD COLUMN scale REAL NOT NULL DEFAULT 1.0")
            if "domain" not in win_cols:
                conn.execute(
                    f"ALTER TABLE calibration_window ADD COLUMN domain TEXT NOT NULL DEFAULT '{DEFAULT_DOMAIN}'"
                )
            met_cols = {r["name"] for r in conn.execute("PRAGMA table_info(metrics_history)").fetchall()}
            if "domain" not in met_cols:
                conn.execute(
                    f"ALTER TABLE metrics_history ADD COLUMN domain TEXT NOT NULL DEFAULT '{DEFAULT_DOMAIN}'"
                )
            cur = conn.execute(
                "SELECT COUNT(*) FROM calibration_state WHERE domain = ?", (DEFAULT_DOMAIN,)
            )
            if cur.fetchone()[0] == 0:
                conn.execute(
                    "INSERT INTO calibration_state (domain, temperature, alpha_t, q_hat, cold_start) VALUES (?, 1.0, 0.10, 0.50, 1)",
                    (DEFAULT_DOMAIN,),
                )

    def get_or_create_source(self, source_id: str, source_type: SourceType) -> tuple[float, float, float]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT alpha, beta FROM sources WHERE source_id = ?", (source_id,)
            ).fetchone()
            if row is not None:
                a, b = float(row["alpha"]), float(row["beta"])
                return a, b, a / (a + b)
            a, b = SOURCE_TYPE_PRIORS[source_type]
            now = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "INSERT INTO sources (source_id, source_type, alpha, beta, updated_at) VALUES (?, ?, ?, ?, ?)",
                (source_id, source_type.value, a, b, now),
            )
            conn.execute(
                "INSERT INTO source_history (source_id, alpha, beta, reliability, at_seq) VALUES (?, ?, ?, ?, 0)",
                (source_id, a, b, a / (a + b)),
            )
            return a, b, a / (a + b)

    def update_source_beta(self, source_id: str, accurate: bool, at_seq: int = 0) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT source_type, alpha, beta FROM sources WHERE source_id = ?",
                (source_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown source_id: {source_id}")
            a_old, b_old = float(row["alpha"]), float(row["beta"])
            a_new = a_old + 1.0 if accurate else a_old
            b_new = b_old if accurate else b_old + 2.0  # M12 asymmetric penalty
            now = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "UPDATE sources SET alpha = ?, beta = ?, updated_at = ? WHERE source_id = ?",
                (a_new, b_new, now, source_id),
            )
            rel_new = a_new / (a_new + b_new)
            conn.execute(
                "INSERT INTO source_history (source_id, alpha, beta, reliability, at_seq) VALUES (?, ?, ?, ?, ?)",
                (source_id, a_new, b_new, rel_new, at_seq),
            )
            return {
                "source_id": source_id,
                "alpha_old": a_old,
                "beta_old": b_old,
                "alpha_new": a_new,
                "beta_new": b_new,
                "reliability_old": a_old / (a_old + b_old),
                "reliability_new": rel_new,
                "accurate": accurate,
            }

    def list_sources(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM sources ORDER BY source_id").fetchall()
            out = []
            for r in rows:
                a, b = float(r["alpha"]), float(r["beta"])
                hist = conn.execute(
                    "SELECT at_seq, alpha, beta, reliability FROM source_history WHERE source_id = ? ORDER BY id",
                    (r["source_id"],),
                ).fetchall()
                out.append(
                    {
                        "source_id": r["source_id"],
                        "source_type": r["source_type"],
                        "alpha": a,
                        "beta": b,
                        "reliability": a / (a + b),
                        "updated_at": r["updated_at"],
                        "history": [dict(h) for h in hist],
                    }
                )
            return out

    def get_calibration_state(self, domain: str = DEFAULT_DOMAIN) -> dict[str, Any]:
        with self._connect() as conn:
            r = conn.execute("SELECT * FROM calibration_state WHERE domain = ?", (domain,)).fetchone()
            if r is None:
                conn.execute(
                    "INSERT INTO calibration_state (domain, temperature, alpha_t, q_hat, cold_start) VALUES (?, 1.0, 0.10, 0.50, 1)",
                    (domain,),
                )
                return {
                    "domain": domain,
                    "temperature": 1.0,
                    "alpha_t": 0.10,
                    "q_hat": 0.50,
                    "cold_start": True,
                }
            return {
                "domain": str(r["domain"]),
                "temperature": float(r["temperature"]),
                "alpha_t": float(r["alpha_t"]),
                "q_hat": float(r["q_hat"]),
                "cold_start": bool(r["cold_start"]),
            }

    def set_calibration_state(
        self,
        temperature: float,
        alpha_t: float,
        q_hat: float,
        cold_start: bool,
        domain: str = DEFAULT_DOMAIN,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO calibration_state (domain, temperature, alpha_t, q_hat, cold_start) VALUES (?, ?, ?, ?, ?)",
                (domain, float(temperature), float(alpha_t), float(q_hat), 1 if cold_start else 0),
            )

    def append_calibration_sample(
        self,
        trace_id: str,
        z: float,
        c: float,
        y: int,
        set_issued: list[str],
        nonconformity: float,
        scale: float = 1.0,
        domain: str = DEFAULT_DOMAIN,
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO calibration_window (domain, trace_id, z, c, y, set_json, nonconformity, scale) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (domain, trace_id, float(z), float(c), int(y), json.dumps(set_issued), float(nonconformity), float(scale)),
            )
            return int(cur.lastrowid)

    def get_calibration_window(self, limit: int = 200, domain: str = DEFAULT_DOMAIN) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM calibration_window WHERE domain = ? ORDER BY seq DESC LIMIT ?",
                (domain, limit),
            ).fetchall()
            res = []
            for r in reversed(rows):
                res.append(
                    {
                        "seq": int(r["seq"]),
                        "domain": str(r["domain"]),
                        "trace_id": r["trace_id"],
                        "z": float(r["z"]),
                        "c": float(r["c"]),
                        "y": int(r["y"]),
                        "set_issued": json.loads(r["set_json"]),
                        "nonconformity": float(r["nonconformity"]),
                        "scale": float(r["scale"]),
                    }
                )
            return res

    def append_metrics_snapshot(
        self,
        ece: float,
        brier: float,
        coverage: float,
        temperature: float,
        alpha_t: float,
        domain: str = DEFAULT_DOMAIN,
    ) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO metrics_history (domain, ece, brier, coverage, temperature, alpha_t, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (domain, float(ece), float(brier), float(coverage), float(temperature), float(alpha_t), now),
            )
            return int(cur.lastrowid)

    def get_metrics_history(self, domain: str = DEFAULT_DOMAIN) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM metrics_history WHERE domain = ? ORDER BY seq ASC", (domain,)
            ).fetchall()
            return [dict(r) for r in rows]

    def save_scoring_model(
        self, domain: str, b0: float, beta: dict[str, float], feature_means: dict[str, float]
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO scoring_model (domain, weights_json, feature_means_json) VALUES (?, ?, ?)",
                (domain, json.dumps({"b0": b0, "beta": beta}), json.dumps(feature_means)),
            )

    def load_scoring_model(self, domain: str) -> tuple[float, dict[str, float], dict[str, float]] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT weights_json, feature_means_json FROM scoring_model WHERE domain = ?",
                (domain,),
            ).fetchone()
            if row is None:
                return None
            w = json.loads(row["weights_json"])
            means = json.loads(row["feature_means_json"])
            return float(w["b0"]), {k: float(v) for k, v in w["beta"].items()}, {
                k: float(v) for k, v in means.items()
            }
