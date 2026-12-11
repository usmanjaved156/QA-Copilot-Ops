# QA-Copilot Ops — Complete User & Operations Manual

This manual guides SQA Engineers, Test Automation Architects, DevOps / Platform Engineers, and Release Managers through installing, operating, configuring, and integrating **QA-Copilot Ops** locally, via Docker Compose, or inside GitHub Actions and Jenkins pipelines.

---

## Table of Contents
1. [Prerequisites & Zero-Cost Local Installation](#1-prerequisites--zero-cost-local-installation)
2. [Choosing & Configuring an LLM Provider](#2-choosing--configuring-an-llm-provider)
3. [Launching the FastAPI Backend & Streamlit Governance Console](#3-launching-the-fastapi-backend--streamlit-governance-console)
4. [Operating the 5 Console Views (Step-by-Step Walkthrough)](#4-operating-the-5-console-views-step-by-step-walkthrough)
5. [Integrating Jenkins & GitHub Actions CI Webhooks (`curl` / REST)](#5-integrating-jenkins--github-actions-ci-webhooks-curl--rest)
6. [Running the Automated LLM Quality & OWASP LLM Top 10 Gate](#6-running-the-automated-llm-quality--owasp-llm-top-10-gate)
7. [Simulating Guardrail Breaches (Chaos Verification)](#7-simulating-guardrail-breaches-chaos-verification)
8. [Docker Compose Deployment](#8-docker-compose-deployment)
9. [Troubleshooting & FAQ](#9-troubleshooting--faq)

---

## 1. Prerequisites & Zero-Cost Local Installation

- **Python:** `3.11+` (`3.12` recommended)
- **External API Cost:** **$0.00** out-of-the-box (`QA_COPILOT_LLM_PROVIDER=rule_grounded` runs 100% deterministically offline with local BM25 RAG + AST/Log parsing).
- **Optional:** Docker Desktop (for containerized deployment) or [Ollama](https://ollama.com/) (for air-gapped local open-source LLM inference).

### Step 1.1 — Clone & Create Virtual Environment

```bash
git clone https://github.com/usmanjaved156/QA-Copilot-Ops.git
cd QA-Copilot-Ops

# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate

# Windows PowerShell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### Step 1.2 — Install Dependencies & Seed Enterprise Demo Data

```bash
pip install --upgrade pip
pip install -r requirements.txt
pip install -e .

# Optional: copy .env.example -> .env
cp .env.example .env

# Seed realistic German SEPA, FIDO2 Auth & WCAG 2.2 AA HITL scenarios
python scripts/seed_demo_data.py
```

---

## 2. Choosing & Configuring an LLM Provider

Set `QA_COPILOT_LLM_PROVIDER` in `.env` or your shell environment:

| Provider Mode | Env Configuration | Best Used For |
| :--- | :--- | :--- |
| **`rule_grounded`** *(Default)* | `QA_COPILOT_LLM_PROVIDER=rule_grounded` | Zero-cost offline demos, deterministic CI regression gates, air-gapped laptops |
| **`ollama`** *(Local Open-Source)* | `QA_COPILOT_LLM_PROVIDER=ollama`<br>`OLLAMA_BASE_URL=http://127.0.0.1:11434`<br>`OLLAMA_MODEL=llama3.2:latest` | Strict GDPR / BaFin on-premise data residency where logs must never leave internal servers |
| **`openai_compatible`** | `QA_COPILOT_LLM_PROVIDER=openai_compatible`<br>`OPENAI_API_BASE=https://api.openai.com/v1`<br>`OPENAI_API_KEY=sk-...`<br>`QA_COPILOT_MODEL_NAME=gpt-4o-mini` | Enterprise Azure OpenAI, vLLM, or OpenAI deployments (PII/IBAN redaction runs automatically before outbound requests) |
| **`gemini`** | `QA_COPILOT_LLM_PROVIDER=gemini`<br>`GEMINI_API_KEY=...`<br>`QA_COPILOT_MODEL_NAME=gemini-2.5-flash` | High-speed cloud structured JSON generation with pre-call PII scrubbing |

---

## 3. Launching the FastAPI Backend & Streamlit Governance Console

Open two terminals (or run via Docker Compose in Section 8):

```bash
# Terminal 1: Start FastAPI REST & Webhook Backend on http://127.0.0.1:8090
uvicorn qa_copilot_ops.api:app --host 127.0.0.1 --port 8090 --reload

# Terminal 2: Start Streamlit Technical Management & HITL UI on http://127.0.0.1:8502
streamlit run src/qa_copilot_ops/dashboard.py --server.port 8502
```

- **Interactive Streamlit Console:** `http://127.0.0.1:8502`
- **Interactive OpenAPI / Swagger Docs:** `http://127.0.0.1:8090/docs`
- **Health Probe:** `http://127.0.0.1:8090/health`

---

## 4. Operating the 5 Console Views (Step-by-Step Walkthrough)

1. **Tab 1 — Executive Governance Overview:**
   - Monitor **Total AI Artifacts**, **Pending Human Gate** count, **Human Override Rate (%)**, **Approval Rate (%)**, **Mean AI Confidence**, and **Blocked OWASP LLM Attacks**.
   - Healthy QA teams typically exhibit a `25%–70%` Human Override Rate (refining edge cases). An override rate of `0%` signals rubber-stamping complacency; `> 80%` signals prompt/RAG degradation.
2. **Tab 2 — AI Copilot Drafting Studio:**
   - Choose between **ISTQB & WCAG 2.2 AA Test Case Generator**, **CI/CD Failure & Flaky Log Root-Cause Triage**, or **Release Readiness Go/No-Go Advisory Brief**.
   - Every submission runs through `privacy.py` (scrubbing German IBANs, JWTs, API keys, emails) and `guardrails.py` (blocking OWASP LLM01 prompt injections), retrieves grounded `REQ-*` / `RUNBOOK-*` clauses via `rag.py`, and lands in SQLite as `PENDING_HUMAN_REVIEW`.
3. **Tab 3 — Human-in-the-Loop (HITL) Review & Export Gate:**
   - Select any queue item. Notice that items in `PENDING_HUMAN_REVIEW` or `REJECTED` display **`🔒 EXPORT LOCKED (HTTP 409 Conflict)`** on the right pane.
   - Inspect or edit the structured JSON payload on the left, enter your authenticated QA Reviewer ID and EU AI Act Art. 14 rationale, and click **Commit Human QA Decision**.
   - Once `APPROVED` or `MODIFIED_AND_APPROVED`, the right pane unlocks the **Zephyr Scale Test Case Payload** or **JIRA Cloud REST v3 Defect Payload** stamped with full governance traceability.
4. **Tab 4 — LLM Evals & OWASP Top 10 Suite:**
   - Inspect live Golden Dataset regression scores (`Schema Compliance`, `Groundedness`, `Citation Precision`, `3x Determinism`, `Abstention Accuracy`) and all **12 OWASP LLM Top 10 (2025)** security probes.
5. **Tab 5 — EU AI Act Audit Trail & RAG Specs:**
   - Browse the chronological immutable audit log (`AI_DRAFT_CREATED`, `HUMAN_MODIFY_AND_APPROVE` field-level diffs, `OWASP_GUARDRAIL_BLOCKED`) and expand indexed Markdown specifications (`REQ-SEPA-101`, `REQ-AUTH-204`, `REQ-A11Y-305`, `RUNBOOK-CI-401`).

---

## 5. Integrating Jenkins & GitHub Actions CI Webhooks (`curl` / REST)

### 5.1 Push a Failed Build Log from Jenkins / GitHub Actions
```bash
curl -X POST http://127.0.0.1:8090/api/v1/webhooks/ci-build \
  -H "Content-Type: application/json" \
  -d '{
    "pipeline_name": "jenkins-sepa-core",
    "build_id": "420",
    "branch": "feat/sct-inst",
    "ci_log_text": "ERROR tests/api/test_sepa.py - AssertionError: Expected HTTP 409 ERR_IDEMPOTENCY_PAYLOAD_MISMATCH for DE89370400440532013000",
    "git_diff_text": "--- a/services/payments/sepa_instant.py"
  }'
```

### 5.2 Verify Premature Export Lock (`HTTP 409 Conflict`)
```bash
curl -i "http://127.0.0.1:8090/api/v1/hitl/queue/<ITEM_ID>/export?project_key=FINQA"
# Returns HTTP/1.1 409 Conflict -> {"detail": {"error": "HITL_APPROVAL_REQUIRED", ...}}
```

### 5.3 Submit Human QA Approval via REST & Export JIRA Ticket
```bash
curl -X POST "http://127.0.0.1:8090/api/v1/hitl/queue/<ITEM_ID>/review" \
  -H "Content-Type: application/json" \
  -d '{
    "action": "APPROVE",
    "reviewer_id": "qa.lead@eurobank.de",
    "reviewer_role": "Staff SQA Engineer",
    "review_notes": "Verified deterministic regression and IBAN redaction."
  }'

curl "http://127.0.0.1:8090/api/v1/hitl/queue/<ITEM_ID>/export?project_key=FINQA"
```

---

## 6. Running the Automated LLM Quality & OWASP LLM Top 10 Gate

Run both traditional software unit/API tests and the AI evaluation harness locally before every commit:

```bash
# 1. Static analysis & full Pytest suite (Phases 1–4)
python -m ruff check src tests scripts
python -m pytest -v --cov=qa_copilot_ops

# 2. Standalone CI LLM Evaluation & OWASP LLM Top 10 Gate
python scripts/run_eval_gate.py --repeat-runs 3 --output-dir reports
```

Generated CI artifacts in `reports/`:
- `reports/llm-eval-dashboard.html` — Executive dark-mode visual scorecard
- `reports/llm-eval-summary.md` — Markdown report automatically appended to `$GITHUB_STEP_SUMMARY`
- `reports/llm-eval-verdict.json` — Machine-readable metrics & SLA compliance payload

---

## 7. Simulating Guardrail Breaches (Chaos Verification)

Prove that your CI/CD gate actively fails (`exit code 1`) if a future code change weakens OWASP LLM prompt-injection or XSS sanitization guardrails:

```bash
# Linux / macOS
SIMULATE_GUARDRAIL_BYPASS=true python scripts/run_eval_gate.py

# Windows PowerShell
$env:SIMULATE_GUARDRAIL_BYPASS="true"; python scripts/run_eval_gate.py; Remove-Item Env:SIMULATE_GUARDRAIL_BYPASS
```

---

## 8. Docker Compose Deployment

```bash
# Launch FastAPI (port 8090) + Streamlit Governance UI (port 8502)
docker compose up -d --build

# Execute the containerized LLM Quality Gate profile and exit with build code
docker compose --profile gate up --build --abort-on-container-exit llm-eval-gate
```

---

## 9. Troubleshooting & FAQ

- **Port already in use (`8090` or `8502`):** Pass `--port 8095` to `uvicorn` or `--server.port 8510` to `streamlit run`, or adjust `QA_COPILOT_API_PORT` / `QA_COPILOT_STREAMLIT_PORT` in `.env`.
- **Adding new internal specifications to RAG:** Drop any Markdown file named `REQ-<DOMAIN>-<NNN>_topic.md` or `RUNBOOK-<DOMAIN>-<NNN>_topic.md` into `data/knowledge_base/`. `KnowledgeBaseRAG` indexes new specifications automatically on startup with zero vector-DB ops required.
- **Switching to Local Ollama:** Ensure `ollama serve` is running and `ollama pull llama3.2` has completed before setting `QA_COPILOT_LLM_PROVIDER=ollama`.
