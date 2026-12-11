# RUNBOOK-CI-401: CI/CD Failure & Flaky Playwright / API Triage Runbook

- **Domain:** DevOps Pipeline Reliability & Automated Defect Triage
- **Owner:** Staff QA & Platform Engineering
- **Criticality:** `MEDIUM`

## Root-Cause Classification Rules
1. **`PRODUCT_DEFECT` (True Regression):** Deterministic assertion failure (`AssertionError: expected status 422 but received 200`, `ERR_IDEMPOTENCY_PAYLOAD_MISMATCH` missing, `axe-core` WCAG `color-contrast` or `aria-dialog-name` violation, or unhandled `500 Internal Server Error` / `NullPointerException` / `KeyError` introduced in recent Git diff). Action: Draft `HIGH`/`CRITICAL` JIRA defect linked to offending commit/file.
2. **`FLAKY_TEST_AUTOMATION` (Test Synchronization / Locator Instability):** Intermittent `TimeoutError: Locator.click: Timeout 30000ms exceeded`, hard-coded `time.sleep` race, stale dynamic DOM selector (`nth-child`), or unawaited network response where retry succeeds without product code failure. Action: Quarantine/fix test synchronization using Playwright web-first assertions (`expect(locator).toBeVisible()`); do NOT block release as a product bug unless reproducible against clean state.
3. **`ENVIRONMENT_OR_INFRA` (Pipeline / Ephemeral Infra Fault):** `ECONNREFUSED 127.0.0.1:5432`, Docker registry `429 Too Many Requests`, expired staging TLS certificate, DNS lookup timeout, or runner disk exhaustion (`No space left on device`). Action: Route to DevOps/Platform queue and re-trigger pipeline after infra health check.
4. **`SECURITY_OR_COMPLIANCE_BLOCKER`:** Failed OWASP API/LLM probe, leaked secret in logs, or BFSG/WCAG Level AA critical blocker on core payment journey. Action: Automatic `NO_GO` advisory until human Security/QA Lead signs off remediation.
