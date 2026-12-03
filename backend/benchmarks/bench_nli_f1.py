from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.conflict_nli import NLIScorer, compute_divergence


def run_benchmark(backend: str = "heuristic") -> dict[str, float]:
    scorer = NLIScorer(requested_backend=backend)
    path = Path(__file__).resolve().parent / "nli_pairs.jsonl"
    tp = fp = tn = fn = 0
    failures = []

    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        y = int(row["label"])
        if not row.get("same_scope", True):
            pred = 0
            c_ij = 0.0
        else:
            d_ij, n_ij = compute_divergence(row["val_a"], row["val_b"], row["type"], row["tau"])
            p_nli = scorer.score_pair(row["claim_a"], row["claim_b"])
            if row["type"] == "numeric" and d_ij is not None and d_ij <= row["tau"]:
                c_ij = n_ij
            else:
                c_ij = max(p_nli, n_ij)
            pred = 1 if c_ij > 0.60 else 0

        if pred == 1 and y == 1:
            tp += 1
        elif pred == 1 and y == 0:
            fp += 1
            failures.append((row["id"], "FP", c_ij))
        elif pred == 0 and y == 0:
            tn += 1
        else:
            fn += 1
            failures.append((row["id"], "FN", c_ij))

    prec = tp / max(tp + fp, 1)
    rec = tp / max(tp + fn, 1)
    f1 = 2 * prec * rec / max(prec + rec, 1e-9)
    print(f"Backend={scorer.backend} | TP={tp} FP={fp} TN={tn} FN={fn}")
    print(f"Precision={prec:.4f} | Recall={rec:.4f} | F1={f1:.4f}")
    if failures:
        print("Failure cases:", failures[:10])
    return {"backend": scorer.backend, "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4)}


if __name__ == "__main__":
    run_benchmark("auto")
