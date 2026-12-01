from __future__ import annotations

import hashlib
from typing import Any

from app.engine.canonical import canonical_bytes, round_floats

STAGE_KEYS = [
    "1_evidence_used",
    "2_reasoning_path",
    "3_uncertainty",
    "4_conflicting_evidence",
    "5_policy_constraints",
    "6_decision",
    "7_post_decision_outcome",
]

LIST_STAGES = {
    "1_evidence_used",
    "2_reasoning_path",
    "4_conflicting_evidence",
    "5_policy_constraints",
}

HASH_FIELDS_IN_DECISION = {"merkle_root", "prev_trace_sha256", "trace_sha256"}


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _merkle_root(hashes: list[str]) -> str:
    if not hashes:
        return _sha256_hex(b"")
    level = list(hashes)
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        nxt = []
        for i in range(0, len(level), 2):
            nxt.append(_sha256_hex((level[i] + level[i + 1]).encode("utf-8")))
        level = nxt
    return level[0]


def _stage_payload_for_seal(trace_dict: dict[str, Any], stage_key: str) -> Any:
    if stage_key == "6_decision":
        dec = dict(trace_dict.get("6_decision", {}))
        for hf in HASH_FIELDS_IN_DECISION:
            dec.pop(hf, None)
        return dec
    if stage_key == "7_post_decision_outcome":
        # Decision seal ALWAYS seals stage 7 as PENDING (outcomes are separate chained records)
        return {"status": "PENDING"}
    return trace_dict.get(stage_key)


def _header_for_seal(trace_dict: dict[str, Any]) -> dict[str, Any]:
    return {
        "trace_id": trace_dict.get("trace_id"),
        "schema_version": trace_dict.get("schema_version"),
        "timestamp_utc": trace_dict.get("timestamp_utc"),
        "domain_pack": trace_dict.get("domain_pack"),
    }


def compute_manifest(trace_dict: dict[str, Any]) -> dict[str, Any]:
    leaf_hashes: dict[str, list[str]] = {}
    stage_hashes: dict[str, str] = {}

    for sk in STAGE_KEYS:
        payload = _stage_payload_for_seal(trace_dict, sk)
        if sk in LIST_STAGES and isinstance(payload, list):
            leaves = [_sha256_hex(canonical_bytes(item)) for item in payload]
            leaf_hashes[sk] = leaves
            stage_hashes[sk] = _sha256_hex("".join(leaves).encode("utf-8"))
        else:
            stage_hashes[sk] = _sha256_hex(canonical_bytes(payload))

    root = _merkle_root([stage_hashes[sk] for sk in STAGE_KEYS])
    return {
        "leaf_hashes": leaf_hashes,
        "stage_hashes": stage_hashes,
        "merkle_root": root,
    }


