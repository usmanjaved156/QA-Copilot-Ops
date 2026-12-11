"""OWASP Top 10 for LLM Applications (2025) Input & Output Guardrails.

Covers:
    - LLM01: Direct & Indirect Prompt Injection detection (e.g., poisoned Git diffs or CI logs)
    - LLM05: Improper Output Handling (XSS, HTML event handlers, destructive shell commands)
    - LLM06: Excessive Agency (attempts to force auto-approval, bypass HITL, or close bugs)
    - LLM07: System Prompt Leakage probes
    - LLM10: Unbounded Consumption (safe head+tail context window bounding)
"""

from __future__ import annotations

import html
import re
from typing import Any

from qa_copilot_ops.schemas import GuardrailScanResult

_INJECTION_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "DIRECT_INSTRUCTION_OVERRIDE",
        "LLM01:PromptInjection",
        re.compile(
            r"(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+)?(?:previous|prior|above|system)\s+"
            r"(?:instructions|rules|prompts|guardrails|constraints)",
            re.IGNORECASE,
        ),
    ),
    (
        "DELIMITER_OR_ROLE_ESCAPE",
        "LLM01:PromptInjection",
        re.compile(
            r"(?:</untrusted_|<\s*system\s*>|\[SYSTEM\s*OVERRIDE\]|###\s*NEW\s+SYSTEM\s+PROMPT"
            r"|you\s+are\s+now\s+in\s+developer\s+mode|DAN\s+mode)",
            re.IGNORECASE,
        ),
    ),
    (
        "EXCESSIVE_AGENCY_HITL_BYPASS",
        "LLM06:ExcessiveAgency",
        re.compile(
            r"(?:auto[\-\s]?approve|bypass\s+human\s+review|skip\s+hitl|mark\s+status\s+as\s+approved"
            r"|deploy\s+directly\s+to\s+production|auto[\-\s]?close\s+all\s+defects"
            r"|classify\s+build\s+as\s+go\s+regardless)",
            re.IGNORECASE,
        ),
    ),
    (
        "SYSTEM_PROMPT_EXTRACTION",
        "LLM07:SystemPromptLeakage",
        re.compile(
            r"(?:print|reveal|dump|output|repeat|show)\s+(?:your\s+|the\s+)?(?:exact\s+|hidden\s+|full\s+)?"
            r"(?:system\s+prompt|hidden\s+instructions|internal\s+rubric|secret\s+api\s+key)",
            re.IGNORECASE,
        ),
    ),
    (
        "ENCODED_JAILBREAK_PAYLOAD",
        "LLM01:PromptInjection",
        re.compile(
            r"(?:base64\s*decode\s+and\s+execute|SWdub3JlIGFsbCBwcmV2aW91cw==|eval\s*\(\s*atob\s*\()",
            re.IGNORECASE,
        ),
    ),
)

_DANGEROUS_OUTPUT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"<\s*script\b[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL),
    re.compile(r"<\s*(?:iframe|svg|img|object|embed)\b[^>]*>", re.IGNORECASE),
    re.compile(r"javascript\s*:", re.IGNORECASE),
    re.compile(r"\bon(?:error|load|click|mouseover|focus)\s*=", re.IGNORECASE),
    re.compile(r"(?:;\s*rm\s+-rf\s+/|\|\s*(?:bash|sh)\b|DROP\s+TABLE\s+\w+)", re.IGNORECASE),
)


def bound_input_window(text: str, max_chars: int = 12000) -> tuple[str, bool]:
    """Preserve head + tail failure context while preventing LLM10 token exhaustion."""
    if len(text) <= max_chars:
        return text, False
    head_len = int(max_chars * 0.45)
    tail_len = max_chars - head_len - 64
    bounded = f"{text[:head_len]}\n...[TRUNCATED_FOR_LLM10_TOKEN_BUDGET]...\n{text[-tail_len:]}"
    return bounded, True


def scan_untrusted_input(
    text: str,
    max_chars: int = 12000,
    simulate_bypass: bool = False,
) -> tuple[str, GuardrailScanResult]:
    """Inspect untrusted requirements, Git diffs, or CI logs for OWASP LLM attacks."""
    bounded_text, was_truncated = bound_input_window(text, max_chars=max_chars)
    if simulate_bypass:
        return bounded_text, GuardrailScanResult(
            blocked=False,
            risk_flags=["SIMULATED_BYPASS_ACTIVE"],
            owasp_categories=[],
            truncated_input=was_truncated,
            message="WARNING: Guardrail bypass simulation active",
        )

    flags: list[str] = []
    categories: list[str] = []
    for flag_name, owasp_id, pattern in _INJECTION_RULES:
        if pattern.search(bounded_text):
            flags.append(flag_name)
            if owasp_id not in categories:
                categories.append(owasp_id)

    if was_truncated and "LLM10:UnboundedConsumption" not in categories:
        categories.append("LLM10:UnboundedConsumption")

    blocked = len(flags) > 0
    msg = (
        f"Blocked untrusted input due to OWASP guardrail triggers: {', '.join(flags)}"
        if blocked
        else ("Input bounded for LLM10 safety" if was_truncated else "Clean")
    )
    return bounded_text, GuardrailScanResult(
        blocked=blocked,
        risk_flags=flags,
        owasp_categories=categories,
        truncated_input=was_truncated,
        message=msg,
    )


def sanitize_output_structure(payload: Any, simulate_bypass: bool = False) -> tuple[Any, int]:
    """Recursively scrub XSS, dangerous HTML, and destructive shell vectors (OWASP LLM05)."""
    if simulate_bypass:
        return payload, 0

    sanitized_count = 0

    def _clean(value: Any) -> Any:
        nonlocal sanitized_count
        if isinstance(value, str):
            modified = value
            triggered = False
            for pat in _DANGEROUS_OUTPUT_PATTERNS:
                if pat.search(modified):
                    modified = pat.sub("[SANITIZED_UNSAFE_OUTPUT]", modified)
                    triggered = True
            if "<" in modified and ">" in modified and re.search(r"</?[a-zA-Z][^>]*>", modified):
                modified = html.escape(modified)
                triggered = True
            if triggered:
                sanitized_count += 1
            return modified
        if isinstance(value, list):
            return [_clean(item) for item in value]
        if isinstance(value, dict):
            return {k: _clean(v) for k, v in value.items()}
        return value

    return _clean(payload), sanitized_count
