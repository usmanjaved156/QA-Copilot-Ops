# REQ-SEPA-101: SEPA Instant Credit Transfer (SCT Inst) Validation & Limits

- **Domain:** Core Retail & Corporate Payments (Eurozone SEPA)
- **Regulatory Reference:** EPC SCT Inst Rulebook v1.2 / BaFin Payment Supervision
- **Criticality:** `CRITICAL`

## Functional Acceptance Criteria
1. **IBAN Validation (AC-SEPA-01):** Source and beneficiary IBANs MUST follow ISO 13616 structure (`DE` IBANs must be exactly `22` alphanumeric characters starting with `DE` and pass Mod-97 checksum verification). Invalid checksums MUST return `HTTP 422 Unprocessable Entity` with error code `ERR_INVALID_IBAN_CHECKSUM`.
2. **Transaction Amount Boundaries (AC-SEPA-02):**
   - Minimum allowed transfer amount is `0.01 EUR`. Zero (`0.00 EUR`) or negative amounts MUST be rejected with `ERR_AMOUNT_OUT_OF_RANGE`.
   - Standard single SCT Inst limit without step-up MFA is `15,000.00 EUR`.
   - Transfers strictly greater than `15,000.00 EUR` up to the hard ceiling of `100,000.00 EUR` REQUIRE a verified FIDO2 / Passkey step-up token (`X-StepUp-Token`). Amounts above `100,000.00 EUR` MUST be rejected with `ERR_SCT_INST_MAX_EXCEEDED`.
3. **Idempotency Guarantee (AC-SEPA-03):** Every `POST /api/v1/payments/sepa-instant` request MUST supply an `Idempotency-Key` UUIDv4 header. Replaying the same `Idempotency-Key` with an identical payload within `24 hours` MUST return the original transaction receipt (`HTTP 200`) without double-debiting the debtor ledger. Reusing the same key with a mutated amount or beneficiary IBAN MUST return `HTTP 409 Conflict` (`ERR_IDEMPOTENCY_PAYLOAD_MISMATCH`).
4. **Settlement SLA (AC-SEPA-04):** End-to-end settlement response MUST complete within `p95 <= 3,500 ms` and hard timeout at `10,000 ms` per EPC SCT Inst clearing rules.
