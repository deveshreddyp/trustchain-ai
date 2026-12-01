from __future__ import annotations

import os
from pathlib import Path

from app.config import settings
from app.sim.synthetic_history import bootstrap_domain_models
from app.storage.audit_ledger import AuditLedger
from app.storage.state_store import StateStore


def reset_demo(db_path: str | Path | None = None) -> None:
    target = Path(db_path or settings.DB_PATH)
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(target) + suffix)
        if p.exists():
            os.remove(p)

    store = StateStore(target)
    AuditLedger(target)
    models = bootstrap_domain_models(store, seed=settings.SEED)
    print(f"Reset complete: {target}")
    print(f"Bootstrapped scoring models: {list(models.keys())}")
    print(f"Initial calibration state: {store.get_calibration_state()}")


if __name__ == "__main__":
    reset_demo()
