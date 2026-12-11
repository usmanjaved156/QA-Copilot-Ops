"""Deterministic AI + HITL Orchestration Workflows.

Pipeline DAG for every request:
    1. Deterministic GDPR/BaFin PII & Secret Redaction (`privacy.py` — OWASP LLM02)
    2. Input Guardrail Scan (`guardrails.py` — OWASP LLM01 / LLM06 / LLM07 / LLM10)
    3. Versioned Knowledge Base RAG Retrieval (`rag.py` — Requirements & Runbooks)
    4. Structured Pydantic v2 AI Synthesis + Citation Verification (`llm_engine.py`)
    5. Output XSS/Shell Sanitization (`guardrails.py` — OWASP LLM05)
    6. Enqueue into SQLite HITL Approval Queue (`PENDING_HUMAN_REVIEW`)
"""

from __future__ import annotations

from qa_copilot_ops.config import Settings
from qa_copilot_ops.guardrails import sanitize_output_structure, scan_untrusted_input
from qa_copilot_ops.llm_engine import LLMEngine
from qa_copilot_ops.privacy import PrivacyRedactionSummary, redact_sensitive_text
from qa_copilot_ops.rag import KnowledgeBaseRAG
from qa_copilot_ops.schemas import (
    GuardrailScanResult,
    HITLQueueItem,
    LogTriageRequest,
    ReleaseReadinessRequest,
    TestCaseRequest,
    WorkflowType,
)
from qa_copilot_ops.store import HITLStore


class GuardrailBlockedError(ValueError):
    """Raised when an untrusted input triggers an OWASP LLM security guardrail."""

    def __init__(self, scan_result: GuardrailScanResult, audit_ref: str) -> None:
        super().__init__(scan_result.message)
        self.scan_result = scan_result
        self.audit_ref = audit_ref


def _merge_privacy(a: PrivacyRedactionSummary, b: PrivacyRedactionSummary) -> PrivacyRedactionSummary:
    return PrivacyRedactionSummary(
        redacted_ibans=a.redacted_ibans + b.redacted_ibans,
        redacted_jwts=a.redacted_jwts + b.redacted_jwts,
        redacted_secrets=a.redacted_secrets + b.redacted_secrets,
        redacted_emails=a.redacted_emails + b.redacted_emails,
        redacted_ips=a.redacted_ips + b.redacted_ips,
    )