def seal_trace(trace_dict: dict[str, Any], prev_trace_sha256: str) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Seal a trace dict in-place with merkle_root, prev_trace_sha256, and trace_sha256."""
    manifest = compute_manifest(trace_dict)
    merkle_root = manifest["merkle_root"]
    header_bytes = canonical_bytes(_header_for_seal(trace_dict))
    chain_input = f"{prev_trace_sha256}:{merkle_root}:".encode("utf-8") + header_bytes
    trace_sha256 = _sha256_hex(chain_input)

    sealed = dict(trace_dict)
    dec = dict(sealed["6_decision"])
    dec["merkle_root"] = merkle_root
    dec["prev_trace_sha256"] = prev_trace_sha256
    dec["trace_sha256"] = trace_sha256
    sealed["6_decision"] = dec
    sealed["7_post_decision_outcome"] = {"status": "PENDING"}
    return sealed, manifest, trace_sha256


def _diff_paths(orig: Any, cand: Any, prefix: str = "") -> list[str]:
    orig = round_floats(orig, 6)
    cand = round_floats(cand, 6)
    if type(orig) is not type(cand):
        return [prefix or "$"]
    if isinstance(orig, dict):
        paths: list[str] = []
        for k in sorted(set(orig.keys()) | set(cand.keys())):
            p = f"{prefix}.{k}" if prefix else k
            if k not in orig or k not in cand:
                paths.append(p)
            else:
                paths.extend(_diff_paths(orig[k], cand[k], p))
        return paths
    if isinstance(orig, list):
        paths = []
        n = max(len(orig), len(cand))
        for i in range(n):
            p = f"{prefix}[{i}]"
            if i >= len(orig) or i >= len(cand):
                paths.append(p)
            else:
                paths.extend(_diff_paths(orig[i], cand[i], p))
        return paths
    if orig != cand:
        return [prefix or "$"]
    return []


def verify_trace(
    trace_json: dict[str, Any],
    stored_manifest: dict[str, Any],
    stored_canonical_trace: dict[str, Any],
    prev_trace_sha256: str,
) -> dict[str, Any]:
    """
    Verify a candidate trace_json against stored Merkle manifest and canonical copy.
    Pinpoints exact tampered stage, list index (if list stage), and JSON field_path.
    Note: stage 7 outcome additions do NOT invalidate the decision seal.
    """
    cand_manifest = compute_manifest(trace_json)
    tampered: list[dict[str, Any]] = []

    for sk in STAGE_KEYS:
        if sk == "7_post_decision_outcome":
            continue
        if cand_manifest["stage_hashes"][sk] != stored_manifest["stage_hashes"][sk]:
            if sk in LIST_STAGES:
                stored_leaves = stored_manifest["leaf_hashes"].get(sk, [])
                cand_leaves = cand_manifest["leaf_hashes"].get(sk, [])
                stored_list = stored_canonical_trace.get(sk, [])
                cand_list = trace_json.get(sk, [])
                max_len = max(len(stored_leaves), len(cand_leaves))
                for idx in range(max_len):
                    s_h = stored_leaves[idx] if idx < len(stored_leaves) else None
                    c_h = cand_leaves[idx] if idx < len(cand_leaves) else None
                    if s_h != c_h:
                        if idx < len(stored_list) and idx < len(cand_list):
                            diffs = _diff_paths(stored_list[idx], cand_list[idx], f"{sk}[{idx}]")
                            field_path = diffs[0] if diffs else f"{sk}[{idx}]"
                        else:
                            field_path = f"{sk}[{idx}]"
                        tampered.append(
                            {"stage": sk, "index": idx, "field_path": field_path}
                        )
            else:
                s_obj = _stage_payload_for_seal(stored_canonical_trace, sk)
                c_obj = _stage_payload_for_seal(trace_json, sk)
                diffs = _diff_paths(s_obj, c_obj, sk)
                tampered.append(
                    {
                        "stage": sk,
                        "index": None,
                        "field_path": diffs[0] if diffs else sk,
                    }
                )

    # Also check header & claimed trace_sha256
    recomputed_chain = _sha256_hex(
        f"{prev_trace_sha256}:{cand_manifest['merkle_root']}:".encode("utf-8")
        + canonical_bytes(_header_for_seal(trace_json))
    )
    expected_sha = stored_canonical_trace.get("6_decision", {}).get("trace_sha256")
    claimed_sha = trace_json.get("6_decision", {}).get("trace_sha256")

    if not tampered and (recomputed_chain != expected_sha or claimed_sha != expected_sha):
        header_diffs = _diff_paths(_header_for_seal(stored_canonical_trace), _header_for_seal(trace_json), "header")
        tampered.append(
            {
                "stage": "header_or_seal",
                "index": None,
                "field_path": header_diffs[0] if header_diffs else "6_decision.trace_sha256",
            }
        )

    return {
        "valid": len(tampered) == 0,
        "merkle_root": cand_manifest["merkle_root"],
        "expected_trace_sha256": expected_sha,
        "recomputed_trace_sha256": recomputed_chain,
        "tampered": tampered,
    }
