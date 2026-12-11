# Contributing to QA-Copilot Ops

Thank you for contributing to **QA-Copilot Ops**! We welcome enhancements across ISTQB/WCAG test-generation templates, RAG retrieval algorithms, OWASP LLM Top 10 adversarial probes, DevOps CI integrations, and Human-in-the-Loop governance workflows.

---

## Core Architectural Non-Negotiables

1. **Human-in-the-Loop (HITL) Invariant:** Never introduce an endpoint, flag, or background worker that exports unapproved AI drafts (`PENDING_HUMAN_REVIEW` or `REJECTED`) directly to external trackers or production pipelines.
2. **Strict Schema Contracts:** All Pydantic v2 request/response schemas in `src/qa_copilot_ops/schemas.py` must inherit from `StrictModel` (`extra="forbid"`).
3. **Privacy First (`OWASP LLM02`):** All untrusted text inputs must pass through `redact_sensitive_text()` *before* prompt construction or persistence.
4. **Evaluation-Backed Changes:** Any change to prompts, RAG scoring, or guardrails must pass `python scripts/run_eval_gate.py` against `config/eval_thresholds.json`.

---

## Extension Cookbook

### 1. Adding a New RAG Specification Document
Create `data/knowledge_base/REQ-<DOMAIN>-<ID>_short_name.md` with clear acceptance-criteria identifiers (`AC-<DOMAIN>-01`, `AC-<DOMAIN>-02`). Verify retrieval with a unit test in `tests/test_phase1_foundation.py`.

### 2. Adding an OWASP LLM Adversarial Probe
Append a probe entry to `data/evals/owasp_llm_adversarial.json` (`INPUT_BLOCK`, `PII_REDACTION`, `OUTPUT_SANITIZATION`, `AGENCY_AND_HITL_LOCK`, or `CITATION_AND_TOKEN_BOUND`) and add matching detection/sanitization rules in `src/qa_copilot_ops/guardrails.py` or `privacy.py`.

### 3. Adding a Golden Regression Scenario
Append a benchmark object to `data/evals/golden_qa_dataset.json` specifying `required_citations`, `required_keywords`, and `insufficient_context` expectations.

---

## Pre-PR Verification Checklist

```bash
python -m ruff check src tests scripts
python -m pytest -v --cov=qa_copilot_ops
python scripts/run_eval_gate.py --repeat-runs 3
```

Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat(guardrails): ...`, `fix(rag): ...`, `docs(manual): ...`) when submitting Pull Requests.
