from __future__ import annotations

from typing import Any
import networkx as nx

from app.schemas import (
    ConflictRecord,
    DecisionBlock,
    EdgeType,
    EvidenceClaim,
    NodeType,
    PolicyResult,
    ReasoningHop,
)


class OrphanReasoningError(ValueError):
    """Raised when a REASONING node references input_nodes not already in the graph."""


class ProvenanceGraph:
    """W3C PROV-DM provenance graph backed by NetworkX DiGraph."""

    COLUMN_X = {
        NodeType.SOURCE: 60,
        NodeType.EVIDENCE: 360,
        NodeType.REASONING: 680,
        NodeType.POLICY: 1000,
        NodeType.DECISION: 1300,
    }

    def __init__(self) -> None:
        self.g = nx.DiGraph()

    def add_source(self, source_id: str, **attrs: Any) -> str:
        node_id = f"src:{source_id}"
        if not self.g.has_node(node_id):
            self.g.add_node(
                node_id,
                node_type=NodeType.SOURCE.value,
                prov_role="prov:Agent",
                label=source_id,
                **attrs,
            )
        return node_id

    def add_evidence(self, claim: EvidenceClaim) -> str:
        src_node = self.add_source(
            claim.source_provenance.source_id,
            source_type=claim.source_provenance.source_type.value,
            alpha=claim.source_provenance.alpha,
            beta=claim.source_provenance.beta,
            reliability=claim.source_provenance.reliability_weight,
        )
        ev_id = claim.evidence_id
        self.g.add_node(
            ev_id,
            node_type=NodeType.EVIDENCE.value,
            prov_role="prov:Entity",
            label=f"{ev_id}: {claim.attribute_key or 'claim'}",
            claim=claim.claim,
            attribute_key=claim.attribute_key,
            extracted_value=claim.extracted_value,
            unit=claim.unit,
            locator=claim.source_provenance.locator,
            document_sha256=claim.source_provenance.document_sha256,
            source_id=claim.source_provenance.source_id,
            source_type=claim.source_provenance.source_type.value,
            alpha=claim.source_provenance.alpha,
            beta=claim.source_provenance.beta,
            reliability=claim.source_provenance.reliability_weight,
        )
        self.g.add_edge(ev_id, src_node, edge_type=EdgeType.WAS_ATTRIBUTED_TO.value)
        return ev_id

    def add_conflict(self, conflict: ConflictRecord) -> None:
        if not self.g.has_node(conflict.node_a) or not self.g.has_node(conflict.node_b):
            raise ValueError(f"Conflict nodes missing: {conflict.node_a}, {conflict.node_b}")
        self.g.add_edge(
            conflict.node_a,
            conflict.node_b,
            edge_type=EdgeType.CONFLICTS_WITH.value,
            undirected=True,
            conflict_id=conflict.conflict_id,
            severity=conflict.severity.value,
            contradiction_score=conflict.contradiction_score,
            numeric_divergence_pct=conflict.numeric_divergence_pct,
        )

    def add_reasoning_hop(self, hop: ReasoningHop) -> str:
        # Zero-Orphan Reasoning enforcement (FR-02)
        if not hop.input_nodes:
            raise OrphanReasoningError(f"Reasoning hop {hop.step_id} has no input_nodes")
        missing = [n for n in hop.input_nodes if not self.g.has_node(n)]
        if missing:
            raise OrphanReasoningError(
                f"Reasoning hop {hop.step_id} references unknown input_nodes: {missing}"
            )
        self.g.add_node(
            hop.step_id,
            node_type=NodeType.REASONING.value,
            prov_role="prov:Activity",
            label=f"{hop.step_id}: {hop.operation}",
            operation=hop.operation,
            formula_id=hop.formula_id,
            output_features=hop.output_features,
            inference=hop.inference,
            shap_contribution=hop.shap_contribution,
            blocked_by_missing=hop.blocked_by_missing,
        )
        for inp in hop.input_nodes:
            self.g.add_edge(inp, hop.step_id, edge_type=EdgeType.USED.value)
        return hop.step_id

    def add_policy(self, policy: PolicyResult, parent_hops: list[str]) -> str:
        pid = policy.policy_id
        self.g.add_node(
            pid,
            node_type=NodeType.POLICY.value,
            prov_role="tc:Policy",
            label=f"{pid} ({policy.status.value})",
            rule=policy.rule,
            severity=policy.severity,
            status=policy.status.value,
            observed_values=policy.observed_values,
        )
        for h in parent_hops:
            if self.g.has_node(h):
                self.g.add_edge(h, pid, edge_type=EdgeType.WAS_DERIVED_FROM.value)
        return pid

    def add_decision(
        self, decision: DecisionBlock, policy_ids: list[str], hop_ids: list[str]
    ) -> str:
        did = "decision_final"
        self.g.add_node(
            did,
            node_type=NodeType.DECISION.value,
            prov_role="tc:Decision",
            label=decision.verdict.value,
            verdict=decision.verdict.value,
            autonomous_approval_blocked=decision.autonomous_approval_blocked,
            reasons=decision.reasons,
            trace_sha256=decision.trace_sha256,
        )
        for pid in policy_ids:
            if self.g.has_node(pid):
                self.g.add_edge(pid, did, edge_type=EdgeType.GATED_BY.value)
        for hid in hop_ids:
            if self.g.has_node(hid):
                self.g.add_edge(hid, did, edge_type=EdgeType.INFORMED.value)
        return did

    def assert_valid_dag(self) -> None:
        """Assert graph minus CONFLICTS_WITH edges is a directed acyclic graph."""
        dag = nx.DiGraph()
        for n, data in self.g.nodes(data=True):
            dag.add_node(n, **data)
        for u, v, data in self.g.edges(data=True):
            if data.get("edge_type") != EdgeType.CONFLICTS_WITH.value:
                dag.add_edge(u, v, **data)
        if not nx.is_directed_acyclic_graph(dag):
            raise ValueError("Provenance graph (excluding CONFLICTS_WITH) contains a cycle!")

    def to_react_flow(self) -> dict[str, Any]:
        """Export layered React Flow nodes & edges."""
        by_type: dict[str, list[str]] = {t.value: [] for t in NodeType}
        for nid, data in self.g.nodes(data=True):
            by_type[data["node_type"]].append(nid)

        nodes: list[dict[str, Any]] = []
        for ntype_str, nids in by_type.items():
            x = self.COLUMN_X[NodeType(ntype_str)]
            for idx, nid in enumerate(nids):
                data = dict(self.g.nodes[nid])
                nodes.append(
                    {
                        "id": nid,
                        "type": ntype_str.lower(),
                        "position": {"x": x, "y": 50 + idx * 125},
                        "data": data,
                    }
                )

        edges: list[dict[str, Any]] = []
        for idx, (u, v, data) in enumerate(self.g.edges(data=True)):
            etype = data.get("edge_type", "")
            is_conflict = etype == EdgeType.CONFLICTS_WITH.value
            # Reverse WAS_ATTRIBUTED_TO visually so flow goes Source -> Evidence -> Reasoning -> Policy -> Decision
            src, tgt = (v, u) if etype == EdgeType.WAS_ATTRIBUTED_TO.value else (u, v)
            edges.append(
                {
                    "id": f"e_{idx}_{src}_{tgt}",
                    "source": src,
                    "target": tgt,
                    "animated": is_conflict,
                    "label": (
                        f"CONFLICT {data.get('numeric_divergence_pct', '')}%"
                        if is_conflict and data.get("numeric_divergence_pct") is not None
                        else ("CONFLICT" if is_conflict else etype)
                    ),
                    "data": dict(data),
                }
            )
        return {"nodes": nodes, "edges": edges}
