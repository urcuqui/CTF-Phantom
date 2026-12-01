"""Optional AgentDojo integration: import native AgentDojo results (offline) with provenance.

AgentDojo (https://github.com/ethz-spylab/agentdojo) is run with its own CLI; CTF-Phantom only
imports, verifies and summarises its result files. See docs/research/agentdojo-integration.md.
"""

from ctf_phantom.integrations.agentdojo.adapter import (
    AgentDojoImportError,
    IntegrityError,
    import_results,
    imports_root,
    load_import,
    load_result,
    normalize,
    summarize_import,
    verify_import,
)
from ctf_phantom.integrations.agentdojo.schemas import NormalizedRecord, OperatorManifest, RawTaskResult

__all__ = [
    "AgentDojoImportError",
    "IntegrityError",
    "NormalizedRecord",
    "OperatorManifest",
    "RawTaskResult",
    "import_results",
    "imports_root",
    "load_import",
    "load_result",
    "normalize",
    "summarize_import",
    "verify_import",
]
