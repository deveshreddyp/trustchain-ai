from __future__ import annotations

import ast
import operator
from typing import Any

from app.engine.domain_pack import DomainPack, PolicySpec
from app.schemas import ConflictRecord, PolicyResult, PolicyStatus


class PolicyParseError(ValueError):
    """Raised when a policy rule contains disallowed AST nodes or syntax errors."""


_ALLOWED_NODES = (
    ast.Expression,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.UnaryOp,
    ast.Not,
    ast.Compare,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.Eq,
    ast.NotEq,
    ast.Name,
    ast.Load,
    ast.Constant,
)

_CMP_OPS = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}


def parse_and_validate_rule(rule: str) -> tuple[ast.Expression, set[str]]:
    """Parse a policy rule string and enforce strict AST whitelist (no calls, attributes, subscripts)."""
    try:
        tree = ast.parse(rule, mode="eval")
    except SyntaxError as exc:
        raise PolicyParseError(f"Invalid policy syntax '{rule}': {exc}") from exc

    names: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise PolicyParseError(
                f"Disallowed AST node '{type(node).__name__}' in policy rule '{rule}'"
            )
        if isinstance(node, ast.Constant) and not isinstance(
            node.value, (int, float, str, bool)
        ):
            raise PolicyParseError(f"Disallowed constant type in policy rule '{rule}'")
        if isinstance(node, ast.Name):
            names.add(node.id)
    return tree, names


def _eval_node(node: ast.AST, ctx: dict[str, Any]) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, ctx)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return ctx.get(node.id, None)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        val = _eval_node(node.operand, ctx)
        return None if val is None else (not bool(val))
    if isinstance(node, ast.BoolOp):
        vals = [_eval_node(v, ctx) for v in node.values]
        if isinstance(node.op, ast.And):
            if any(v is False for v in vals):
                return False
            if any(v is None for v in vals):
                return None
            return True
        if isinstance(node.op, ast.Or):
            if any(v is True for v in vals):
                return True
            if any(v is None for v in vals):
                return None
            return False
    if isinstance(node, ast.Compare):
        left = _eval_node(node.left, ctx)
        if left is None:
            return None
        for op, comp in zip(node.ops, node.comparators):
            right = _eval_node(comp, ctx)
            if right is None:
                return None
            fn = _CMP_OPS[type(op)]
            if not fn(left, right):
                return False
            left = right
        return True
    raise PolicyParseError(f"Unsupported AST node: {type(node).__name__}")


def validate_pack_policies(pack: DomainPack) -> None:
    for p in pack.policies:
        parse_and_validate_rule(p.rule)


def evaluate_policies(
    pack: DomainPack,
    features: dict[str, float | None],
    conflicts: list[ConflictRecord],
    missing_mandatory_count: int,
    calibrated_conf: float,
) -> list[PolicyResult]:
    """Evaluate all domain pack policies deterministically; fail closed on None/unknown."""
    max_div = max(
        (c.numeric_divergence_pct for c in conflicts if c.numeric_divergence_pct is not None),
        default=0.0,
    )
    max_c_score = max((c.contradiction_score for c in conflicts), default=0.0)

    ctx: dict[str, Any] = dict(features)
    ctx["max_conflict_divergence_pct"] = float(max_div)
    ctx["max_conflict_score"] = float(max_c_score)
    ctx["missing_mandatory_count"] = int(missing_mandatory_count)
    ctx["calibrated_confidence"] = float(calibrated_conf)

    results: list[PolicyResult] = []
    for p in pack.policies:
        tree, names = parse_and_validate_rule(p.rule)
        observed = {n: ctx.get(n, None) for n in sorted(names)}
        outcome = _eval_node(tree, ctx)
        if outcome is True:
            status = PolicyStatus.PASS
        else:
            # False OR None (unknown) -> fail closed
            status = PolicyStatus.HARD_VETO if p.severity == "HARD_VETO" else PolicyStatus.SOFT_WARN

        results.append(
            PolicyResult(
                policy_id=p.policy_id,
                rule=p.rule,
                severity=p.severity,
                status=status,
                observed_values=observed,
                on_veto=p.on_veto,
                description=p.description,
            )
        )
    return results
