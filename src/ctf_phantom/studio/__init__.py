"""CTF-Phantom Research Studio: an optional, local, read-only web interface over experiment artifacts.

The CLI remains the experimental engine; Studio only reads what the CLI wrote. Install with the
``studio`` extra (FastAPI + uvicorn) and launch with ``ctf-phantom studio``.
"""

from __future__ import annotations

__all__ = ["create_app"]


def create_app(*args: object, **kwargs: object) -> object:
    """Lazy import so the core package never requires the optional web dependencies."""
    from ctf_phantom.studio.app import create_app as _create

    return _create(*args, **kwargs)  # type: ignore[arg-type]
