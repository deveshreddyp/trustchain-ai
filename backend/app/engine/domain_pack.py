from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal
from pydantic import BaseModel, Field

from app.schemas import ResolutionStrategy, Verdict

try:
    import yaml as _yaml
    _HAS_YAML = True
except ImportError:
    _yaml = None
    _HAS_YAML = False


class ImputationSpec(BaseModel):
    dist: Literal["uniform", "normal", "categorical"]
    low: float | None = None
    high: float | None = None
    mean: float | None = None
    std: float | None = None
    values: list[Any] | None = None
    probs: list[float] | None = None
    adds_to_attribute: str | None = None


class RequiredSlotSpec(BaseModel):
    field_id: str
    description: str = ""
    criticality: float
    mandatory: bool = False
    remediation_text: str
    imputation: ImputationSpec


class AttributeSpec(BaseModel):
    attribute_key: str
    unit: str | None = None
    tau_attr: float = 20.0
    type: Literal["numeric", "categorical"] = "numeric"
    resolution: ResolutionStrategy = ResolutionStrategy.HIGHER_RELIABILITY_WINS
    reconciles_with: str | None = None


class ReasoningHopSpec(BaseModel):
    operation: str
    formula_id: str
    inputs: list[str]
    output_feature: str
    description: str = ""


class PolicySpec(BaseModel):
    policy_id: str
    rule: str
    severity: Literal["HARD_VETO", "SOFT_WARN"]
    on_veto: Verdict | None = None
    description: str = ""


class DomainPack(BaseModel):
    id: str
    display_name: str
    fixture_dir: str
    verdict_labels: list[Verdict] = Field(
        default_factory=lambda: [
            Verdict.APPROVE,
            Verdict.REJECT,
            Verdict.MANUAL_REVIEW,
            Verdict.MANUAL_ESCROW_REVIEW,
            Verdict.ABSTAIN_MISSING_DATA,
        ]
    )
    theta_approve: float = 0.65
    attributes: list[AttributeSpec]
    required_slots: list[RequiredSlotSpec] = Field(default_factory=list)
    features: list[str]
    reasoning_hops: list[ReasoningHopSpec]
    policies: list[PolicySpec]

    def get_attribute(self, key: str) -> AttributeSpec | None:
        for a in self.attributes:
            if a.attribute_key == key:
                return a
        return None

    def reconciliation_key(self, attr_key: str | None) -> str | None:
        """Map linked attributes (e.g. credit_inflows_inr -> quarterly_turnover_inr) to a shared key."""
        if not attr_key:
            return None
        for a in self.attributes:
            if a.attribute_key == attr_key:
                return a.attribute_key
            if a.reconciles_with == attr_key:
                return a.attribute_key
        return attr_key


def _load_yaml_file(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    if _HAS_YAML and _yaml is not None:
        return _yaml.safe_load(raw)
    # Valid JSON is valid YAML 1.2; our YAML files are formatted cleanly and also parseable
    return json.loads(raw)


def load_domain_pack(pack_id_or_path: str | Path, packs_dir: str | Path | None = None) -> DomainPack:
    p = Path(pack_id_or_path)
    if p.exists() and p.is_file():
        data = _load_yaml_file(p)
        return DomainPack.model_validate(data)

    base = Path(packs_dir) if packs_dir else Path(__file__).resolve().parents[2] / "domain_packs"
    for candidate in base.glob("*.yaml"):
        data = _load_yaml_file(candidate)
        if data.get("id") == str(pack_id_or_path) or candidate.stem == str(pack_id_or_path):
            return DomainPack.model_validate(data)
    raise FileNotFoundError(f"Domain pack not found: {pack_id_or_path} in {base}")


def list_domain_packs(packs_dir: str | Path | None = None) -> list[DomainPack]:
    base = Path(packs_dir) if packs_dir else Path(__file__).resolve().parents[2] / "domain_packs"
    packs = []
    for candidate in sorted(base.glob("*.yaml")):
        packs.append(DomainPack.model_validate(_load_yaml_file(candidate)))
    return packs
