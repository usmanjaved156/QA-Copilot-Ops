"""FastAPI REST Backend & CI/CD Webhook Receiver for QA-Copilot Ops."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response

from qa_copilot_ops import __version__
from qa_copilot_ops.config import Settings
from qa_copilot_ops.evals.evaluator import run_full_llm_evaluation
from qa_copilot_ops.exporters import HITLApprovalRequiredError, export_approved_item
from qa_copilot_ops.schemas import (
    AuditEventRecord,
    GovernanceMetrics,
    HITLQueueItem,
    HumanReviewDecision,
    LogTriageRequest,
    ReleaseReadinessRequest,
    ReviewStatus,
    TestCaseRequest,
    WorkflowType,
)
from qa_copilot_ops.workflows import GuardrailBlockedError, QACopilotWorkflowService


def get_service(request: Request) -> QACopilotWorkflowService:
    return request.app.state.workflow_service


ServiceDep = Annotated[QACopilotWorkflowService, Depends(get_service)]


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    settings = custom_settings or Settings.from_env()
    service = QACopilotWorkflowService(settings=settings)

    app = FastAPI(
        title="QA-Copilot Ops — AI QA, DevOps & LLM Governance API",
        description=(
            "Enterprise AI-Assisted STLC, CI/CD Triage & OWASP LLM Top 10 Governance Platform "
            "enforcing mandatory Human-in-the-Loop (HITL) approval gates (EU AI Act Art. 14)."
        ),
        version=__version__,
    )
    app.state.workflow_service = service

    @app.middleware("http")
    async def add_owasp_security_headers(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/health", tags=["System"])
    def health(svc: ServiceDep) -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "provider": svc.settings.llm_provider,
            "model": svc.settings.model_name,
            "hitl_enforced": True,
        }

    @app.get("/api/v1/meta", tags=["System"])
    def metadata(svc: ServiceDep) -> dict[str, Any]:
        return {
            "service": "qa-copilot-ops",
            "version": __version__,
            "llm_provider": svc.settings.llm_provider,
            "model_name": svc.settings.model_name,
            "temperature": svc.settings.temperature,
            "knowledge_base_documents": sorted(svc.rag.known_doc_ids),
            "governance_standard": "EU AI Act Art. 14 Human-in-the-Loop + OWASP LLM Top 10 (2025)",
        }

    @app.post("/api/v1/workflows/test-cases", response_model=HITLQueueItem, status_code=201, tags=["AI Workflows"])
    def draft_test_cases(
        payload: TestCaseRequest,
        svc: ServiceDep,
    ) -> HITLQueueItem:
        try:
            return svc.submit_test_case_draft(payload)
        except GuardrailBlockedError as exc:
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "OWASP_LLM_GUARDRAIL_BLOCKED",
                    "audit_ref": exc.audit_ref,
                    "owasp_categories": exc.scan_result.owasp_categories,
                    "risk_flags": exc.scan_result.risk_flags,
                    "message": exc.scan_result.message,
                },
            ) from exc

    @app.post("/api/v1/workflows/log-triage", response_model=HITLQueueItem, status_code=201, tags=["AI Workflows"])
    @app.post("/api/v1/webhooks/ci-build", response_model=HITLQueueItem, status_code=201, tags=["DevOps Webhooks"])
    def triage_ci_log(
        payload: LogTriageRequest,
        svc: ServiceDep,
    ) -> HITLQueueItem:
        try:
            return svc.submit_ci_log_triage(payload)
        except GuardrailBlockedError as exc:
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "OWASP_LLM_GUARDRAIL_BLOCKED",
                    "audit_ref": exc.audit_ref,
                    "owasp_categories": exc.scan_result.owasp_categories,
                    "risk_flags": exc.scan_result.risk_flags,
                    "message": exc.scan_result.message,
                },
            ) from exc

    @app.post(
        "/api/v1/workflows/release-readiness",
        response_model=HITLQueueItem,
        status_code=201,
        tags=["AI Workflows"],
    )
    def draft_release_readiness(
        payload: ReleaseReadinessRequest,
        svc: ServiceDep,
    ) -> HITLQueueItem:
        try:
            return svc.submit_release_readiness(payload)
        except GuardrailBlockedError as exc:
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "OWASP_LLM_GUARDRAIL_BLOCKED",
                    "audit_ref": exc.audit_ref,
                    "owasp_categories": exc.scan_result.owasp_categories,
                    "message": exc.scan_result.message,
                },
            ) from exc

    @app.get("/api/v1/hitl/queue", response_model=list[HITLQueueItem], tags=["HITL Governance"])
    def list_queue(
        svc: ServiceDep,
        status: Annotated[ReviewStatus | None, Query()] = None,
        workflow_type: Annotated[WorkflowType | None, Query()] = None,
    ) -> list[HITLQueueItem]:
        return svc.store.list_items(status=status, workflow_type=workflow_type)

    @app.get("/api/v1/hitl/queue/{item_id}", response_model=HITLQueueItem, tags=["HITL Governance"])
    def get_queue_item(
        item_id: str,
        svc: ServiceDep,
    ) -> HITLQueueItem:
        item = svc.store.get_item(item_id)
        if item is None:
            raise HTTPException(status_code=404, detail=f"HITL item '{item_id}' not found")
        return item

    @app.post("/api/v1/hitl/queue/{item_id}/review", response_model=HITLQueueItem, tags=["HITL Governance"])
    def review_queue_item(
        item_id: str,
        decision: HumanReviewDecision,
        svc: ServiceDep,
    ) -> HITLQueueItem:
        try:
            return svc.store.apply_human_decision(item_id, decision)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/hitl/queue/{item_id}/export", tags=["HITL Governance"])
    def export_queue_item(
        item_id: str,
        svc: ServiceDep,
        project_key: Annotated[str, Query(min_length=2, max_length=20)] = "FINQA",
    ) -> dict[str, Any]:
        item = svc.store.get_item(item_id)
        if item is None:
            raise HTTPException(status_code=404, detail=f"HITL item '{item_id}' not found")
        try:
            return export_approved_item(item, project_key=project_key)
        except HITLApprovalRequiredError as exc:
            raise HTTPException(
                status_code=409,
                detail={"error": "HITL_APPROVAL_REQUIRED", "message": str(exc)},
            ) from exc

    @app.get("/api/v1/governance/metrics", response_model=GovernanceMetrics, tags=["HITL Governance"])
    def governance_metrics(svc: ServiceDep) -> GovernanceMetrics:
        return svc.store.compute_metrics()

    @app.get("/api/v1/governance/audit-log", response_model=list[AuditEventRecord], tags=["HITL Governance"])
    def governance_audit_log(
        svc: ServiceDep,
        item_id: Annotated[str | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
    ) -> list[AuditEventRecord]:
        return svc.store.list_audit_events(item_id=item_id, limit=limit)

    @app.post("/api/v1/evals/run", tags=["LLM Quality Gate"])
    def trigger_llm_evals(svc: ServiceDep) -> dict[str, Any]:
        verdict = run_full_llm_evaluation(settings=svc.settings, repeat_runs=3)
        return verdict.to_dict()

    return app


app = create_app()
