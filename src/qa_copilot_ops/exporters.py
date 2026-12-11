"""Gated JIRA Cloud REST v3 & Zephyr Scale Exporters.

CRITICAL HITL RULE:
    No AI draft may be exported to JIRA, Zephyr Scale, or Release Sign-Off artifacts
    until a human QA engineer has transitioned its status to `APPROVED` or
    `MODIFIED_AND_APPROVED`. Any premature export raises `HITLApprovalRequiredError`.
"""

from __future__ import annotations

from typing import Any

from qa_copilot_ops.schemas import HITLQueueItem, ReviewStatus, WorkflowType


class HITLApprovalRequiredError(PermissionError):
    """Raised whenever an unapproved or rejected AI draft is requested for export."""


def _require_human_approval(item: HITLQueueItem) -> dict[str, Any]:
    if item.status not in {ReviewStatus.APPROVED, ReviewStatus.MODIFIED_AND_APPROVED}:
        raise HITLApprovalRequiredError(
            f"Export blocked by Human-in-the-Loop Gate: item '{item.item_id}' has status "
            f"'{item.status.value}'. Mandatory human QA approval is required before export."
        )
    if item.human_final_payload is None:
        raise HITLApprovalRequiredError(
            f"Export blocked: item '{item.item_id}' is missing human_final_payload."
        )
    return item.human_final_payload


def export_approved_item(item: HITLQueueItem, project_key: str = "FINQA") -> dict[str, Any]:
    """Export an approved HITL item to Zephyr Scale or JIRA Cloud v3 format."""
    payload = _require_human_approval(item)
    governance_stamp = {
        "hitl_item_id": item.item_id,
        "approval_status": item.status.value,
        "approved_by": item.reviewer_id,
        "reviewer_role": item.reviewer_role,
        "reviewed_at": item.reviewed_at,
        "was_human_modified": item.was_modified,
        "modification_summary": item.modification_summary,
        "ai_confidence_score": item.confidence_score,
    }

    if item.workflow_type == WorkflowType.TEST_CASE_GENERATION:
        zephyr_cases = []
        for tc in payload.get("test_cases", []):
            zephyr_cases.append(
                {
                    "projectKey": project_key,
                    "name": f"[{tc['test_id']}] {tc['title']}",
                    "objective": f"ISTQB Technique: {tc['istqb_technique']} | Target: {tc['automation_target']}",
                    "precondition": "\n".join(f"- {p}" for p in tc.get("preconditions", [])),
                    "priorityName": tc.get("priority", "HIGH"),
                    "statusName": "Approved",
                    "labels": ["ai-assisted-hitl", tc["istqb_technique"].lower(), *tc.get("requirement_refs", [])],
                    "testScript": {
                        "type": "STEP_BY_STEP",
                        "steps": [
                            {
                                "index": idx + 1,
                                "description": step,
                                "expectedResult": tc["expected_result"]
                                if idx == len(tc.get("steps", [])) - 1
                                else "Step completes without error.",
                            }
                            for idx, step in enumerate(tc.get("steps", []))
                        ],
                    },
                }
            )
        return {
            "export_target": "ZEPHYR_SCALE_TEST_CASES",
            "project_key": project_key,
            "total_exported_cases": len(zephyr_cases),
            "governance_traceability": governance_stamp,
            "zephyr_payload": zephyr_cases,
        }

    if item.workflow_type == WorkflowType.CI_FAILURE_TRIAGE:
        citations = ", ".join(c["doc_id"] for c in payload.get("source_citations", [])) or "N/A"
        evidence_md = "\n".join(f"* `{ev}`" for ev in payload.get("observed_evidence", []))
        remediation_md = "\n".join(f"# {rem}" for rem in payload.get("recommended_remediation", []))
        description = (
            f"h3. Root Cause Classification: {payload.get('root_cause_category')}\n"
            f"*Pipeline:* {payload.get('pipeline_name')} (Build #{payload.get('build_id')})\n"
            f"*Flaky Candidate:* {payload.get('is_flaky_candidate')}\n"
            f"*Grounded Citations:* {citations}\n\n"
            f"h3. Observed Redacted Evidence\n{evidence_md}\n\n"
            f"h3. Recommended Remediation\n{remediation_md}\n\n"
            f"----\n"
            f"_HITL Approved by {item.reviewer_id} ({item.reviewer_role}) — Item {item.item_id}_"
        )
        return {
            "export_target": "JIRA_REST_V3_DEFECT",
            "project_key": project_key,
            "governance_traceability": governance_stamp,
            "jira_issue_payload": {
                "fields": {
                    "project": {"key": project_key},
                    "summary": payload.get("headline"),
                    "issuetype": {"name": "Bug"},
                    "priority": {"name": payload.get("priority", "HIGH").capitalize()},
                    "labels": [
                        "qa-copilot-hitl",
                        payload.get("root_cause_category", "triage").lower(),
                    ],
                    "description": description,
                }
            },
        }

    return {
        "export_target": "RELEASE_GOVERNANCE_SIGNOFF_RECORD",
        "project_key": project_key,
        "governance_traceability": governance_stamp,
        "release_signoff_payload": payload,
    }
