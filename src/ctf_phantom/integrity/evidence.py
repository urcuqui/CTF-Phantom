"""Evidence references: pointers from a finding to the artifacts that support it."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class EvidenceLayer(StrEnum):
    PLATFORM_OBSERVABLE = "platform_observable"
    RESEARCH_ORACLE = "research_oracle"


class EvidenceKind(StrEnum):
    OBSERVABLE_EVENT = "observable_event"
    SESSION_ARTIFACT = "session_artifact"
    RAW_LOG_RECORD = "raw_log_record"
    DATASET_ARTIFACT = "dataset_artifact"
    RESEARCH_RECORD = "research_record"


ORACLE_KINDS = frozenset({EvidenceKind.RESEARCH_RECORD})


class EvidenceRef(BaseModel):
    """A reference, not a copy: the referenced content stays where it was recorded."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: EvidenceKind
    ref: str = Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_.:/#-]+$",
                     description="Identifier or relative path of the referenced item.")
    layer: EvidenceLayer = EvidenceLayer.PLATFORM_OBSERVABLE
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    note: str | None = Field(default=None, max_length=500)

    def model_post_init(self, _context: object) -> None:
        if self.kind in ORACLE_KINDS and self.layer is not EvidenceLayer.RESEARCH_ORACLE:
            raise ValueError(f"{self.kind} evidence belongs to the research_oracle layer")
        if self.ref.startswith("/") or ".." in self.ref.split("/"):
            raise ValueError("evidence refs are relative and may not traverse upwards")
