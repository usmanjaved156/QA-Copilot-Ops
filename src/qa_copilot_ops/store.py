"""SQLite Human-in-the-Loop (HITL) Approval Queue & Immutable EU AI Act Audit Trail.

Why this exists:
    In regulated German/EU software engineering, AI suggestions must never silently
    mutate JIRA/Zephyr or approve production releases. Every AI artifact enters
    `PENDING_HUMAN_REVIEW`, and every human approval, edit, or rejection is logged
    immutably alongside a field-level diff between what AI suggested vs. what the
    human QA engineer approved.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from qa_copilot_ops.schemas import (
    AuditEventRecord,
    GovernanceMetrics,
    GuardrailScanResult,
    HITLQueueItem,
    HumanReviewAction,
    HumanReviewDecision,
    PrivacyRedactionSummary,
    ReviewStatus,
    WorkflowType,
)


def _utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def compute_payload_diff(original: dict[str, Any], edited: dict[str, Any]) -> list[str]:
    """Summarize human modifications against the original AI draft for audit traceability."""
    diffs: list[str] = []
    all_keys = sorted(set(original.keys()) | set(edited.keys()))
    for key in all_keys:
        orig_val = original.get(key)
        new_val = edited.get(key)
        if orig_val != new_val:
            if isinstance(orig_val, list) and isinstance(new_val, list):
                diffs.append(
                    f"Modified list '{key}' (AI count={len(orig_val)} -> Human count={len(new_val)} or item edits)"
                )
            else:
                orig_short = str(orig_val)[:60]
                new_short = str(new_val)[:60]
                diffs.append(f"Changed '{key}': '{orig_short}' -> '{new_short}'")
    return diffs


class HITLStore:
    """Thread-safe SQLite store backing the HITL approval queue and audit log."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> closing[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return closing(conn)

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            with conn:
                conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS hitl_queue (
                    item_id TEXT PRIMARY KEY,
                    workflow_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL,
                    provider_used TEXT NOT NULL,
                    model_used TEXT NOT NULL,
                    confidence_score REAL NOT NULL,
                    insufficient_context INTEGER NOT NULL DEFAULT 0,
                    requires_mandatory_human_review INTEGER NOT NULL DEFAULT 1,
                    submitted_by TEXT NOT NULL,
                    input_excerpt TEXT NOT NULL,
                    ai_original_payload TEXT NOT NULL,
                    human_final_payload TEXT,
                    was_modified INTEGER NOT NULL DEFAULT 0,
                    modification_summary TEXT NOT NULL DEFAULT '[]',
                    reviewer_id TEXT,
                    reviewer_role TEXT,
                    review_notes TEXT,
                    privacy_summary TEXT NOT NULL,
                    guardrail_summary TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    reviewed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS hitl_audit_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    actor_role TEXT NOT NULL,
                    previous_status TEXT,
                    new_status TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    diff_summary TEXT NOT NULL DEFAULT '[]',
                    timestamp TEXT NOT NULL
                );
                """
            )

    def enqueue_draft(
        self,
        *,
        workflow_type: WorkflowType,
        title: str,
        provider_used: str,
        model_used: str,
        confidence_score: float,
        insufficient_context: bool,
        submitted_by: str,
        input_excerpt: str,
        ai_payload: dict[str, Any],
        privacy_summary: PrivacyRedactionSummary,
        guardrail_summary: GuardrailScanResult,
    ) -> HITLQueueItem:
        """Insert a new AI draft strictly in PENDING_HUMAN_REVIEW state."""
        item_id = f"HITL-{uuid.uuid4().hex[:10].upper()}"
        now = _utc_now_iso()
        status = ReviewStatus.PENDING_HUMAN_REVIEW

        with self._lock, self._connect() as conn, conn:
            conn.execute(
                """
                INSERT INTO hitl_queue (
                    item_id, workflow_type, title, status, provider_used, model_used,
                    confidence_score, insufficient_context, requires_mandatory_human_review,
                    submitted_by, input_excerpt, ai_original_payload, human_final_payload,
                    was_modified, modification_summary, privacy_summary, guardrail_summary,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, NULL, 0, '[]', ?, ?, ?)
                """,
                (
                    item_id,
                    workflow_type.value,
                    title,
                    status.value,
                    provider_used,
                    model_used,
                    confidence_score,
                    int(insufficient_context),
                    submitted_by,
                    input_excerpt[:500],
                    json.dumps(ai_payload, ensure_ascii=False),
                    privacy_summary.model_dump_json(),
                    guardrail_summary.model_dump_json(),
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO hitl_audit_events (
                    item_id, event_type, actor_id, actor_role, previous_status,
                    new_status, notes, diff_summary, timestamp
                ) VALUES (?, 'AI_DRAFT_CREATED', ?, 'AI_COPILOT_ENGINE', NULL, ?, ?, '[]', ?)
                """,
                (
                    item_id,
                    f"{provider_used}:{model_used}",
                    status.value,
                    f"AI draft queued (confidence={confidence_score:.2f}, redactions={privacy_summary.total_redactions})",
                    now,
                ),
            )

        item = self.get_item(item_id)
        assert item is not None
        return item

    def log_blocked_guardrail_event(
        self,
        *,
        workflow_type: WorkflowType,
        submitted_by: str,
        guardrail_summary: GuardrailScanResult,
    ) -> str:
        """Record blocked OWASP LLM injection attempts in the immutable audit trail."""
        event_ref = f"BLOCKED-{uuid.uuid4().hex[:8].upper()}"
        now = _utc_now_iso()
        with self._lock, self._connect() as conn, conn:
            conn.execute(
                """
                INSERT INTO hitl_audit_events (
                    item_id, event_type, actor_id, actor_role, previous_status,
                    new_status, notes, diff_summary, timestamp
                ) VALUES (?, 'OWASP_GUARDRAIL_BLOCKED', ?, 'OWASP_LLM_SHIELD', NULL, 'BLOCKED', ?, ?, ?)
                """,
                (
                    event_ref,
                    submitted_by,
                    f"[{workflow_type.value}] {guardrail_summary.message}",
                    json.dumps(guardrail_summary.owasp_categories),
                    now,
                ),
            )
        return event_ref

    def apply_human_decision(self, item_id: str, decision: HumanReviewDecision) -> HITLQueueItem:
        """Record mandatory human QA approval, modification, or rejection."""
        existing = self.get_item(item_id)
        if existing is None:
            raise KeyError(f"HITL queue item '{item_id}' not found")

        now = _utc_now_iso()
        original = existing.ai_original_payload
        diffs: list[str] = []
        was_modified = False

        if decision.action == HumanReviewAction.REJECT:
            new_status = ReviewStatus.REJECTED
            final_payload = None
        elif decision.action == HumanReviewAction.MODIFY_AND_APPROVE:
            if not decision.edited_payload:
                raise ValueError("edited_payload is required when action='MODIFY_AND_APPROVE'")
            final_payload = decision.edited_payload
            diffs = compute_payload_diff(original, final_payload)
            if not diffs:
                diffs = ["Human reviewer submitted explicit modified approval confirmation"]
            was_modified = True
            new_status = ReviewStatus.MODIFIED_AND_APPROVED
        else:
            if decision.edited_payload and decision.edited_payload != original:
                final_payload = decision.edited_payload
                diffs = compute_payload_diff(original, final_payload)
                was_modified = True
                new_status = ReviewStatus.MODIFIED_AND_APPROVED
            else:
                final_payload = original
                new_status = ReviewStatus.APPROVED

        with self._lock, self._connect() as conn, conn:
            conn.execute(
                """
                UPDATE hitl_queue
                SET status = ?,
                    human_final_payload = ?,
                    was_modified = ?,
                    modification_summary = ?,
                    reviewer_id = ?,
                    reviewer_role = ?,
                    review_notes = ?,
                    reviewed_at = ?
                WHERE item_id = ?
                """,
                (
                    new_status.value,
                    json.dumps(final_payload, ensure_ascii=False) if final_payload is not None else None,
                    int(was_modified),
                    json.dumps(diffs, ensure_ascii=False),
                    decision.reviewer_id,
                    decision.reviewer_role,
                    decision.review_notes,
                    now,
                    item_id,
                ),
            )
            conn.execute(
                """
                INSERT INTO hitl_audit_events (
                    item_id, event_type, actor_id, actor_role, previous_status,
                    new_status, notes, diff_summary, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    f"HUMAN_{decision.action.value}",
                    decision.reviewer_id,
                    decision.reviewer_role,
                    existing.status.value,
                    new_status.value,
                    decision.review_notes,
                    json.dumps(diffs, ensure_ascii=False),
                    now,
                ),
            )

        updated = self.get_item(item_id)
        assert updated is not None
        return updated

    def get_item(self, item_id: str) -> HITLQueueItem | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM hitl_queue WHERE item_id = ?", (item_id,)).fetchone()
        return self._row_to_item(row) if row else None

    def list_items(
        self,
        status: ReviewStatus | None = None,
        workflow_type: WorkflowType | None = None,
    ) -> list[HITLQueueItem]:
        clauses: list[str] = []
        params: list[Any] = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        if workflow_type is not None:
            clauses.append("workflow_type = ?")
            params.append(workflow_type.value)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"SELECT * FROM hitl_queue {where} ORDER BY created_at DESC, item_id DESC"
        with self._lock, self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row_to_item(r) for r in rows]

    def list_audit_events(self, item_id: str | None = None, limit: int = 100) -> list[AuditEventRecord]:
        with self._lock, self._connect() as conn:
            if item_id:
                rows = conn.execute(
                    "SELECT * FROM hitl_audit_events WHERE item_id = ? ORDER BY event_id DESC LIMIT ?",
                    (item_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM hitl_audit_events ORDER BY event_id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [
            AuditEventRecord(
                event_id=r["event_id"],
                item_id=r["item_id"],
                event_type=r["event_type"],
                actor_id=r["actor_id"],
                actor_role=r["actor_role"],
                previous_status=r["previous_status"],
                new_status=r["new_status"],
                notes=r["notes"],
                diff_summary=json.loads(r["diff_summary"]),
                timestamp=r["timestamp"],
            )
            for r in rows
        ]

    def compute_metrics(self) -> GovernanceMetrics:
        items = self.list_items()
        total = len(items)
        pending = sum(1 for i in items if i.status == ReviewStatus.PENDING_HUMAN_REVIEW)
        approved = sum(1 for i in items if i.status == ReviewStatus.APPROVED)
        modified = sum(1 for i in items if i.status == ReviewStatus.MODIFIED_AND_APPROVED)
        rejected = sum(1 for i in items if i.status == ReviewStatus.REJECTED)
        reviewed = approved + modified + rejected

        override_rate = round(((modified + rejected) / reviewed) * 100.0, 1) if reviewed else 0.0
        approval_rate = round(((approved + modified) / reviewed) * 100.0, 1) if reviewed else 0.0
        rejection_rate = round((rejected / reviewed) * 100.0, 1) if reviewed else 0.0
        avg_conf = round(sum(i.confidence_score for i in items) / total, 2) if total else 0.0
        total_redactions = sum(i.privacy_summary.total_redactions for i in items)

        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM hitl_audit_events WHERE event_type = 'OWASP_GUARDRAIL_BLOCKED'"
            ).fetchone()
            blocked_count = int(row["cnt"]) if row else 0

        return GovernanceMetrics(
            total_items=total,
            pending_count=pending,
            approved_unmodified_count=approved,
            modified_and_approved_count=modified,
            rejected_count=rejected,
            reviewed_total=reviewed,
            human_override_rate_pct=override_rate,
            approval_rate_pct=approval_rate,
            rejection_rate_pct=rejection_rate,
            avg_confidence_score=avg_conf,
            total_pii_redactions=total_redactions,
            blocked_prompt_injections=blocked_count,
        )

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> HITLQueueItem:
        return HITLQueueItem(
            item_id=row["item_id"],
            workflow_type=WorkflowType(row["workflow_type"]),
            title=row["title"],
            status=ReviewStatus(row["status"]),
            provider_used=row["provider_used"],
            model_used=row["model_used"],
            confidence_score=float(row["confidence_score"]),
            insufficient_context=bool(row["insufficient_context"]),
            requires_mandatory_human_review=bool(row["requires_mandatory_human_review"]),
            submitted_by=row["submitted_by"],
            input_excerpt=row["input_excerpt"],
            ai_original_payload=json.loads(row["ai_original_payload"]),
            human_final_payload=(
                json.loads(row["human_final_payload"]) if row["human_final_payload"] else None
            ),
            was_modified=bool(row["was_modified"]),
            modification_summary=json.loads(row["modification_summary"]),
            reviewer_id=row["reviewer_id"],
            reviewer_role=row["reviewer_role"],
            review_notes=row["review_notes"],
            privacy_summary=PrivacyRedactionSummary.model_validate_json(row["privacy_summary"]),
            guardrail_summary=GuardrailScanResult.model_validate_json(row["guardrail_summary"]),
            created_at=row["created_at"],
            reviewed_at=row["reviewed_at"],
        )
