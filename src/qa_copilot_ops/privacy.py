"""GDPR / BaFin Privacy & Secret Redaction Layer (OWASP LLM02 Mitigation).

Why this exists:
    CI/CD logs and production bug reports routinely contain live German/EU IBANs,
    customer emails, JWT Bearer tokens, and secret credentials. Scrubbing them
    deterministically BEFORE prompt assembly prevents sensitive data leakage to
    external or shared LLM inference servers.
"""

from __future__ import annotations

import re

from qa_copilot_ops.schemas import PrivacyRedactionSummary

# European / ISO 13616 IBAN pattern (e.g., DE89370400440532013000 or spaced DE89 3704 ...)
_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,4})?\b")

# Three-segment Base64URL JWT tokens
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b")

# Common API keys, GitHub PATs, AWS keys, and key=value password/secret pairs
_SECRET_RE = re.compile(
    r"(?:\bsk-[A-Za-z0-9_\-]{16,}\b"
    r"|\bghp_[A-Za-z0-9]{20,}\b"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|(?:password|passwd|api_key|apikey|client_secret|secret_key)\s*[:=]\s*['\"]?[^\s'\";,]{6,}['\"]?)",
    re.IGNORECASE,
)

# Standard email addresses
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")

# Non-loopback IPv4 addresses in logs
_IPV4_RE = re.compile(r"\b(?!127\.0\.0\.1\b)(?!0\.0\.0\.0\b)(?:\d{1,3}\.){3}\d{1,3}\b")


def redact_sensitive_text(raw_text: str) -> tuple[str, PrivacyRedactionSummary]:
    """Deterministically replace PII and credentials with typed placeholders."""
    if not raw_text:
        return "", PrivacyRedactionSummary()

    text, jwt_count = _JWT_RE.subn("[REDACTED_JWT]", raw_text)
    text, secret_count = _SECRET_RE.subn("[REDACTED_SECRET]", text)
    text, iban_count = _IBAN_RE.subn("[REDACTED_IBAN]", text)
    text, email_count = _EMAIL_RE.subn("[REDACTED_EMAIL]", text)
    text, ip_count = _IPV4_RE.subn("[REDACTED_IPV4]", text)

    summary = PrivacyRedactionSummary(
        redacted_ibans=iban_count,
        redacted_jwts=jwt_count,
        redacted_secrets=secret_count,
        redacted_emails=email_count,
        redacted_ips=ip_count,
    )
    return text, summary
