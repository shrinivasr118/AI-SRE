"""Core typed data contracts and evidence-gate helpers for AI-SRE."""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ID_EVIDENCE_RE = r"^ev-[a-z0-9-]+$"
ID_INCIDENT_RE = r"^inc-[a-z0-9-]+$"
ID_ACTION_RE = r"^act-[a-z0-9-]+$"
ID_DEPLOY_RE = r"^dep-[a-z0-9-]+$"
GIT_SHA_RE = r"^[0-9a-f]{7,40}$"
SHA256_RE = r"^[0-9a-f]{64}$"

EvidenceId = Annotated[str, Field(pattern=ID_EVIDENCE_RE)]
IncidentId = Annotated[str, Field(pattern=ID_INCIDENT_RE)]
GitSha = Annotated[str, Field(pattern=GIT_SHA_RE)]
Sha256Hex = Annotated[str, Field(pattern=SHA256_RE)]


class EvidenceItem(BaseModel):
    """One retrieved fact created by deterministic tools, never by an LLM."""

    model_config = ConfigDict(extra="forbid")

    evidence_id: EvidenceId
    incident_id: IncidentId
    kind: Literal[
        "promql",
        "trace_summary",
        "log_excerpt",
        "dependency_graph",
        "git_log",
        "git_diff",
        "deploy_event",
    ]
    source: str = Field(min_length=1)
    retrieved_at: datetime
    content_sha256: Sha256Hex
    summary: str = Field(max_length=2000)
    untrusted: bool = True


class Hypothesis(BaseModel):
    """One investigator hypothesis backed by cited evidence IDs."""

    model_config = ConfigDict(extra="forbid")

    claim: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_ids: list[EvidenceId] = Field(min_length=1)
    suspected_service: str | None = None
    suspected_commit_sha: GitSha | None = None


class InvestigatorOutput(BaseModel):
    """Schema-checked output returned by the bounded LLM investigator."""

    model_config = ConfigDict(extra="forbid")

    incident_id: IncidentId
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    abstain: bool
    abstain_reason: str | None = None

    @model_validator(mode="after")
    def _validate_abstain_contract(self) -> InvestigatorOutput:
        if not self.abstain and len(self.hypotheses) == 0:
            raise ValueError("hypotheses must be non-empty when abstain is false")
        if self.abstain and not self.abstain_reason:
            raise ValueError("abstain_reason is required when abstain is true")
        return self


class EvidenceGateResult(BaseModel):
    """Result of checking investigator citations against the evidence store."""

    model_config = ConfigDict(extra="forbid")

    accepted: bool
    missing_evidence_ids: list[str] = Field(default_factory=list)


def validate_evidence_citations(
    output: InvestigatorOutput,
    available_evidence_ids: set[str],
) -> EvidenceGateResult:
    """Reject any InvestigatorOutput citing an evidence_id absent from the store."""
    missing: list[str] = []
    for hyp in output.hypotheses:
        for eid in hyp.evidence_ids:
            if eid not in available_evidence_ids and eid not in missing:
                missing.append(eid)
    return EvidenceGateResult(accepted=len(missing) == 0, missing_evidence_ids=missing)


class DeployEvent(BaseModel):
    """Immutable record of a service deployment, config change, or rollback."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(pattern=ID_DEPLOY_RE)
    service: str = Field(min_length=1)
    kind: Literal["code", "config", "flag", "rollback", "scale", "restart"]
    commit_sha: GitSha
    previous_sha: GitSha | None = None
    image: str | None = None
    timestamp: datetime
    actor: Literal["ci", "human", "agent", "scenario_injector"]


class NominatedHop(BaseModel):
    """Failing hop nominated by trace critical-path or error-origin analysis."""

    model_config = ConfigDict(extra="forbid")

    service: str = Field(min_length=1)
    operation: str = Field(min_length=1)
    method: Literal["critical_path", "error_origin", "fallback_top_latency"]


class DetectionWindow(BaseModel):
    """Incident and pre-incident baseline time windows."""

    model_config = ConfigDict(extra="forbid")

    start: datetime
    end: datetime
    baseline_start: datetime
    baseline_end: datetime


class Incident(BaseModel):
    """SLO breach event emitted by the deterministic watcher."""

    model_config = ConfigDict(extra="forbid")

    incident_id: IncidentId
    detected_at: datetime
    slo: Literal["p95_latency", "error_burn_rate"]
    observed: float
    threshold: float
    nominated_hop: NominatedHop
    window: DetectionWindow


SLOBreach = Incident


class ActionTarget(BaseModel):
    """Target microservice and optional revision/flag/replica parameters."""

    model_config = ConfigDict(extra="forbid")

    service: str = Field(min_length=1)
    commit_sha: GitSha | None = None
    flag: str | None = None
    replicas: int | None = Field(default=None, ge=1)


class PolicyAction(BaseModel):
    """Deterministic remediation action emitted by the policy engine."""

    model_config = ConfigDict(extra="forbid")

    action_id: str = Field(pattern=ID_ACTION_RE)
    incident_id: IncidentId
    tier: Literal[0, 1, 2]
    type: Literal[
        "observe",
        "restart",
        "scale_up",
        "flag_revert",
        "circuit_breaker",
        "git_revert",
        "escalate",
    ]
    target: ActionTarget
    dry_run: bool
    inverse_action: dict[str, Any] | None = None
    status: Literal[
        "proposed",
        "approved",
        "executing",
        "verified",
        "undone",
        "rejected",
        "failed",
    ]
    proposed_by: Literal["policy_engine", "human"]
    approved_by: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    evidence_ids: list[EvidenceId] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_policy_rules(self) -> PolicyAction:
        if self.tier == 2:
            if self.type != "git_revert":
                raise ValueError("tier 2 actions must have type='git_revert'")
            if not self.approved_by:
                raise ValueError("tier 2 actions require approved_by")
        if self.tier in (1, 2) and not self.dry_run and self.inverse_action is None:
            raise ValueError("inverse_action is required for tier 1 and 2 when dry_run is false")
        return self


Action = PolicyAction


class AuditRecord(BaseModel):
    """Tamper-evident append-only audit log entry chained via prev_hash."""

    model_config = ConfigDict(extra="forbid")

    ts: datetime
    actor: Literal["watcher", "investigator", "policy_engine", "executor", "human"]
    action: str = Field(min_length=1)
    incident_id: IncidentId
    inputs_hash: Sha256Hex
    result: Literal["ok", "rejected", "undone", "failed", "dry_run"]
    prev_hash: Sha256Hex
    record_hash: Sha256Hex
    detail: str | None = None

    @classmethod
    def compute_hash(
        cls,
        *,
        ts: datetime,
        actor: str,
        action: str,
        incident_id: str,
        inputs_hash: str,
        result: str,
        prev_hash: str,
    ) -> str:
        """Compute canonical SHA-256 hash linking this record to prev_hash."""
        payload = "|".join(
            [
                ts.isoformat(),
                actor,
                action,
                incident_id,
                inputs_hash,
                result,
                prev_hash,
            ]
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class Scenario(BaseModel):
    """Fault-injection scenario definition stored in docs/scenarios.yaml."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    category: Literal["code", "config", "infra", "decoy", "multi"]
    service: str = Field(min_length=1)
    fault: str = Field(min_length=1)
    expected_culprit: str = Field(min_length=1)
    expected_action: str = Field(min_length=1)
    culprit_commit: GitSha | None = None
    expected_rca: str | None = None
