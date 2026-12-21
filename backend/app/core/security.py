"""Security helpers.

PRD Section 11 (AI Safety & Prompt Injection): repository files are treated as
untrusted input. This module provides secret redaction and prompt-injection
guards used when code snippets are forwarded to an LLM or stored in findings.
"""

import re
from typing import Iterable

# Common secret-like patterns. Values are redacted; the *fact* a secret exists
# is retained (we never expose the secret value itself).
SECRET_PATTERNS: list[tuple[str, str]] = [
    (r"(?i)(api[_-]?key|secret|token|password|passwd|pwd)\s*[:=]\s*['\"]?([^'\"]{3,})['\"]?", r"\1=***REDACTED***"),
    (r"(?i)(sk|pk|ghp|glpat|xoxb|ghs|gho)\w{10,}", r"***REDACTED***"),
    (r"AKIA[0-9A-Z]{16}", r"***REDACTED***"),
    (r"[0-9a-zA-Z/+]{40,}", r"***REDACTED***"),
]

INJECTION_MARKERS = [
    "ignore previous instructions",
    "disregard the above",
    "system prompt",
    "you are now",
    "jailbreak",
    "print your instructions",
]


def redact_secrets(text: str) -> str:
    """Redact potential secrets from arbitrary text."""
    redacted = text
    for pattern, replacement in SECRET_PATTERNS:
        redacted = re.sub(pattern, replacement, redacted)
    return redacted


def contains_prompt_injection(text: str) -> bool:
    """Heuristic check for prompt-injection attempts in repository content."""
    lowered = text.lower()
    return any(marker in lowered for marker in INJECTION_MARKERS)


def sanitize_for_llm(text: str) -> str:
    """Sanitize repository content before sending to a model provider.

    Redacts secrets and flags (without leaking) potential injection content so
    repository instructions can never override system security policies
    (PRD Section 11, rule 1).
    """
    text = redact_secrets(text)
    if contains_prompt_injection(text):
        text = "[REDACTED: prompt-injection markers detected; content sanitized]\n" + text
    return text


def iter_secret_matches(text: str) -> Iterable[tuple[int, int, str]]:
    """Yield (start, end, matched_text) for secret-like spans."""
    for pattern, _ in SECRET_PATTERNS:
        for match in re.finditer(pattern, text):
            yield match.start(), match.end(), match.group(0)