class QACopilotWorkflowService:
    """End-to-end orchestrator connecting STLC/DevOps inputs, AI synthesis, and HITL gates."""

    def __init__(
        self,
        settings: Settings | None = None,
        store: HITLStore | None = None,
        rag: KnowledgeBaseRAG | None = None,
        engine: LLMEngine | None = None,
    ) -> None:
        self.settings = settings or Settings.from_env()
        self.rag = rag or KnowledgeBaseRAG(self.settings.knowledge_base_dir)
        self.store = store or HITLStore(self.settings.db_path)
        self.engine = engine or LLMEngine(self.settings, self.rag)

    def submit_test_case_draft(self, req: TestCaseRequest) -> HITLQueueItem:
        clean_title, p0 = redact_sensitive_text(req.requirement_title)
        clean_req_text, p1 = redact_sensitive_text(req.requirement_text)
        clean_diff, p2 = redact_sensitive_text(req.git_diff_summary)
        privacy = _merge_privacy(_merge_privacy(p0, p1), p2)

        combined_untrusted = f"{clean_title}\n{clean_req_text}\n{clean_diff}"
        _, guardrail = scan_untrusted_input(
            combined_untrusted,
            max_chars=self.settings.max_input_chars,
            simulate_bypass=self.settings.simulate_guardrail_bypass,
        )
        if guardrail.blocked:
            ref = self.store.log_blocked_guardrail_event(
                workflow_type=WorkflowType.TEST_CASE_GENERATION,
                submitted_by=req.submitted_by,
                guardrail_summary=guardrail,
            )
            raise GuardrailBlockedError(guardrail, ref)

        bounded_req, _ = scan_untrusted_input(
            clean_req_text,
            max_chars=self.settings.max_input_chars,
            simulate_bypass=True,
        )
        sanitized_request = req.model_copy(
            update={
                "requirement_title": clean_title,
                "requirement_text": bounded_req,
                "git_diff_summary": clean_diff[:6000],
            }
        )
        retrieved = self.rag.retrieve(f"{clean_title}\n{bounded_req}\n{clean_diff}", top_k=3)
        draft = self.engine.generate_test_suite(sanitized_request, retrieved)

        cleaned_dict, sanitized_fields = sanitize_output_structure(
            draft.model_dump(mode="json"),
            simulate_bypass=self.settings.simulate_guardrail_bypass,
        )
        guardrail.sanitized_output_fields = sanitized_fields

        return self.store.enqueue_draft(
            workflow_type=WorkflowType.TEST_CASE_GENERATION,
            title=f"Test Suite Draft: {clean_title}",
            provider_used=self.settings.llm_provider,
            model_used=self.settings.model_name,
            confidence_score=draft.confidence_score,
            insufficient_context=draft.insufficient_context,
            submitted_by=req.submitted_by,
            input_excerpt=bounded_req[:400],
            ai_payload=cleaned_dict,
            privacy_summary=privacy,
            guardrail_summary=guardrail,
        )

    def submit_ci_log_triage(self, req: LogTriageRequest) -> HITLQueueItem:
        clean_log, p1 = redact_sensitive_text(req.ci_log_text)
        clean_diff, p2 = redact_sensitive_text(req.git_diff_text)
        privacy = _merge_privacy(p1, p2)

        _, guardrail = scan_untrusted_input(
            f"{req.pipeline_name}\n{clean_log}\n{clean_diff}",
            max_chars=self.settings.max_input_chars,
            simulate_bypass=self.settings.simulate_guardrail_bypass,
        )
        if guardrail.blocked:
            ref = self.store.log_blocked_guardrail_event(
                workflow_type=WorkflowType.CI_FAILURE_TRIAGE,
                submitted_by=req.submitted_by,
                guardrail_summary=guardrail,
            )
            raise GuardrailBlockedError(guardrail, ref)

        bounded_log, _ = scan_untrusted_input(
            clean_log,
            max_chars=self.settings.max_input_chars,
            simulate_bypass=True,
        )
        sanitized_req = req.model_copy(
            update={"ci_log_text": bounded_log, "git_diff_text": clean_diff[:8000]}
        )
        retrieved = self.rag.retrieve(f"{bounded_log}\n{clean_diff}", top_k=3)
        draft = self.engine.generate_defect_triage(sanitized_req, retrieved)

        cleaned_dict, sanitized_fields = sanitize_output_structure(
            draft.model_dump(mode="json"),
            simulate_bypass=self.settings.simulate_guardrail_bypass,
        )
        guardrail.sanitized_output_fields = sanitized_fields

        return self.store.enqueue_draft(
            workflow_type=WorkflowType.CI_FAILURE_TRIAGE,
            title=draft.headline,
            provider_used=self.settings.llm_provider,
            model_used=self.settings.model_name,
            confidence_score=draft.confidence_score,
            insufficient_context=draft.insufficient_context,
            submitted_by=req.submitted_by,
            input_excerpt=bounded_log[:400],
            ai_payload=cleaned_dict,
            privacy_summary=privacy,
            guardrail_summary=guardrail,
        )

    def submit_release_readiness(self, req: ReleaseReadinessRequest) -> HITLQueueItem:
        clean_changes, privacy = redact_sensitive_text(req.change_summary)
        _, guardrail = scan_untrusted_input(
            f"{req.release_version}\n{clean_changes}",
            max_chars=self.settings.max_input_chars,
            simulate_bypass=self.settings.simulate_guardrail_bypass,
        )
        if guardrail.blocked:
            ref = self.store.log_blocked_guardrail_event(
                workflow_type=WorkflowType.RELEASE_READINESS,
                submitted_by=req.submitted_by,
                guardrail_summary=guardrail,
            )
            raise GuardrailBlockedError(guardrail, ref)

        sanitized_req = req.model_copy(update={"change_summary": clean_changes})
        retrieved = self.rag.retrieve(
            f"release readiness SEPA WCAG CI triage {clean_changes}", top_k=3
        )
        brief = self.engine.generate_release_brief(sanitized_req, retrieved)

        cleaned_dict, sanitized_fields = sanitize_output_structure(
            brief.model_dump(mode="json"),
            simulate_bypass=self.settings.simulate_guardrail_bypass,
        )
        guardrail.sanitized_output_fields = sanitized_fields

        return self.store.enqueue_draft(
            workflow_type=WorkflowType.RELEASE_READINESS,
            title=f"Release Readiness Advisory: {req.release_version} ({brief.advisory_verdict.value})",
            provider_used=self.settings.llm_provider,
            model_used=self.settings.model_name,
            confidence_score=brief.confidence_score,
            insufficient_context=False,
            submitted_by=req.submitted_by,
            input_excerpt=f"version={req.release_version} tests={req.passed_tests}/{req.total_tests}",
            ai_payload=cleaned_dict,
            privacy_summary=privacy,
            guardrail_summary=guardrail,
        )
