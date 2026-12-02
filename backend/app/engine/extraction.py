from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.config import settings
from app.engine.domain_pack import DomainPack
from app.schemas import EvidenceClaim, SourceProvenance, SourceType
from app.storage.state_store import StateStore


class _ExtractedClaimPayload(BaseModel):
    claim: str
    attribute_key: str | None = None
    scope: dict[str, str] = Field(default_factory=dict)
    extracted_value: float | str | None = None
    unit: str | None = None
    source_id: str
    source_type: SourceType = SourceType.SELF_DECLARED
    locator: str = "inline#0"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_case_manifest(pack: DomainPack, fixtures_dir: str | Path | None = None) -> tuple[dict[str, Any], Path]:
    base = Path(fixtures_dir) if fixtures_dir else Path(settings.FIXTURES_DIR)
    case_dir = base / pack.fixture_dir
    manifest_path = case_dir / "case_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Case manifest not found: {manifest_path}")
    return json.loads(manifest_path.read_text(encoding="utf-8")), case_dir


def load_conflict_injection_claim(
    pack: DomainPack,
    state_store: StateStore,
    next_index: int,
    fixtures_dir: str | Path | None = None,
) -> EvidenceClaim:
    base = Path(fixtures_dir) if fixtures_dir else Path(settings.FIXTURES_DIR)
    inj_dir = base / "conflict_injection"
    inj_path = inj_dir / f"{pack.id}.json"
    data = json.loads(inj_path.read_text(encoding="utf-8"))
    c = data["claim"]
    doc_path = inj_dir / c["document_file"]
    doc_hash = sha256_file(doc_path)
    src_type = SourceType(c["source_type"])
    alpha, beta, rel = state_store.get_or_create_source(c["source_id"], src_type)
    return EvidenceClaim(
        evidence_id=f"ev_{next_index:03d}",
        claim=c["claim"],
        attribute_key=c.get("attribute_key"),
        scope=c.get("scope", {}),
        extracted_value=c.get("extracted_value"),
        unit=c.get("unit"),
        source_provenance=SourceProvenance(
            source_id=c["source_id"],
            source_type=src_type,
            document_sha256=doc_hash,
            locator=c["locator"],
            alpha=alpha,
            beta=beta,
            reliability_weight=round(rel, 6),
        ),
        extraction_backend="fixture",
    )


def _try_gemini_extract(documents: list[dict[str, Any]], pack: DomainPack) -> list[dict[str, Any]] | None:
    """Optional online Gemini extraction (only when OFFLINE_MODE=false and GEMINI_API_KEY set)."""
    if settings.OFFLINE_MODE or not settings.GEMINI_API_KEY:
        return None
    try:
        from google import genai  # type: ignore

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
    except Exception:
        return None

    attr_keys = [a.attribute_key for a in pack.attributes]
    prompt = (
        f"Extract structured evidence claims for domain {pack.id}. "
        f"Allowed attribute_key values: {attr_keys}. "
        f"Return strictly a JSON array of objects with keys: "
        f"claim, attribute_key, scope, extracted_value, unit, source_id, source_type, locator. "
        f"Documents: {json.dumps(documents)}"
    )
    for _ in range(2):  # try once, retry once on API/JSON/Pydantic validation failure
        try:
            resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            text = (resp.text or "").strip()
            if text.startswith("```"):
                text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
            parsed = json.loads(text)
            if not isinstance(parsed, list) or not parsed:
                continue
            validated: list[dict[str, Any]] = []
            for item in parsed:
                obj = _ExtractedClaimPayload.model_validate(item)
                dumped = obj.model_dump()
                dumped["source_type"] = obj.source_type.value
                validated.append(dumped)
            return validated
        except Exception:
            continue
    return None


