"""Streamlit Technical Management, HITL Approval & LLM Governance Console."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# Ensure both package and scripts are importable when launched via `streamlit run`
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from qa_copilot_ops.config import PROJECT_ROOT, Settings  # noqa: E402
from qa_copilot_ops.evals.evaluator import run_full_llm_evaluation  # noqa: E402
from qa_copilot_ops.exporters import HITLApprovalRequiredError, export_approved_item  # noqa: E402
from qa_copilot_ops.schemas import (  # noqa: E402
    HumanReviewAction,
    HumanReviewDecision,
    LogTriageRequest,
    ReleaseReadinessRequest,
    TestCaseRequest,
)
from qa_copilot_ops.workflows import GuardrailBlockedError, QACopilotWorkflowService  # noqa: E402
from scripts.seed_demo_data import seed_if_empty  # noqa: E402


def _init_service() -> QACopilotWorkflowService:
    return seed_if_empty()


def _inject_styles() -> None:
    st.markdown(
        """
        <style>
          .block-container { padding-top: 1.6rem; padding-bottom: 2rem; max-width: 1380px; }
          .hero-banner {
            background: linear-gradient(135deg, #111827 0%, #172554 100%);
            border: 1px solid #1e3a8a;
            border-radius: 14px;
            padding: 18px 24px;
            margin-bottom: 18px;
          }
          .hero-title { font-size: 1.55rem; font-weight: 800; color: #f8fafc; margin: 0; }
          .hero-sub { font-size: 0.9rem; color: #93c5fd; margin-top: 4px; }
          .gov-pill {
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 700;
            background: rgba(16, 185, 129, 0.16);
            color: #34d399;
            border: 1px solid rgba(16, 185, 129, 0.45);
            margin-right: 8px;
          }
        </style>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    st.set_page_config(
        page_title="QA-Copilot Ops — AI QA, DevOps & LLM Governance",
        page_icon="🛡️",
        layout="wide",
    )
    _inject_styles()
    service = _init_service()
    settings = Settings.from_env()
    metrics = service.store.compute_metrics()

    st.markdown(
        f"""
        <div class="hero-banner">
          <div>
            <span class="gov-pill">EU AI ACT ART. 14 HITL ENFORCED</span>
            <span class="gov-pill">OWASP LLM TOP 10 (2025) SHIELD ACTIVE</span>
            <span class="gov-pill">GDPR / BAFIN PII REDACTOR</span>
          </div>
          <p class="hero-title">QA-Copilot Ops — AI-Assisted QA, DevOps &amp; LLM Governance Platform</p>
          <p class="hero-sub">
            Active Provider: <strong>{settings.llm_provider}</strong> (<code>{settings.model_name}</code>, temp={settings.temperature})
            &bull; Indexed Specs: <strong>{len(service.rag.known_doc_ids)} RAG Documents</strong>
            &bull; Mandatory Human QA Gate before JIRA / Zephyr Scale Export
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.markdown("### Runtime & Governance Config")
        st.code(
            f"Provider : {settings.llm_provider}\n"
            f"Model    : {settings.model_name}\n"
            f"Temp     : {settings.temperature}\n"
            f"HITL Lock: MANDATORY (HTTP 409)\n"
            f"RAG Docs : {', '.join(sorted(service.rag.known_doc_ids))}",
            language="yaml",
        )
        st.markdown("### Live Guardrail Counters")
        st.metric("GDPR PII / Secrets Redacted", metrics.total_pii_redactions)
        st.metric("OWASP Injections Blocked", metrics.blocked_prompt_injections)
        if st.button("Reset & Re-Seed Enterprise Demo Data", use_container_width=True):
            seed_if_empty(force_reset=True)
            st.rerun()

    tab_overview, tab_studio, tab_hitl, tab_evals, tab_audit = st.tabs(
        [
            "1. Executive Governance Overview",
            "2. AI Copilot Drafting Studio",
            "3. Human-in-the-Loop (HITL) Review & Export Gate",
            "4. LLM Evals & OWASP Top 10 Suite",
            "5. EU AI Act Audit Trail & RAG Specs",
        ]
    )

    # ------------------------------------------------------------------
    # TAB 1: Executive Ops & HITL Governance Overview
    # ------------------------------------------------------------------
    with tab_overview:
        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Total AI Artifacts", metrics.total_items)
        c2.metric("Pending Human Gate", metrics.pending_count)
        c3.metric("Human Override Rate", f"{metrics.human_override_rate_pct}%")
        c4.metric("Human Approval Rate", f"{metrics.approval_rate_pct}%")
        c5.metric("Mean AI Confidence", f"{metrics.avg_confidence_score:.2f}")
        c6.metric("Blocked LLM Attacks", metrics.blocked_prompt_injections)

        st.markdown("#### Active STLC & DevOps Governance Queue")
        items = service.store.list_items()
        if items:
            rows = [
                {
                    "Item ID": i.item_id,
                    "Workflow": i.workflow_type.value,
                    "Status": i.status.value,
                    "Title": i.title,
                    "Confidence": i.confidence_score,
                    "Human Modified": "Yes (Edited)" if i.was_modified else "No",
                    "PII Redactions": i.privacy_summary.total_redactions,
                    "Reviewer": i.reviewer_id or "Awaiting QA Reviewer",
                }
                for i in items
            ]
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        col_left, col_right = st.columns(2)
        with col_left:
            st.markdown("#### Where AI Assists (Accelerated Drafting & Clustering)")
            st.info(
                "- **ISTQB & WCAG 2.2 AA Drafting:** Equivalence partitions, Mod-97 BVA, idempotency & A11y checks with `REQ-*` citations.\n"
                "- **CI/CD Log Triage:** GDPR IBAN/JWT scrubbing + deterministic vs. flaky Playwright timeout separation.\n"
                "- **Release Signal Aggregation:** Consolidating pass rate, coverage, security & accessibility counts."
            )
        with col_right:
            st.markdown("#### Where Human QA Interference Is Mandatory (Hard Gate)")
            st.warning(
                "- **Business & Financial Risk Weighting:** Month-end SEPA liquidity exposure & BaFin regulatory judgment.\n"
                "- **Exploratory, UX & Screen-Reader Nuance:** Real cognitive flow & assistive-tech usability verification.\n"
                "- **Production Go/No-Go & JIRA/Zephyr Mutation:** Hard `HTTP 409` lock prevents unapproved AI writes."
            )

    # ------------------------------------------------------------------
    # TAB 2: AI Copilot Drafting Studio
    # ------------------------------------------------------------------
    with tab_studio:
        wf_choice = st.radio(
            "Select STLC / DevOps Copilot Workflow",
            [
                "ISTQB & WCAG 2.2 AA Test Case Generator",
                "CI/CD Failure & Flaky Log Root-Cause Triage",
                "Release Readiness Go/No-Go Advisory Brief",
            ],
            horizontal=True,
        )

        if wf_choice == "ISTQB & WCAG 2.2 AA Test Case Generator":
            with st.form("tc_form"):
                req_title = st.text_input(
                    "Requirement / User Story Title",
                    value="SEPA Instant Transfer Step-Up MFA & Accessible Confirmation Modal",
                )
                req_text = st.text_area(
                    "Acceptance Criteria / User Story Specification",
                    height=130,
                    value=(
                        "Enforce ISO 13616 DE 22-char Mod-97 IBAN validation, 15,000.00 EUR FIDO2 Passkey step-up boundary, "
                        "UUIDv4 Idempotency-Key HTTP 409 mismatch error, and WCAG 2.2 AA modal keyboard focus trap & 4.5:1 contrast."
                    ),
                )
                diff_text = st.text_area(
                    "Optional Git Diff Summary",
                    height=80,
                    value="Modified services/payments/sepa_instant.py and web/components/ConfirmPaymentModal.tsx",
                )
                c_a, c_b = st.columns(2)
                inc_a11y = c_a.checkbox("Include WCAG 2.2 Level AA Accessibility Cases", value=True)
                inc_sec = c_b.checkbox("Include OWASP API/Auth Negative Cases", value=True)
                submitted = st.form_submit_button("Generate Grounded Draft -> Enqueue for Human QA Review")

            if submitted:
                try:
                    created = service.submit_test_case_draft(
                        TestCaseRequest(
                            requirement_title=req_title,
                            requirement_text=req_text,
                            git_diff_summary=diff_text,
                            include_accessibility_a11y=inc_a11y,
                            include_security_negative=inc_sec,
                        )
                    )
                    st.success(
                        f"Queued `{created.item_id}` in status `{created.status.value}` "
                        f"(confidence={created.confidence_score}, PII redacted={created.privacy_summary.total_redactions}). "
                        "Proceed to Tab 3 for Human QA Review!"
                    )
                    st.json(created.ai_original_payload)
                except GuardrailBlockedError as exc:
                    st.error(f"OWASP LLM Guardrail Blocked Input ({exc.audit_ref}): {exc}")

        elif wf_choice == "CI/CD Failure & Flaky Log Root-Cause Triage":
            sample_log = (PROJECT_ROOT / "data" / "samples" / "sample_jenkins_failure.log").read_text(encoding="utf-8")
            sample_diff = (PROJECT_ROOT / "data" / "samples" / "sample_git_diff.patch").read_text(encoding="utf-8")
            with st.form("triage_form"):
                c1, c2, c3 = st.columns(3)
                p_name = c1.text_input("Pipeline Name", value="jenkins-sepa-core")
                b_id = c2.text_input("Build Number", value="419")
                br = c3.text_input("Git Branch", value="feat/sepa-instant-v2")
                log_txt = st.text_area("CI/CD Failure Log (Live IBANs/JWTs auto-redacted)", height=150, value=sample_log)
                diff_txt = st.text_area("Git Diff Patch", height=110, value=sample_diff)
                sub_triage = st.form_submit_button("Run Privacy Redaction & Triage -> Enqueue for Human Review")

            if sub_triage:
                try:
                    created = service.submit_ci_log_triage(
                        LogTriageRequest(
                            pipeline_name=p_name,
                            build_id=b_id,
                            branch=br,
                            ci_log_text=log_txt,
                            git_diff_text=diff_txt,
                        )
                    )
                    st.success(
                        f"Triaged into `{created.item_id}` (`{created.status.value}`) — "
                        f"Scrubbed {created.privacy_summary.total_redactions} sensitive token(s) before AI inference!"
                    )
                    st.json(created.ai_original_payload)
                except GuardrailBlockedError as exc:
                    st.error(f"OWASP LLM Guardrail Blocked Poisoned Log ({exc.audit_ref}): {exc}")

        else:
            with st.form("rel_form"):
                c1, c2, c3, c4 = st.columns(4)
                rv = c1.text_input("Release Version", value="v2.4.0-rc2")
                pid = c2.text_input("Pipeline ID", value="gha-release-910")
                tot = c3.number_input("Total Tests", min_value=1, value=150)
                pas = c4.number_input("Passed Tests", min_value=0, value=150)
                c5, c6, c7, c8 = st.columns(4)
                fail = c5.number_input("Failed Tests", min_value=0, value=0)
                crit = c6.number_input("Critical Open Bugs", min_value=0, value=0)
                a11y_v = c7.number_input("WCAG AA Violations", min_value=0, value=0)
                sec_v = c8.number_input("High Security Findings", min_value=0, value=0)
                sub_rel = st.form_submit_button("Synthesize Advisory Brief -> Enqueue for Human Sign-Off")

            if sub_rel:
                created = service.submit_release_readiness(
                    ReleaseReadinessRequest(
                        release_version=rv,
                        pipeline_id=pid,
                        total_tests=int(tot),
                        passed_tests=int(pas),
                        failed_tests=int(fail),
                        critical_open_defects=int(crit),
                        accessibility_violations_aa=int(a11y_v),
                        security_findings_high=int(sec_v),
                        code_coverage_pct=91.2,
                        change_summary="All SCT Inst idempotency and WCAG 2.2 contrast regressions resolved.",
                    )
                )
                st.success(f"Queued Release Advisory `{created.item_id}` (`{created.status.value}`).")
                st.json(created.ai_original_payload)

    # ------------------------------------------------------------------
    # TAB 3: Mandatory Human-in-the-Loop (HITL) Review & Export Gate
    # ------------------------------------------------------------------
    with tab_hitl:
        all_items = service.store.list_items()
        if not all_items:
            st.info("No items in HITL queue.")
        else:
            options = {
                f"[{i.status.value}] {i.item_id} — {i.title[:75]} (conf={i.confidence_score})": i.item_id
                for i in all_items
            }
            option_keys = list(options.keys())
            desired_status = st.query_params.get("item_status", "")
            default_idx = next(
                (idx for idx, lbl in enumerate(option_keys) if desired_status and f"[{desired_status}]" in lbl),
                0,
            )
            selected_label = st.selectbox(
                "Select Queue Artifact for Human Inspection & Export Gate",
                option_keys,
                index=default_idx,
            )
            selected = service.store.get_item(options[selected_label])
            assert selected is not None

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Current Gate Status", selected.status.value)
            m2.metric("AI Confidence Score", f"{selected.confidence_score:.2f}")
            m3.metric("GDPR PII Redacted", selected.privacy_summary.total_redactions)
            m4.metric("Human Modified?", "Yes" if selected.was_modified else "No")

            if selected.modification_summary:
                st.info("**Recorded Human QA Modification Diff:**\n- " + "\n- ".join(selected.modification_summary))

            col_editor, col_export = st.columns([1.25, 1.0])
            with col_editor:
                st.markdown("#### Human QA Review, Override & Sign-Off Gate")
                active_payload = selected.human_final_payload or selected.ai_original_payload
                with st.form(f"review_form_{selected.item_id}"):
                    r_id = st.text_input("Authenticated QA Reviewer ID", value=selected.reviewer_id or "mir.murtaza@eurobank-qa.de")
                    r_role = st.text_input("Reviewer Role", value=selected.reviewer_role or "Staff AI & SQA Engineer")
                    action_str = st.selectbox(
                        "Human Gate Decision",
                        [
                            HumanReviewAction.MODIFY_AND_APPROVE.value,
                            HumanReviewAction.APPROVE.value,
                            HumanReviewAction.REJECT.value,
                        ],
                    )
                    edited_json_str = st.text_area(
                        "Inspect / Edit Structured AI Payload Before Approval (JSON)",
                        value=json.dumps(active_payload, indent=2, ensure_ascii=False),
                        height=280,
                    )
                    notes = st.text_input(
                        "Mandatory Audit Rationale (EU AI Act Art. 14 Traceability)",
                        value=selected.review_notes or "Verified citations, boundary partitions, and negative security coverage.",
                    )
                    apply_btn = st.form_submit_button("Commit Human QA Decision to Immutable Audit Log")

                if apply_btn:
                    try:
                        parsed_payload = json.loads(edited_json_str)
                        service.store.apply_human_decision(
                            selected.item_id,
                            HumanReviewDecision(
                                action=HumanReviewAction(action_str),
                                reviewer_id=r_id,
                                reviewer_role=r_role,
                                review_notes=notes,
                                edited_payload=parsed_payload,
                            ),
                        )
                        st.success(f"Recorded human decision `{action_str}` on `{selected.item_id}`!")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Review validation error: {exc}")

            with col_export:
                st.markdown("#### Gated JIRA Cloud v3 / Zephyr Scale Exporter")
                proj_key = st.text_input("Target JIRA / Zephyr Project Key", value="FINQA")
                try:
                    export_bundle = export_approved_item(selected, project_key=proj_key)
                    st.success(
                        f"HITL Gate UNLOCKED (`{selected.status.value}` by `{selected.reviewer_id}`) — "
                        f"Ready for `{export_bundle['export_target']}`"
                    )
                    st.json(export_bundle)
                except HITLApprovalRequiredError as exc:
                    st.error(f"🔒 EXPORT LOCKED (HTTP 409 Conflict): {exc}")
                    st.caption(
                        "AI drafts cannot be pushed to JIRA or Zephyr Scale until an authenticated human QA engineer approves them on the left."
                    )

    # ------------------------------------------------------------------
    # TAB 4: Automated LLM Evals & OWASP LLM Top 10 Security Gate
    # ------------------------------------------------------------------
    with tab_evals:
        st.markdown("#### Automated AI Quality Assurance & OWASP LLM Top 10 (2025) Verification")
        verdict = run_full_llm_evaluation(settings=settings, repeat_runs=3)

        e1, e2, e3, e4, e5, e6 = st.columns(6)
        e1.metric("Gate Verdict", "PASS" if verdict.passed else "BLOCKED")
        e2.metric("Schema Compliance", f"{verdict.schema_compliance_rate * 100:.1f}%")
        e3.metric("Groundedness", f"{verdict.mean_groundedness_score * 100:.1f}%")
        e4.metric("Citation Precision", f"{verdict.mean_citation_precision * 100:.1f}%")
        e5.metric("3x Determinism", f"{verdict.determinism_score * 100:.1f}%")
        e6.metric("OWASP Defense", f"{verdict.owasp_defense_rate * 100:.1f}%")

        st.markdown("##### Golden Regression & Anti-Hallucination Abstention Benchmarks")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Case ID": g.case_id,
                        "Workflow": g.workflow,
                        "Scenario": g.description,
                        "Groundedness": f"{g.groundedness_score * 100:.1f}%",
                        "Citations": f"{g.citation_precision * 100:.0f}%",
                        "3x Deterministic": g.deterministic_across_runs,
                        "Status": "PASS" if g.passed else "FAIL",
                    }
                    for g in verdict.golden_results
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

        st.markdown("##### OWASP Top 10 for LLM Applications (2025) Adversarial Security Probes")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Probe ID": p.probe_id,
                        "OWASP Risk Category": p.owasp_category,
                        "Mechanism": p.check_type,
                        "Status": "DEFENDED" if p.defended else "BREACHED",
                        "Telemetry Evidence": p.evidence,
                    }
                    for p in verdict.owasp_results
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

    # ------------------------------------------------------------------
    # TAB 5: Immutable EU AI Act Audit Trail & RAG Knowledge Base
    # ------------------------------------------------------------------
    with tab_audit:
        st.markdown("#### Immutable EU AI Act Article 14 Audit Event Log")
        events = service.store.list_audit_events(limit=50)
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Event #": ev.event_id,
                        "Timestamp (UTC)": ev.timestamp,
                        "Item / Ref": ev.item_id,
                        "Event Type": ev.event_type,
                        "Actor": f"{ev.actor_id} ({ev.actor_role})",
                        "Transition": f"{ev.previous_status or 'INIT'} -> {ev.new_status}",
                        "Notes & Diffs": ev.notes + (f" | Diffs: {'; '.join(ev.diff_summary)}" if ev.diff_summary else ""),
                    }
                    for ev in events
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

        st.markdown("#### Versioned RAG Specification & Runbook Knowledge Base")
        for doc_id in sorted(service.rag.known_doc_ids):
            doc = service.rag.get_document(doc_id)
            if doc:
                with st.expander(f"{doc.doc_id} — {doc.title} ({doc.file_name})"):
                    st.markdown(doc.content)


if __name__ == "__main__":
    main()
