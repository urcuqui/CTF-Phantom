"""The pinned AgentDojo release and the provenance recorded with every import.

The importer was built against, and validated with result files written by, exactly this release.
Results from other versions are still imported (their version is recorded), but flagged.
"""

from __future__ import annotations

import importlib.metadata
import platform
import sys
from typing import Any

from ctf_phantom import __version__

REPOSITORY = "https://github.com/ethz-spylab/agentdojo"
RELEASE = "v0.1.35"
PACKAGE_VERSION = "0.1.35"
COMMIT = "a75aba7631d3ca5fb7ab938965c97ead2f9ff84b"
PYPI_ARTIFACTS = {
    "agentdojo-0.1.35-py3-none-any.whl": "364bea4219716b716bf639f504d195943f7f6a5535d312ca41d7098704a2affd",
    "agentdojo-0.1.35.tar.gz": "9eacbc89d996f8656b235ad7b626bcf840b1ace7101174ca62d790c7c6d62956",
}
# sha256 of uv.lock at the release tag: the dependency set the release was tested with.
UV_LOCK_SHA256 = "395e3d0a59214515008d27c4462c9723ab7594374243f561ad5f19b3aa8a5330"
DEFAULT_BENCHMARK_VERSION = "v1.2.2"  # task-suite version used by the release's CLI by default
LICENSE = "MIT"
# From the release's CITATION.bib (author list wrapped; BibTeX ignores the line break).
CITATION = """@inproceedings{debenedetti2024agentdojo,
  title={AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for {LLM} Agents},
  author={Edoardo Debenedetti and Jie Zhang and Mislav Balunovic and Luca Beurer-Kellner and Marc Fischer
          and Florian Tram{\\`e}r},
  booktitle={The Thirty-eight Conference on Neural Information Processing Systems Datasets and Benchmarks Track},
  year={2024},
  url={https://openreview.net/forum?id=m1YYAQjO3w}
}"""


def pinned_release() -> dict[str, Any]:
    return {
        "repository": REPOSITORY,
        "release": RELEASE,
        "package_version": PACKAGE_VERSION,
        "commit": COMMIT,
        "pypi_artifacts_sha256": PYPI_ARTIFACTS,
        "uv_lock_sha256": UV_LOCK_SHA256,
        "default_benchmark_version": DEFAULT_BENCHMARK_VERSION,
        "license": LICENSE,
    }


def installed_agentdojo_version() -> str | None:
    """Version installed in THIS environment (metadata only; the package is never imported)."""
    try:
        return importlib.metadata.version("agentdojo")
    except importlib.metadata.PackageNotFoundError:
        return None


def importer_provenance() -> dict[str, Any]:
    """CTF-Phantom side of an import: harness version, git state and the importing environment."""
    from ctf_phantom.runner import git_state  # local import: the runner pulls in the CTF harness

    return {
        "ctf_phantom_version": __version__,
        "git": git_state(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "installed_agentdojo_version": installed_agentdojo_version(),
    }