def extract_evidence(
    pack: DomainPack,
    state_store: StateStore,
    documents: list[dict[str, Any]] | None = None,
    inject_conflict: bool = False,
    resolve_fields: dict[str, str] | None = None,
    fixtures_dir: str | Path | None = None,
) -> tuple[list[EvidenceClaim], list[str], str]:
    """
    Extract EvidenceClaim list, missing_slot_ids, and extraction_backend.
    Defaults to OFFLINE fixture extraction with real SHA-256 over raw fixture bytes.
    """
    manifest, case_dir = load_case_manifest(pack, fixtures_dir)
    missing_slots = list(manifest.get("missing_slots", []))
    backend = "fixture"
    raw_claims: list[dict[str, Any]] = []

    if documents:
        # Check if user passed pre-structured manual claims or raw docs for Gemini
        if all("claim" in d and "source_id" in d for d in documents):
            validated_manual: list[dict[str, Any]] = []
            for d in documents:
                obj = _ExtractedClaimPayload.model_validate(d)
                dumped = obj.model_dump()
                dumped["source_type"] = obj.source_type.value
                if "document_file" in d:
                    dumped["document_file"] = d["document_file"]
                validated_manual.append(dumped)
            raw_claims = validated_manual
            backend = "manual"
        else:
            gem = _try_gemini_extract(documents, pack)
            if gem is not None:
                raw_claims = gem
                backend = "gemini"
            else:
                raw_claims = list(manifest["claims"])
                backend = "fixture"
    else:
        raw_claims = list(manifest["claims"])
        backend = "fixture"

    claims: list[EvidenceClaim] = []
    for idx, c in enumerate(raw_claims, start=1):
        doc_file = c.get("document_file")
        if doc_file and (case_dir / doc_file).exists():
            doc_path = case_dir / doc_file
            doc_hash = sha256_file(doc_path)
        else:
            raw_bytes = json.dumps(c, sort_keys=True).encode("utf-8")
            doc_hash = sha256_bytes(raw_bytes)

        src_type = SourceType(c["source_type"])
        alpha, beta, rel = state_store.get_or_create_source(c["source_id"], src_type)
        claims.append(
            EvidenceClaim(
                evidence_id=f"ev_{idx:03d}",
                claim=c["claim"],
                attribute_key=c.get("attribute_key"),
                scope=c.get("scope", {}),
                extracted_value=c.get("extracted_value"),
                unit=c.get("unit"),
                source_provenance=SourceProvenance(
                    source_id=c["source_id"],
                    source_type=src_type,
                    document_sha256=doc_hash,
                    locator=c.get("locator", "inline#0"),
                    alpha=alpha,
                    beta=beta,
                    reliability_weight=round(rel, 6),
                ),
                extraction_backend=backend,  # type: ignore[arg-type]
            )
        )

    # Apply What-If verified slot fixtures if requested
    verified_fixtures = manifest.get("verified_slot_fixtures", {})
    if resolve_fields:
        for field_id, status in resolve_fields.items():
            if status == "VERIFIED" and field_id in missing_slots:
                missing_slots.remove(field_id)
                vf = verified_fixtures.get(field_id)
                if vf:
                    mode = vf.get("mode")
                    if mode == "add_to_attribute":
                        target = vf["target_attribute"]
                        delta = float(vf["delta_value"])
                        for cl in claims:
                            if cl.attribute_key == target and isinstance(cl.extracted_value, (int, float)):
                                cl.extracted_value = float(cl.extracted_value) + delta
                                cl.claim = f"{cl.claim} [Reconciled with verified escrow: +{delta:,.0f} INR]"
                    elif mode == "set_attribute":
                        doc_path = case_dir / vf["document_file"]
                        doc_hash = sha256_file(doc_path)
                        src_type = SourceType(vf["source_type"])
                        alpha, beta, rel = state_store.get_or_create_source(vf["source_id"], src_type)
                        claims.append(
                            EvidenceClaim(
                                evidence_id=f"ev_{len(claims) + 1:03d}",
                                claim=vf["claim"],
                                attribute_key=vf["target_attribute"],
                                scope=claims[0].scope if claims else {},
                                extracted_value=vf["value"],
                                unit=None,
                                source_provenance=SourceProvenance(
                                    source_id=vf["source_id"],
                                    source_type=src_type,
                                    document_sha256=doc_hash,
                                    locator=vf["locator"],
                                    alpha=alpha,
                                    beta=beta,
                                    reliability_weight=round(rel, 6),
                                ),
                                extraction_backend="fixture",
                            )
                        )
            elif status == "MISSING" and field_id not in missing_slots:
                missing_slots.append(field_id)

    if inject_conflict:
        claims.append(
            load_conflict_injection_claim(pack, state_store, len(claims) + 1, fixtures_dir)
        )

    return claims, missing_slots, backend
