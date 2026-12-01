from __future__ import annotations

from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class SourceType(str, Enum):
    GOVERNMENT_API = "GOVERNMENT_API"
    AUDITED_REPORT = "AUDITED_REPORT"
    CREDIT_BUREAU = "CREDIT_BUREAU"
    EHR_SYSTEM = "EHR_SYSTEM"
    PAYMENT_LOG = "PAYMENT_LOG"
    UPLOADED_PDF = "UPLOADED_PDF"
    SELF_DECLARED = "SELF_DECLARED"


class Verdict(str, Enum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    MANUAL_REVIEW = "MANUAL_REVIEW"
    MANUAL_ESCROW_REVIEW = "MANUAL_ESCROW_REVIEW"
    ABSTAIN_MISSING_DATA = "ABSTAIN_MISSING_DATA"


class PolicyStatus(str, Enum):
    PASS = "PASS"
    SOFT_WARN = "SOFT_WARN"
    HARD_VETO = "HARD_VETO"


class ConflictSeverity(str, Enum):
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ResolutionStrategy(str, Enum):
    CONSERVATIVE_LOWER_BOUND = "CONSERVATIVE_LOWER_BOUND"
    HIGHER_RELIABILITY_WINS = "HIGHER_RELIABILITY_WINS"
    ESCALATE = "ESCALATE"


class OutcomeClass(str, Enum):
    TRUE_POSITIVE = "TRUE_POSITIVE"
    FALSE_POSITIVE = "FALSE_POSITIVE"
    TRUE_NEGATIVE = "TRUE_NEGATIVE"
    FALSE_NEGATIVE = "FALSE_NEGATIVE"


class ErrorMode(str, Enum):
    SOURCE_RELIABILITY_FAILURE = "SOURCE_RELIABILITY_FAILURE"
    REASONING_HOP_FALLACY = "REASONING_HOP_FALLACY"
    CONFLICT_MISRESOLUTION = "CONFLICT_MISRESOLUTION"
    POLICY_MISALIGNMENT = "POLICY_MISALIGNMENT"
    CORRECT_DECISION = "CORRECT_DECISION"
    SOURCE_DISCREPANCY_CAUGHT = "SOURCE_DISCREPANCY_CAUGHT"


class NodeType(str, Enum):
    SOURCE = "SOURCE"
    EVIDENCE = "EVIDENCE"
    REASONING = "REASONING"
    POLICY = "POLICY"
    DECISION = "DECISION"


class EdgeType(str, Enum):
    WAS_ATTRIBUTED_TO = "WAS_ATTRIBUTED_TO"
    USED = "USED"
    WAS_DERIVED_FROM = "WAS_DERIVED_FROM"
    CONFLICTS_WITH = "CONFLICTS_WITH"
    GATED_BY = "GATED_BY"
    INFORMED = "INFORMED"


# Initial Beta priors (M1)
SOURCE_TYPE_PRIORS: dict[SourceType, tuple[float, float]] = {
    SourceType.GOVERNMENT_API: (36.0, 2.0),
    SourceType.AUDITED_REPORT: (20.0, 3.0),
    SourceType.CREDIT_BUREAU: (18.0, 3.0),
    SourceType.EHR_SYSTEM: (20.0, 3.0),
    SourceType.PAYMENT_LOG: (15.0, 3.0),
    SourceType.UPLOADED_PDF: (12.0, 4.0),
    SourceType.SELF_DECLARED: (4.0, 4.0),
}


class SourceProvenance(BaseModel):
    source_id: str
    source_type: SourceType
    document_sha256: str
    locator: str
    alpha: float
    beta: float
    reliability_weight: float


class EvidenceClaim(BaseModel):
    evidence_id: str
    claim: str
    attribute_key: str | None = None
    scope: dict[str, str] = Field(default_factory=dict)
    extracted_value: float | str | None = None
    unit: str | None = None
    source_provenance: SourceProvenance
    extraction_backend: Literal["fixture", "gemini", "manual"] = "fixture"


class ReasoningHop(BaseModel):
    step_id: str
    operation: str
    formula_id: str
    input_nodes: list[str]
    output_features: dict[str, float | None] = Field(default_factory=dict)
    blocked_by_missing: list[str] = Field(default_factory=list)
    inference: str
    shap_contribution: float | None = None


class ConflictRecord(BaseModel):
    conflict_id: str
    node_a: str
    node_b: str
    attribute_key: str | None = None
    nli_contradiction_prob: float
    numeric_divergence_pct: float | None = None
    contradiction_score: float
    severity: ConflictSeverity
    resolution_strategy: ResolutionStrategy
    resolved_value: float | str | None = None


class MissingField(BaseModel):
    field_id: str
    description: str = ""
    criticality_weight: float
    mandatory: bool
    counterfactual_flip_probability: float
    optimistic_verdict: Verdict
    pessimistic_verdict: Verdict
    expected_confidence_if_resolved: float = 0.5
    remediation_text: str


class UncertaintyBlock(BaseModel):
    raw_logit: float
    temperature_T: float
    temperature_scaled_prob: float
    mean_source_reliability: float
    aleatoric_conflict: float
    epistemic_uncertainty: float
    calibrated_confidence: float
    conformal_prediction_set: list[Literal["APPROVE", "REJECT"]]
    alpha_t: float
    q_hat: float
    cold_start: bool = False
    missing_information: list[MissingField] = Field(default_factory=list)


class PolicyResult(BaseModel):
    policy_id: str
    rule: str
    severity: Literal["HARD_VETO", "SOFT_WARN"]
    status: PolicyStatus
    observed_values: dict[str, float | str | None] = Field(default_factory=dict)
    on_veto: Verdict | None = None
    description: str = ""


class DecisionBlock(BaseModel):
    verdict: Verdict
    autonomous_approval_blocked: bool
    reasons: list[str] = Field(default_factory=list)
    merkle_root: str = ""
    prev_trace_sha256: str = ""
    trace_sha256: str = ""


class WaterfallItem(BaseModel):
    node_id: str
    label: str = ""
    phi: float


class ErrorAttribution(BaseModel):
    primary_mode: ErrorMode
    attributed_node: str | None = None
    explanation: str = ""
    waterfall: list[WaterfallItem] = Field(default_factory=list)
    evidence_phi: dict[str, float] = Field(default_factory=dict)


class SourceUpdate(BaseModel):
    source_id: str
    alpha_old: float
    beta_old: float
    alpha_new: float
    beta_new: float
    reliability_old: float
    reliability_new: float
    accurate: bool


class CalibrationUpdate(BaseModel):
    T_old: float
    T_new: float
    alpha_old: float
    alpha_new: float
    q_hat_new: float
    source_updates: list[SourceUpdate] = Field(default_factory=list)


class OutcomeRecord(BaseModel):
    status: Literal["PENDING", "RECORDED"] = "PENDING"
    ground_truth_label: Literal[0, 1] | None = None
    actual_outcome: str | None = None
    outcome_class: OutcomeClass | None = None
    brier_score: float | None = None
    error_attribution: ErrorAttribution | None = None
    calibration_update: CalibrationUpdate | None = None
    outcome_record_sha256: str | None = None
    recorded_at_utc: str | None = None


DEFAULT_JSONLD_CONTEXT: dict[str, str] = {
    "prov": "http://www.w3.org/ns/prov#",
    "tc": "https://trustchain.ai/ns#",
}


class DecisionTrace(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    context: dict[str, str] = Field(
        default_factory=lambda: dict(DEFAULT_JSONLD_CONTEXT),
        alias="@context",
    )
    trace_id: str
    schema_version: str = "2.0.0-prov-dm"
    timestamp_utc: str
    domain_pack: str
    extraction_backend: str = "fixture"
    nli_backend: str = "heuristic"

    evidence_used: list[EvidenceClaim] = Field(
        default_factory=list, alias="1_evidence_used"
    )
    reasoning_path: list[ReasoningHop] = Field(
        default_factory=list, alias="2_reasoning_path"
    )
    uncertainty: UncertaintyBlock = Field(alias="3_uncertainty")
    conflicting_evidence: list[ConflictRecord] = Field(
        default_factory=list, alias="4_conflicting_evidence"
    )
    policy_constraints: list[PolicyResult] = Field(
        default_factory=list, alias="5_policy_constraints"
    )
    decision: DecisionBlock = Field(alias="6_decision")
    post_decision_outcome: OutcomeRecord = Field(
        default_factory=lambda: OutcomeRecord(status="PENDING"),
        alias="7_post_decision_outcome",
    )


# API Request/Response Schemas
class EvaluateRequest(BaseModel):
    domain_pack: str = "b2b_credit_underwriting"
    case_id: str | None = None
    documents: list[dict[str, Any]] | None = None
    inject_conflict: bool = False


class CounterfactualRequest(BaseModel):
    resolve_fields: dict[str, Literal["VERIFIED", "MISSING"]] = Field(default_factory=dict)
    exclude_evidence: list[str] = Field(default_factory=list)
    include_injection: bool = False


class OutcomeRequest(BaseModel):
    ground_truth_label: Literal[0, 1]
    actual_outcome: str
    verified_sources: dict[str, bool] | None = None
    verified_values: dict[str, float | str] | None = None


class VerifyRequest(BaseModel):
    trace_json: dict[str, Any]


class ReplayRequest(BaseModel):
    domain: str = "b2b_credit_underwriting"
    n: int = 50
