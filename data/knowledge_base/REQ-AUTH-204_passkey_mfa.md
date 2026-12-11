# REQ-AUTH-204: FIDO2 Passkey Step-Up MFA & Session Lockout Policy

- **Domain:** Identity, Authentication & Fraud Prevention
- **Regulatory Reference:** PSD2 Strong Customer Authentication (SCA) / OWASP ASVS v4.0 L2
- **Criticality:** `HIGH`

## Functional & Security Acceptance Criteria
1. **Step-Up Challenge Binding (AC-AUTH-01):** WebAuthn / FIDO2 step-up challenges MUST expire after `120 seconds` and bind cryptographically to both `transaction_amount` and `beneficiary_iban` (Dynamic Linking under PSD2 RTS Art. 5).
2. **Brute-Force & Replay Lockout (AC-AUTH-02):** After `5` consecutive failed step-up verification attempts within a `15-minute` sliding window, the session MUST be revoked (`HTTP 423 Locked`, `ERR_SCA_LOCKED`) and trigger a high-priority fraud audit event.
3. **JWT Hygiene (AC-AUTH-03):** Access tokens MUST reject `alg: none` and unsigned headers (`HTTP 401 Unauthorized`), enforce `exp` <= `900 seconds`, and rotate refresh tokens on single use.
