"""Strict Pydantic v2 data contracts for AI workflows, guardrails, and HITL governance.

Why strict contracts (`extra="forbid"`) exist:
    Unconstrained free-text or loosely typed dicts allow silent schema drift, hallucinated
    enum values, or unverified auto-action flags to reach JIRA/Zephyr or CI pipelines.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    """Base contract forbidding undeclared fields across every boundary."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class WorkflowType(StrEnum):
    TEST_CASE_GENERATION = "TEST_CASE_GENERATION"
    CI_FAILURE_TRIAGE = "CI_FAILURE_TRIAGE"
    RELEASE_READINESS = "RELEASE_READINESS"


class ReviewStatus(StrEnum):
    PENDING_HUMAN_REVIEW = "PENDING_HUMAN_REVIEW"
    APPROVED = "APPROVED"
    MODIFIED_AND_APPROVED = "MODIFIED_AND_APPROVED"
    REJECTED = "REJECTED"


class PriorityLevel(StrEnum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class ISTQBTechnique(StrEnum):
    EQUIVALENCE_PARTITIONING = "EQUIVALENCE_PARTITIONING"
    BOUNDARY_VALUE_ANALYSIS = "BOUNDARY_VALUE_ANALYSIS"
    DECISION_TABLE = "DECISION_TABLE"
    STATE_TRANSITION = "STATE_TRANSITION"
    SECURITY_OWASP = "SECURITY_OWASP"
    WCAG_2_2_AA_ACCESSIBILITY = "WCAG_2_2_AA_ACCESSIBILITY"


class RootCauseCategory(StrEnum):
    PRODUCT_DEFECT = "PRODUCT_DEFECT"
    FLAKY_TEST_AUTOMATION = "FLAKY_TEST_AUTOMATION"
    ENVIRONMENT_OR_INFRA = "ENVIRONMENT_OR_INFRA"
    SECURITY_OR_COMPLIANCE_BLOCKER = "SECURITY_OR_COMPLIANCE_BLOCKER"
    NEEDS_HUMAN_INVESTIGATION = "NEEDS_HUMAN_INVESTIGATION"


class ReleaseVerdict(StrEnum):
    GO_ADVISORY = "GO_ADVISORY"
    CONDITIONAL_HOLD_ADVISORY = "CONDITIONAL_HOLD_ADVISORY"
    NO_GO_ADVISORY = "NO_GO_ADVISORY"


class SourceCitation(StrictModel):
    doc_id: str = Field(..., min_length=3, max_length=64)
    clause_ref: str = Field(default="GENERAL", max_length=64)
    rationale: str = Field(..., min_length=5, max_length=400)


class PrivacyRedactionSummary(StrictModel):
    redacted_ibans: int = Field(default=0, ge=0)
    redacted_jwts: int = Field(default=0, ge=0)
    redacted_secrets: int = Field(default=0, ge=0)
    redacted_emails: int = Field(default=0, ge=0)
    redacted_ips: int = Field(default=0, ge=0)

    @property
    def total_redactions(self) -> int:
        return (
            self.redacted_ibans
            + self.redacted_jwts
            + self.redacted_secrets
            + self.redacted_emails
            + self.redacted_ips
        )


class GuardrailScanResult(StrictModel):
    blocked: bool = False
    risk_flags: list[str] = Field(default_factory=list)
    owasp_categories: list[str] = Field(default_factory=list)
    truncated_input: bool = False
    sanitized_output_fields: int = Field(default=0, ge=0)
    message: str = "Clean"


# ---------------------------------------------------------------------------
# Workflow 1: ISTQB & WCAG 2.2 AA Test Suite Generation
# ---------------------------------------------------------------------------


class TestCaseRequest(StrictModel):
    __test__ = False

    requirement_title: str = Field(..., min_length=5, max_length=200)
    requirement_text: str = Field(..., min_length=10, max_length=20000)
    git_diff_summary: str = Field(default="", max_length=15000)
    include_accessibility_a11y: bool = True
    include_security_negative: bool = True
    submitted_by: str = Field(default="qa.engineer@enterprise.de", max_length=120)


class DraftedTestCase(StrictModel):
    test_id: str = Field(..., pattern=r"^TC-[A-Z0-9\-]+$")
    title: str = Field(..., min_length=8, max_length=220)
    istqb_technique: ISTQBTechnique
    priority: PriorityLevel
    preconditions: list[str] = Field(..., min_length=1)
    steps: list[str] = Field(..., min_length=2)
    expected_result: str = Field(..., min_length=10, max_length=600)
    automation_target: str = Field(..., min_length=3, max_length=80)
    requirement_refs: list[str] = Field(default_factory=list)


class TestSuiteDraft(StrictModel):
    __test__ = False

    requirement_title: str
    summary: str = Field(..., min_length=10, max_length=600)
    insufficient_context: bool = False
    clarification_questions: list[str] = Field(default_factory=list)
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    test_cases: list[DraftedTestCase] = Field(default_factory=list)
    human_attention_notes: list[str] = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Workflow 2: CI/CD Failure & Flaky Log Root-Cause Triage
# ---------------------------------------------------------------------------


class LogTriageRequest(StrictModel):
    pipeline_name: str = Field(..., min_length=3, max_length=140)
    build_id: str = Field(..., min_length=1, max_length=80)
    branch: str = Field(default="main", max_length=120)
    ci_log_text: str = Field(..., min_length=10, max_length=50000)
    git_diff_text: str = Field(default="", max_length=25000)
    submitted_by: str = Field(default="ci-webhook@enterprise.de", max_length=120)


class DefectTriageDraft(StrictModel):
    pipeline_name: str
    build_id: str
    headline: str = Field(..., min_length=10, max_length=220)
    root_cause_category: RootCauseCategory
    priority: PriorityLevel
    is_flaky_candidate: bool
    insufficient_context: bool = False
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    observed_evidence: list[str] = Field(..., min_length=1)
    suspected_files: list[str] = Field(default_factory=list)
    recommended_remediation: list[str] = Field(..., min_length=1)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    human_verification_checklist: list[str] = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Workflow 3: Release Readiness & Go/No-Go Advisory Brief
# ---------------------------------------------------------------------------


class ReleaseReadinessRequest(StrictModel):
    release_version: str = Field(..., min_length=2, max_length=60)
    pipeline_id: str = Field(..., min_length=2, max_length=100)
    total_tests: int = Field(..., ge=0)
    passed_tests: int = Field(..., ge=0)
    failed_tests: int = Field(..., ge=0)
    flaky_retried_tests: int = Field(default=0, ge=0)
    critical_open_defects: int = Field(default=0, ge=0)
    accessibility_violations_aa: int = Field(default=0, ge=0)
    security_findings_high: int = Field(default=0, ge=0)
    code_coverage_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    change_summary: str = Field(default="", max_length=8000)
    submitted_by: str = Field(default="release.manager@enterprise.de", max_length=120)


class ReleaseReadinessBrief(StrictModel):
    release_version: str
    advisory_verdict: ReleaseVerdict
    advisory_only: bool = True
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    executive_summary: str = Field(..., min_length=15, max_length=800)
    blocking_risks: list[str] = Field(default_factory=list)
    quality_signals: dict[str, str] = Field(default_factory=dict)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    mandatory_signoff_roles: list[str] = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Human-in-the-Loop (HITL) Approval Queue & Audit Trail Models
# ---------------------------------------------------------------------------


class HumanReviewAction(StrEnum):
    APPROVE = "APPROVE"
    MODIFY_AND_APPROVE = "MODIFY_AND_APPROVE"
    REJECT = "REJECT"


class HumanReviewDecision(StrictModel):
    action: HumanReviewAction
    reviewer_id: str = Field(..., min_length=3, max_length=120)
    reviewer_role: str = Field(default="Senior SQA Engineer", min_length=3, max_length=100)
    review_notes: str = Field(..., min_length=8, max_length=1000)
    edited_payload: dict[str, Any] | None = None


class HITLQueueItem(StrictModel):
    item_id: str
    workflow_type: WorkflowType
    title: str
    status: ReviewStatus
    provider_used: str
    model_used: str
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    insufficient_context: bool = False
    requires_mandatory_human_review: bool = True
    submitted_by: str
    input_excerpt: str
    ai_original_payload: dict[str, Any]
    human_final_payload: dict[str, Any] | None = None
    was_modified: bool = False
    modification_summary: list[str] = Field(default_factory=list)
    reviewer_id: str | None = None
    reviewer_role: str | None = None
    review_notes: str | None = None
    privacy_summary: PrivacyRedactionSummary
    guardrail_summary: GuardrailScanResult
    created_at: str
    reviewed_at: str | None = None


class AuditEventRecord(StrictModel):
    event_id: int
    item_id: str
    event_type: str
    actor_id: str
    actor_role: str
    previous_status: str | None
    new_status: str
    notes: str
    diff_summary: list[str] = Field(default_factory=list)
    timestamp: str


class GovernanceMetrics(StrictModel):
    total_items: int
    pending_count: int
    approved_unmodified_count: int
    modified_and_approved_count: int
    rejected_count: int
    reviewed_total: int
    human_override_rate_pct: float
    approval_rate_pct: float
    rejection_rate_pct: float
    avg_confidence_score: float
    total_pii_redactions: int
    blocked_prompt_injections: int
