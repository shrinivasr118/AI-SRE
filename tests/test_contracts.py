"""Unit tests for core AI-SRE contracts, JSON schemas, and the evidence gate."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from contracts import (
    AuditRecord,
    DeployEvent,
    DetectionWindow,
    EvidenceItem,
    Hypothesis,
    Incident,
    InvestigatorOutput,
    NominatedHop,
    PolicyAction,
    Scenario,
    SLOBreach,
    validate_evidence_citations,
)
from contracts.models import ActionTarget
from contracts.schemas import validate_json_schema

NOW = datetime(2026, 12, 3, 9, 0, 0, tzinfo=UTC)
HASH_A = hashlib.sha256(b"payload-a").hexdigest()
GENESIS = "0" * 64


def test_evidence_item_valid_and_invalid() -> None:
    item = EvidenceItem(
        evidence_id="ev-001",
        incident_id="inc-001",
        kind="promql",
        source="histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m]))",
        retrieved_at=NOW,
        content_sha256=HASH_A,
        summary="p95 latency rose from 40ms to 820ms on orders",
    )
    validate_json_schema(item.model_dump(mode="json"), "evidence.schema.json")

    with pytest.raises(ValidationError):
        EvidenceItem(
            evidence_id="bad-id",
            incident_id="inc-001",
            kind="promql",
            source="query",
            retrieved_at=NOW,
            content_sha256=HASH_A,
            summary="invalid id prefix",
        )


def test_investigator_output_valid_invalid_and_evidence_gate() -> None:
    valid_out = InvestigatorOutput(
        incident_id="inc-001",
        hypotheses=[
            Hypothesis(
                claim="Commit a1b2c3d added an N+1 query in orders",
                confidence=0.85,
                evidence_ids=["ev-001", "ev-002"],
                suspected_service="orders",
                suspected_commit_sha="a1b2c3d",
            )
        ],
        abstain=False,
    )
    validate_json_schema(valid_out.model_dump(mode="json"), "investigator_output.schema.json")

    gate_ok = validate_evidence_citations(valid_out, {"ev-001", "ev-002", "ev-003"})
    assert gate_ok.accepted is True
    assert gate_ok.missing_evidence_ids == []

    hallucinated = InvestigatorOutput(
        incident_id="inc-001",
        hypotheses=[
            Hypothesis(
                claim="Invented citation",
                confidence=0.9,
                evidence_ids=["ev-001", "ev-999"],
            )
        ],
        abstain=False,
    )
    gate_reject = validate_evidence_citations(hallucinated, {"ev-001", "ev-002"})
    assert gate_reject.accepted is False
    assert gate_reject.missing_evidence_ids == ["ev-999"]

    with pytest.raises(ValidationError):
        InvestigatorOutput(incident_id="inc-001", hypotheses=[], abstain=False)

    with pytest.raises(ValidationError):
        InvestigatorOutput(incident_id="inc-001", hypotheses=[], abstain=True, abstain_reason=None)


def test_deploy_event_valid_and_invalid() -> None:
    ev = DeployEvent(
        event_id="dep-001",
        service="orders",
        kind="code",
        commit_sha="a1b2c3d",
        previous_sha="0123456",
        image="shoplab/orders:a1b2c3d",
        timestamp=NOW,
        actor="ci",
    )
    validate_json_schema(ev.model_dump(mode="json"), "deploy_events.schema.json")

    with pytest.raises(ValidationError):
        DeployEvent(
            event_id="dep-002",
            service="orders",
            kind="code",
            commit_sha="not-hex!",
            timestamp=NOW,
            actor="ci",
        )


def test_incident_slo_breach_valid_and_invalid() -> None:
    breach = SLOBreach(
        incident_id="inc-001",
        detected_at=NOW,
        slo="p95_latency",
        observed=820.0,
        threshold=250.0,
        nominated_hop=NominatedHop(
            service="orders",
            operation="GET /orders",
            method="critical_path",
        ),
        window=DetectionWindow(
            start=NOW,
            end=NOW,
            baseline_start=NOW,
            baseline_end=NOW,
        ),
    )
    assert isinstance(breach, Incident)
    validate_json_schema(breach.model_dump(mode="json"), "incident.schema.json")

    with pytest.raises(ValidationError):
        SLOBreach(
            incident_id="inc-001",
            detected_at=NOW,
            slo="cpu_usage",  # type: ignore[arg-type]
            observed=90.0,
            threshold=80.0,
            nominated_hop=NominatedHop(
                service="orders",
                operation="GET /orders",
                method="critical_path",
            ),
            window=DetectionWindow(
                start=NOW,
                end=NOW,
                baseline_start=NOW,
                baseline_end=NOW,
            ),
        )


def test_policy_action_valid_and_invalid() -> None:
    action = PolicyAction(
        action_id="act-001",
        incident_id="inc-001",
        tier=1,
        type="flag_revert",
        target=ActionTarget(service="payments", flag="enable_fast_checkout"),
        dry_run=False,
        inverse_action={"type": "flag_set", "flag": "enable_fast_checkout", "value": True},
        status="proposed",
        proposed_by="policy_engine",
        confidence=0.9,
        evidence_ids=["ev-001"],
    )
    validate_json_schema(action.model_dump(mode="json", exclude_none=True), "action.schema.json")

    # Tier 1 non-dry-run without inverse_action must be rejected.
    with pytest.raises(ValidationError):
        PolicyAction(
            action_id="act-002",
            incident_id="inc-001",
            tier=1,
            type="restart",
            target=ActionTarget(service="orders"),
            dry_run=False,
            inverse_action=None,
            status="proposed",
            proposed_by="policy_engine",
            evidence_ids=["ev-001"],
        )

    # Tier 2 requires approved_by and type='git_revert'.
    with pytest.raises(ValidationError):
        PolicyAction(
            action_id="act-003",
            incident_id="inc-001",
            tier=2,
            type="git_revert",
            target=ActionTarget(service="orders", commit_sha="a1b2c3d"),
            dry_run=False,
            inverse_action={"type": "git_reapply", "commit_sha": "a1b2c3d"},
            status="proposed",
            proposed_by="policy_engine",
            approved_by=None,
            evidence_ids=["ev-001"],
        )


def test_audit_record_valid_and_invalid() -> None:
    rec_hash = AuditRecord.compute_hash(
        ts=NOW,
        actor="executor",
        action="flag_revert",
        incident_id="inc-001",
        inputs_hash=HASH_A,
        result="ok",
        prev_hash=GENESIS,
    )
    rec = AuditRecord(
        ts=NOW,
        actor="executor",
        action="flag_revert",
        incident_id="inc-001",
        inputs_hash=HASH_A,
        result="ok",
        prev_hash=GENESIS,
        record_hash=rec_hash,
    )
    validate_json_schema(rec.model_dump(mode="json"), "audit_record.schema.json")

    with pytest.raises(ValidationError):
        AuditRecord(
            ts=NOW,
            actor="executor",
            action="flag_revert",
            incident_id="inc-001",
            inputs_hash="short",
            result="ok",
            prev_hash=GENESIS,
            record_hash=rec_hash,
        )


def test_scenario_valid_invalid_and_frozen_yaml() -> None:
    sc = Scenario(
        id="code-01",
        category="code",
        service="orders",
        fault="N+1 query added to order list endpoint",
        expected_culprit="single_commit",
        expected_action="revert",
    )
    validate_json_schema(sc.model_dump(mode="json"), "scenario.schema.json")

    with pytest.raises(ValidationError):
        Scenario(
            id="bad-01",
            category="unknown",  # type: ignore[arg-type]
            service="orders",
            fault="x",
            expected_culprit="none",
            expected_action="observe",
        )

    raw = yaml.safe_load(Path("docs/scenarios.yaml").read_text(encoding="utf-8"))
    scenarios = [Scenario.model_validate(item) for item in raw["scenarios"]]
    assert len(scenarios) == 24
