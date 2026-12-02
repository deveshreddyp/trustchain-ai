from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from optimum.onnxruntime import ORTModelForSequenceClassification  # type: ignore
from transformers import AutoTokenizer  # type: ignore

from app.config import settings


def download_and_export() -> Path:
    out_dir = Path(settings.MODELS_DIR) / "deberta-v3-onnx"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Downloading & exporting {settings.NLI_MODEL_ID} to {out_dir} ...")
    tokenizer = AutoTokenizer.from_pretrained(settings.NLI_MODEL_ID)
    model = ORTModelForSequenceClassification.from_pretrained(
        settings.NLI_MODEL_ID,
        export=True,
    )
    tokenizer.save_pretrained(out_dir)
    model.save_pretrained(out_dir)
    print(f"Saved ONNX NLI model to {out_dir}")
    return out_dir


if __name__ == "__main__":
    download_and_export()
