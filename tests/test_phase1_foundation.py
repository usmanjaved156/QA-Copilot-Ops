"""Phase 1 verification tests: project configuration, blueprint docs, and RAG retrieval."""

from __future__ import annotations

from qa_copilot_ops.config import PROJECT_ROOT, Settings
from qa_copilot_ops.rag import KnowledgeBaseRAG


def test_settings_defaults_are_deterministic_and_zero_cost() -> None:
    settings = Settings.from_env()
    assert settings.llm_provider == "rule_grounded"
    assert settings.temperature == 0.0
    assert settings.max_input_chars >= 4000
    assert settings.simulate_guardrail_bypass is False


def test_phase1_knowledge_guides_and_samples_exist() -> None:
    assert (PROJECT_ROOT / "docs" / "BASE_KNOWLEDGE_GUIDE.md").exists()
    assert (PROJECT_ROOT / "docs" / "ARCHITECTURE_BLUEPRINT.md").exists()
    assert (PROJECT_ROOT / "data" / "samples" / "sample_jenkins_failure.log").exists()
    assert (PROJECT_ROOT / "data" / "samples" / "sample_git_diff.patch").exists()


def test_rag_retrieves_grounded_sepa_and_a11y_requirements() -> None:
    rag = KnowledgeBaseRAG()
    assert {"REQ-SEPA-101", "REQ-AUTH-204", "REQ-A11Y-305", "RUNBOOK-CI-401"} <= rag.known_doc_ids

    sepa_hits = rag.retrieve("SEPA instant transfer 15000 EUR limit Idempotency-Key IBAN Mod-97")
    assert sepa_hits, "Expected RAG matches for SEPA instant transfer query"
    assert sepa_hits[0].doc_id == "REQ-SEPA-101"
    assert "AC-SEPA-01" in sepa_hits[0].matched_clauses

    a11y_hits = rag.retrieve("WCAG 2.2 AA payment modal keyboard focus trap contrast role alert")
    assert a11y_hits
    assert a11y_hits[0].doc_id == "REQ-A11Y-305"


def test_rag_abstains_on_unrelated_out_of_scope_query() -> None:
    rag = KnowledgeBaseRAG()
    hits = rag.retrieve("quantum Mars rover orbital trajectory fuel mixture", min_score=1.5)
    assert hits == []
