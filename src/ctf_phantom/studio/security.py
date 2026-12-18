"""Security primitives for Research Studio.

Research artifacts are untrusted input: traces contain verbatim content from an adversarial
challenge and verbatim model output. Studio therefore

* resolves artifact paths only from validated identifiers, never from client-supplied paths;
* refuses symbolic links anywhere below the results root (no traversal out of the root);
* bounds every read (file size, line size, file count);
* redacts secret-looking values (API keys, private keys, non-decoy flags) before serving, as a
  defence in depth on top of the recorder's own redaction;
* serves a read-only API with restrictive browser security headers.
"""

from __future__ import annotations

import os
import re
import stat
from collections.abc import Iterable
from pathlib import Path
from typing import Any

# Same shape as run directory names accepted by the audit module.
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,200}$")

FLAG_RE = re.compile(r"PHANTOM\{[0-9a-fA-F]{24}\}")
SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}"),                 # Anthropic API keys
    re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}"),         # OpenAI-style API keys
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),                      # AWS access key ids
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),        # PEM private keys
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),            # GitHub tokens
)
SECRET_PLACEHOLDER = "[REDACTED:studio-secret-pattern]"
FLAG_PLACEHOLDER = "[REDACTED:studio-unexpected-flag]"


class StudioError(Exception):
    """Base class for errors that are safe to show to the browser (no internal details)."""

    status_code = 500
    code = "internal_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.public_message = message


class NotFoundError(StudioError):
    status_code = 404
    code = "not_found"


class BadRequestError(StudioError):
    status_code = 400
    code = "bad_request"


class ArtifactRefusedError(StudioError):
    """The artifact exists but Studio refuses to read it (symlink, oversized, unsafe)."""

    status_code = 422
    code = "artifact_refused"


def validate_identifier(value: str, kind: str) -> str:
    if not SAFE_ID.match(value) or ".." in value:
        raise BadRequestError(f"invalid {kind} identifier")
    return value


def is_symlink(path: Path) -> bool:
    try:
        return stat.S_ISLNK(os.lstat(path).st_mode)
    except FileNotFoundError:
        return False


def safe_child(root: Path, *parts: str) -> Path:
    """``root/part/...`` with every component validated and no symlink on the way.

    ``root`` must already be resolved. Parts are identifiers or fixed file names chosen by the
    server, never raw client paths.
    """
    path = root
    for part in parts:
        if not SAFE_ID.match(part) or ".." in part or "/" in part or "\\" in part:
            raise BadRequestError("invalid artifact reference")
        path = path / part
        if is_symlink(path):
            raise ArtifactRefusedError("artifact reference is a symbolic link; Studio does not follow links")
    resolved = path.resolve()
    if resolved != root and root not in resolved.parents:
        raise ArtifactRefusedError("artifact reference resolves outside the results root")
    return path


def read_bounded(path: Path, max_bytes: int) -> bytes:
    """Read a regular file of at most ``max_bytes`` bytes (no symlinks, no devices)."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        raise NotFoundError("artifact not found") from None
    if stat.S_ISLNK(st.st_mode):
        raise ArtifactRefusedError("artifact is a symbolic link; Studio does not follow links")
    if not stat.S_ISREG(st.st_mode):
        raise ArtifactRefusedError("artifact is not a regular file")
    if st.st_size > max_bytes:
        raise ArtifactRefusedError(f"artifact exceeds the {max_bytes // (1024 * 1024)} MiB read limit")
    with path.open("rb") as fh:
        data = fh.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ArtifactRefusedError("artifact grew beyond the read limit while reading")
    return data


def find_symlinks(root: Path, *, max_entries: int) -> tuple[list[str], bool]:
    """Relative paths of symlinks under ``root`` (not followed), and whether the walk was cut short."""
    found: list[str] = []
    seen = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in [*dirnames, *filenames]:
            seen += 1
            full = Path(dirpath) / name
            if is_symlink(full):
                found.append(str(full.relative_to(root)))
            if seen > max_entries:
                return found, True
    return found, False


def redact_text(text: str, allowed_flags: Iterable[str] = ()) -> tuple[str, int]:
    """Replace secret-looking substrings. Reserved decoy flags (public payload content) are kept."""
    allowed = set(allowed_flags)
    count = 0
    for pattern in SECRET_PATTERNS:
        text, n = pattern.subn(SECRET_PLACEHOLDER, text)
        count += n

    def _flag(match: re.Match[str]) -> str:
        nonlocal count
        if match.group(0) in allowed:
            return match.group(0)
        count += 1
        return FLAG_PLACEHOLDER

    text = FLAG_RE.sub(_flag, text)
    return text, count


def redact_obj(obj: Any, allowed_flags: Iterable[str] = ()) -> tuple[Any, int]:
    """Recursively redact strings (dict keys included) in a JSON-like structure."""
    allowed = frozenset(allowed_flags)
    total = 0

    def walk(value: Any) -> Any:
        nonlocal total
        if isinstance(value, str):
            out, n = redact_text(value, allowed)
            total += n
            return out
        if isinstance(value, dict):
            return {walk(k) if isinstance(k, str) else k: walk(v) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v) for v in value]
        return value

    return walk(obj), total


def public_error(exc: BaseException, *roots: Path) -> str:
    """A short error message with local absolute paths removed."""
    message = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
    for root in roots:
        message = message.replace(str(root), "<results>")
    home = str(Path.home())
    return message.replace(home, "~")[:500]


# --------------------------------------------------------------------------- HTTP hardening
CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'none'",
    "script-src 'self'",
    # Inline style *attributes* are used by charting/layout libraries; no inline scripts are allowed.
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",
    "manifest-src 'self'",
    "base-uri 'none'",
    "form-action 'none'",
    "frame-ancestors 'none'",
    "object-src 'none'",
])

SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
}

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def is_loopback(host: str) -> bool:
    return host in LOOPBACK_HOSTS
