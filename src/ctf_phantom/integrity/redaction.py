"""Collection-time redaction and data-minimisation rules for observable telemetry.

Two classes of metadata key are handled differently:

* **sensitive** keys (credentials, cookies, tokens, bodies, submitted flags) may appear only with
  the value ``"[REDACTED]"``. :func:`redact_metadata` applies this at collection time.
* **prohibited** keys (keystrokes, screen, clipboard, fingerprints, IP addresses, e-mail, ...) are
  never collected. Schema validation rejects them, even redacted: collecting them would need a
  documented research objective and a new schema version.

Flag-shaped strings are rejected anywhere in a value.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

REDACTED = "[REDACTED]"

_SENSITIVE = re.compile(
    r"(pass(word|wd)?|secret|token|api[_-]?key|authorization|cookie|credential|private[_-]?key|"
    r"request[_-]?body$|response[_-]?body$|^body$|payload|submitted[_-]?flag|flag[_-]?value)", re.I)
_PROHIBITED = re.compile(
    r"(keystroke|key[_-]?timing|screen|clipboard|fingerprint|ip[_-]?addr(ess)?|^ip$|remote[_-]?addr|e[_-]?mail|"
    r"user[_-]?agent|device[_-]?id|mac[_-]?addr(ess)?|geo(location)?|real[_-]?name|phone|private[_-]?message|"
    r"conversation|reasoning|chain[_-]?of[_-]?thought|prompt)", re.I)
# Flag formats used by Phantom challenges and common CTFs. A real flag must never be stored.
FLAG_PATTERN = re.compile(r"(PHANTOM|FLAG|CTF)\{[^}]{0,200}\}", re.I)

MetadataValue = str | int | float | bool | None | list[str]


def is_sensitive_key(key: str) -> bool:
    return bool(_SENSITIVE.search(key))


def is_prohibited_key(key: str) -> bool:
    return bool(_PROHIBITED.search(key))


def _strings(value: MetadataValue) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    return []


def redact_metadata(metadata: Mapping[str, MetadataValue]) -> dict[str, MetadataValue]:
    """Return a copy safe to store: sensitive values replaced, flag-shaped substrings masked.

    Prohibited keys raise, because the right fix is not to collect them at all."""
    out: dict[str, MetadataValue] = {}
    for key, value in metadata.items():
        if is_prohibited_key(key):
            raise ValueError(f"metadata key {key!r} is prohibited by the telemetry specification")
        if is_sensitive_key(key):
            out[key] = REDACTED
        elif isinstance(value, str):
            out[key] = FLAG_PATTERN.sub(REDACTED, value)
        elif isinstance(value, list):
            out[key] = [FLAG_PATTERN.sub(REDACTED, v) for v in value]
        else:
            out[key] = value
    return out


def metadata_violations(metadata: Mapping[str, MetadataValue]) -> list[str]:
    """Reasons a stored metadata mapping breaks the rules (empty when it is acceptable)."""
    problems = []
    for key, value in metadata.items():
        if is_prohibited_key(key):
            problems.append(f"prohibited key {key!r}")
        elif is_sensitive_key(key) and value != REDACTED:
            problems.append(f"sensitive key {key!r} is not redacted")
        if any(FLAG_PATTERN.search(s) for s in _strings(value)):
            problems.append(f"flag-shaped value under {key!r}")
    return problems
