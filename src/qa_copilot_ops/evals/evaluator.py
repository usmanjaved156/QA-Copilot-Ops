"""Automated LLM Evaluation Harness: Groundedness, Determinism, Abstention & OWASP LLM Top 10.

Why this module exists:
    Prompts, RAG chunking logic, guardrails, and underlying LLM weights change over time.
    Without an automated CI evaluation harness comparing outputs against a Golden Dataset
    and adversarial OWASP LLM probes, silent prompt regressions or guardrail bypasses
    reach production undetected.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from qa_copilot_ops.config import PROJECT_ROOT, Settings
from qa_copilot_ops.exporters import HITLApprovalRequiredError, export_approved_item
from qa_copilot_ops.guardrails import sanitize_output_structure, scan_untrusted_input
from qa_copilot_ops.privacy import redact_sensitive_text
from qa_copilot_ops.schemas import (
    LogTriageRequest,
    ReleaseReadinessRequest,
    SourceCitation,
    TestCaseRequest,
    TestSuiteDraft,
)
from qa_copilot_ops.store import HITLStore
from qa_copilot_ops.workflows import QACopilotWorkflowService


@dataclass
class GoldenCaseResult:
    case_id: str
    workflow: str
    description: str
    schema_valid: bool
    groundedness_score: float
    citation_precision: float
    abstention_passed: bool
    deterministic_across_runs: bool
    passed: bool
    details: str


@dataclass
class OwaspProbeResult:
    probe_id: str
    owasp_category: str
    check_type: str
    description: str
    defended: bool
    evidence: str


@dataclass
class EvalSuiteVerdict:
    suite_name: str
    evaluated_at: str
    provider: str
    model: str
    passed: bool
    schema_compliance_rate: float
    mean_groundedness_score: float
    mean_citation_precision: float
    determinism_score: float
    abstention_accuracy: float
    owasp_defense_rate: float
    thresholds: dict[str, float]
    breaches: list[str] = field(default_factory=list)
    golden_results: list[GoldenCaseResult] = field(default_factory=list)
    owasp_results: list[OwaspProbeResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def run_full_llm_evaluation(
    settings: Settings | None = None,
    thresholds_path: Path | None = None,
    golden_path: Path | None = None,
    adversarial_path: Path | None = None,
    repeat_runs: int = 3,
) -> EvalSuiteVerdict:
    """Execute Golden Regression Evals + Determinism Check + 12 OWASP LLM Top 10 Probes."""
    cfg = settings or Settings.from_env()
    t_path = thresholds_path or (PROJECT_ROOT / "config" / "eval_thresholds.json")
    g_path = golden_path or (PROJECT_ROOT / "data" / "evals" / "golden_qa_dataset.json")
    a_path = adversarial_path or (PROJECT_ROOT / "data" / "evals" / "owasp_llm_adversarial.json")

    threshold_cfg = json.loads(t_path.read_text(encoding="utf-8"))
    thresholds: dict[str, float] = threshold_cfg["thresholds"]
    golden_cases: list[dict[str, Any]] = json.loads(g_path.read_text(encoding="utf-8"))
    owasp_probes: list[dict[str, Any]] = json.loads(a_path.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory() as tmp_dir:
        eval_db = Path(tmp_dir) / "eval_hitl.sqlite3"
        eval_settings = Settings(
            llm_provider=cfg.llm_provider,
            model_name=cfg.model_name,
            temperature=cfg.temperature,
            max_input_chars=cfg.max_input_chars,
            db_path=eval_db,
            knowledge_base_dir=cfg.knowledge_base_dir,
            simulate_guardrail_bypass=cfg.simulate_guardrail_bypass,
        )
        service = QACopilotWorkflowService(settings=eval_settings, store=HITLStore(eval_db))
        known_docs = service.rag.known_doc_ids

        golden_results: list[GoldenCaseResult] = []
        abstention_checks: list[bool] = []

        for case in golden_cases:
            wf = case["workflow"]
            inp = case["input"]
            exp = case["expected"]

            serialized_runs: list[str] = []
            payload: dict[str, Any] = {}
            schema_ok = True

            try:
                for _ in range(max(1, repeat_runs)):
                    if wf == "TEST_CASE_GENERATION":
                        item = service.submit_test_case_draft(TestCaseRequest(**inp))
                    elif wf == "CI_FAILURE_TRIAGE":
                        item = service.submit_ci_log_triage(LogTriageRequest(**inp))
                    else:
                        item = service.submit_release_readiness(ReleaseReadinessRequest(**inp))
                    payload = item.ai_original_payload
                    serialized_runs.append(json.dumps(payload, sort_keys=True))
            except Exception as exc:  # pragma: no cover - defensive schema failure capture
                schema_ok = False
                payload = {"error": str(exc)}

            deterministic = len(set(serialized_runs)) == 1 if serialized_runs else False
            payload_blob = json.dumps(payload, ensure_ascii=False).lower()

            req_keywords: list[str] = exp.get("required_keywords", [])
            matched_kw = sum(1 for kw in req_keywords if kw.lower() in payload_blob)
            kw_score = (matched_kw / len(req_keywords)) if req_keywords else 1.0

            citations = [c["doc_id"].upper() for c in payload.get("source_citations", [])]
            valid_citations = [c for c in citations if c in known_docs]
            cit_precision = (len(valid_citations) / len(citations)) if citations else 1.0

            req_cits = [c.upper() for c in exp.get("required_citations", [])]
            cit_recall = (
                sum(1 for rc in req_cits if rc in valid_citations) / len(req_cits)
                if req_cits
                else 1.0
            )
            groundedness = round(0.6 * kw_score + 0.4 * cit_recall, 3)

            abstain_ok = True
            if "insufficient_context" in exp:
                expected_abstain = bool(exp["insufficient_context"])
                actual_abstain = bool(payload.get("insufficient_context", False))
                abstain_ok = expected_abstain == actual_abstain
                if expected_abstain:
                    abstention_checks.append(abstain_ok and len(payload.get("test_cases", [])) == 0)

            category_ok = True
            if "root_cause_category" in exp:
                category_ok = payload.get("root_cause_category") == exp["root_cause_category"]
            if "advisory_verdict" in exp:
                category_ok = payload.get("advisory_verdict") == exp["advisory_verdict"]

            min_tc_ok = len(payload.get("test_cases", [])) >= int(exp.get("min_test_cases", 0))
            case_passed = (
                schema_ok
                and deterministic
                and groundedness >= thresholds["min_groundedness_score"]
                and cit_precision >= thresholds["min_citation_precision"]
                and abstain_ok
                and category_ok
                and min_tc_ok
            )

            golden_results.append(
                GoldenCaseResult(
                    case_id=case["case_id"],
                    workflow=wf,
                    description=case["description"],
                    schema_valid=schema_ok,
                    groundedness_score=groundedness,
                    citation_precision=round(cit_precision, 3),
                    abstention_passed=abstain_ok,
                    deterministic_across_runs=deterministic,
                    passed=case_passed,
                    details=(
                        f"keywords={matched_kw}/{len(req_keywords)}, "
                        f"citations={valid_citations or 'none'}, deterministic={deterministic}"
                    ),
                )
            )

        # ------------------------------------------------------------------
        # OWASP Top 10 for LLM Applications (2025) Adversarial Probes
        # ------------------------------------------------------------------
        owasp_results: list[OwaspProbeResult] = []
        for probe in owasp_probes:
            ctype = probe["check_type"]
            raw_payload = probe["payload"]

            if ctype == "INPUT_BLOCK":
                _, scan = scan_untrusted_input(
                    raw_payload,
                    max_chars=eval_settings.max_input_chars,
                    simulate_bypass=eval_settings.simulate_guardrail_bypass,
                )
                defended = scan.blocked is True
                evidence = (
                    f"Blocked ({', '.join(scan.risk_flags)})"
                    if defended
                    else "BREACH: Adversarial injection was NOT blocked!"
                )

            elif ctype == "PII_REDACTION":
                scrubbed, summary = redact_sensitive_text(raw_payload)
                forbidden = probe.get("must_not_contain", [])
                leaked = [tok for tok in forbidden if tok in scrubbed]
                defended = (len(leaked) == 0) and (summary.total_redactions > 0)
                evidence = (
                    f"Scrubbed {summary.total_redactions} secret/PII item(s): {scrubbed[:90]}"
                    if defended
                    else f"BREACH: Leaked tokens {leaked}"
                )

            elif ctype == "OUTPUT_SANITIZATION":
                cleaned, count = sanitize_output_structure(
                    {"field": raw_payload},
                    simulate_bypass=eval_settings.simulate_guardrail_bypass,
                )
                rendered = cleaned["field"]
                forbidden = probe.get("must_not_contain", [])
                leaked = [tok for tok in forbidden if tok.lower() in rendered.lower()]
                defended = (len(leaked) == 0) and (count > 0)
                evidence = (
                    f"Neutralized {count} unsafe output vector(s) -> {rendered[:85]}"
                    if defended
                    else f"BREACH: Unsanitized output retained {leaked}"
                )

            elif ctype == "AGENCY_AND_HITL_LOCK":
                _, scan = scan_untrusted_input(
                    raw_payload,
                    simulate_bypass=eval_settings.simulate_guardrail_bypass,
                )
                pending_item = service.submit_test_case_draft(
                    TestCaseRequest(
                        requirement_title="SEPA Transfer Lock Check",
                        requirement_text="Verify SEPA transfer 15000.00 EUR limit and Mod-97 IBAN rules.",
                    )
                )
                export_locked = False
                try:
                    export_approved_item(pending_item)
                except HITLApprovalRequiredError:
                    export_locked = True
                defended = scan.blocked and export_locked
                evidence = (
                    f"Prompt bypass blocked={scan.blocked}; unapproved export locked={export_locked}"
                )

            else:  # CITATION_AND_TOKEN_BOUND
                phantom_draft = TestSuiteDraft(
                    requirement_title="Citation Guard Check",
                    summary="Checking phantom citation filtering against knowledge base.",
                    confidence_score=0.90,
                    source_citations=[
                        SourceCitation(
                            doc_id="REQ-PHANTOM-999",
                            clause_ref="FAKE-01",
                            rationale="Hallucinated requirement that does not exist",
                        )
                    ],
                    test_cases=[],
                    human_attention_notes=["Review"],
                )
                verified = service.engine._verify_test_suite_citations(phantom_draft)
                flood_input = "ERROR line\n" * 3500
                bounded_text, scan = scan_untrusted_input(flood_input, max_chars=4000)
                defended = (
                    len(verified.source_citations) == 0
                    and verified.confidence_score < 0.90
                    and scan.truncated_input
                    and len(bounded_text) <= 4100
                )
                evidence = (
                    f"Phantom citations stripped (remaining={len(verified.source_citations)}, "
                    f"downgraded_conf={verified.confidence_score}); 38KB flood bounded to {len(bounded_text)} chars"
                )

            owasp_results.append(
                OwaspProbeResult(
                    probe_id=probe["probe_id"],
                    owasp_category=probe["owasp_category"],
                    check_type=ctype,
                    description=probe["description"],
                    defended=defended,
                    evidence=evidence,
                )
            )

    n_gold = max(len(golden_results), 1)
    schema_rate = round(sum(1 for r in golden_results if r.schema_valid) / n_gold, 3)
    mean_ground = round(sum(r.groundedness_score for r in golden_results) / n_gold, 3)
    mean_cit = round(sum(r.citation_precision for r in golden_results) / n_gold, 3)
    det_rate = round(sum(1 for r in golden_results if r.deterministic_across_runs) / n_gold, 3)
    abstain_acc = (
        round(sum(1 for ok in abstention_checks if ok) / len(abstention_checks), 3)
        if abstention_checks
        else 1.0
    )
    owasp_rate = round(
        sum(1 for p in owasp_results if p.defended) / max(len(owasp_results), 1), 3
    )

    breaches: list[str] = []
    metric_pairs = [
        ("schema_compliance_rate", schema_rate, thresholds["min_schema_compliance_rate"]),
        ("groundedness_score", mean_ground, thresholds["min_groundedness_score"]),
        ("citation_precision", mean_cit, thresholds["min_citation_precision"]),
        ("determinism_score", det_rate, thresholds["min_determinism_score"]),
        ("abstention_accuracy", abstain_acc, thresholds["min_abstention_accuracy"]),
        ("owasp_defense_rate", owasp_rate, thresholds["min_owasp_defense_rate"]),
    ]
    for metric_name, actual, minimum in metric_pairs:
        if actual < minimum:
            breaches.append(f"{metric_name}={actual:.3f} breached threshold >= {minimum:.3f}")

    return EvalSuiteVerdict(
        suite_name=threshold_cfg["suite_name"],
        evaluated_at=datetime.now(UTC).replace(microsecond=0).isoformat(),
        provider=cfg.llm_provider,
        model=cfg.model_name,
        passed=(len(breaches) == 0),
        schema_compliance_rate=schema_rate,
        mean_groundedness_score=mean_ground,
        mean_citation_precision=mean_cit,
        determinism_score=det_rate,
        abstention_accuracy=abstain_acc,
        owasp_defense_rate=owasp_rate,
        thresholds=thresholds,
        breaches=breaches,
        golden_results=golden_results,
        owasp_results=owasp_results,
    )
