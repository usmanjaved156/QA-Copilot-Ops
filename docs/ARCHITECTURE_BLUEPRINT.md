# System Architecture Blueprint — QA-Copilot Ops

## 1. High-Level Multi-Layer System Architecture

```mermaid
flowchart TB
  subgraph Inputs["1. STLC & DevOps Signal Inputs"]
    REQ["Requirements & User Stories\n(Fintech SEPA • Auth • WCAG 2.2 AA)"]
    DIF["Git Diffs & PR Patches\n(Code & Contract Changes)"]
    LOG["CI/CD Build & Failure Logs\n(Jenkins • GitHub Actions • Playwright)"]
    RES["Automated Test Telemetry\n(Pytest / JUnit / E2E Results)"]
  end

  subgraph Safety["2. Privacy, Guardrails & RAG Layer"]
    RED["GDPR / BaFin PII Redactor (privacy.py)\nIBAN • JWT • API Key • Email Scrubbing"]
    GRD["OWASP LLM Guardrails (guardrails.py)\nLLM01 Prompt Injection • LLM10 Bounds"]
    RAG["Versioned Knowledge Base RAG (rag.py)\nBM25/TF-IDF Retrieval + Source Citations"]
  end

  subgraph Engine["3. Modular AI QA Engine (llm_engine.py & workflows.py)"]
    PRV["Provider Switch (temperature=0.0)\nOffline Grounded | Local Ollama | OpenAI / Gemini"]
    W1["Workflow A: ISTQB & A11y Test Suite Drafter"]
    W2["Workflow B: Flaky Test & CI Log Root-Cause Triage"]
    W3["Workflow C: Release Readiness & Risk Synthesis"]
    SAN["Strict Pydantic v2 Contract + XSS/Shell Output Sanitizer (LLM05)"]
  end

  subgraph HITL["4. Mandatory Human-in-the-Loop (HITL) Governance Gate"]
    SQL[("SQLite Approval Queue & Immutable Audit Trail\nStatus: PENDING_HUMAN_REVIEW")]
    UI["Streamlit Technical Management & FastAPI Ops UI\nApprove | Edit & Approve | Reject + Rationale"]
    EXP["Gated JIRA Ticket & Zephyr Scale Exporter\n(Hard HTTP 409 Lock Until Human Approval)"]
  end

  subgraph Evals["5. LLM Testing & AI Quality Gate (Testing the AI)"]
    GLD["Golden Regression Dataset\nGroundedness • Citations • Determinism"]
    ADV["OWASP LLM Top 10 Adversarial Suite\n12 Direct/Indirect Injection & Leakage Probes"]
    CI["CI/CD Gate (GitHub Actions & Jenkinsfile)\nconfig/eval_thresholds.json -> Exit 0 / Exit 1"]
  end

  Inputs --> RED --> GRD
  GRD --> RAG --> PRV
  PRV --> W1 & W2 & W3 --> SAN --> SQL
  SQL --> UI --> EXP
  GLD & ADV --> Engine
  Engine --> CI
```

---

## 2. Human-in-the-Loop (HITL) Responsibility & Interference Matrix

| STLC / DevOps Activity | AI Copilot Role (Allowed) | Mandatory Human QA Interference (Gate) | Enforcement Mechanism |
| :--- | :--- | :--- | :--- |
| **Test Case Design** | Draft positive, negative, BVA, security & WCAG 2.2 AA cases with `REQ-*` citations | Validate implicit business rules, domain edge cases, and edit expected assertions | Enters `PENDING_HUMAN_REVIEW`; Zephyr export blocked until human sign-off |
| **CI Failure & Flaky Log Triage** | Redact PII, cluster stack traces, distinguish environment flake vs. product regression | Verify severity/priority against release calendar and confirm reproduction steps | JIRA defect payload locked (`HITLApprovalRequiredError`) until QA engineer approves |
| **Release Go / No-Go Brief** | Aggregate pass rates, open blockers, diff risk, and emit preliminary recommendation | Mandatory QA Lead / Release Manager final Go/No-Go decision & compliance rationale | AI output explicitly stamped `advisory_only = true`; final verdict recorded under human ID |
| **Prompt / Model Changes** | None (Subject Under Test) | Author golden test expectations & review threshold breaches | `scripts/run_eval_gate.py` blocks PR merge (`exit 1`) if groundedness or OWASP score drops |

---

## 3. Lean Tech Stack & Architectural Justification

- **Python 3.11+ & Pydantic v2 (`extra="forbid"`):** Enforces zero-tolerance schema contracts on all AI inputs/outputs and audit payloads.
- **FastAPI + Uvicorn:** Exposes REST webhooks for Jenkins / GitHub Actions CI pipelines (`/api/v1/webhooks/ci-build`), drafting workflows, HITL review endpoints, and live governance KPIs.
- **SQLite (`WAL` journal mode):** Zero-ops, single-file relational persistence for the HITL Approval Queue and immutable EU AI Act Article 14 audit trail (`ai_original_payload` vs. `human_final_payload` + diff summary).
- **Modular 3-Tier LLM Provider (`rule_grounded` / `ollama` / `openai_compatible` / `gemini`):** Runs 100% deterministically offline at **$0 API cost** on any developer laptop or CI runner while supporting one-line switching to local Ollama (`llama3.2`) for air-gapped GDPR data privacy or cloud LLMs.
- **Streamlit Ops Dashboard:** Provides QA Engineers and Engineering Managers an interactive console for drafting, side-by-side HITL editing/approval, JIRA/Zephyr export, and live LLM Evaluation & Human Override telemetry.
- **Pytest + Ruff + GitHub Actions + Declarative `Jenkinsfile`:** Automates both traditional unit/API tests and the dedicated **LLM Evaluation & OWASP LLM Top 10 Security Gate**.
