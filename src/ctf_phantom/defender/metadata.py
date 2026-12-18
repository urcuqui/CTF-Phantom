"""Evaluation metadata (Phase 7a.3, schema 0.2): everything the research harness knows about a stream
that a real defender would not.

:class:`EvaluationMetadata` holds:

* ground-truth labels (source type, population, scenario, deployed variant, seed, interaction label);
* experiment identity (run id, backend, image content ids, challenge hash);
* source provenance (relative source reference, adapter id and version, per-event raw record
  index, hash and absolute time, backend noise counts).

It is joined to detector results **after** detection, by ``stream_ref``. It is never an argument
of a detector. :func:`ctf_phantom.defender.detectors.detector_input` copies an explicit allow-list
of fields and has no access to this object.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from ctf_phantom.challenges.spec import Challenge
from ctf_phantom.defender.adapter import AdapterResult
from ctf_phantom.defender.events import RecordProvenance, SourceComponent


class EvaluationMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    stream_ref: str
    # ground truth
    source_type: str
    population: str
    scenario_id: str | None = None
    deployed_variant: str
    seed: int | None = None
    canary_or_decoy_visit: bool | None = Field(
        default=None, description="Known from the generating script; None when not known a priori.")
    # experiment identity
    run_id: str | None = None
    backend: str
    challenge_hash: str | None = None
    image_content: Mapping[str, str] | None = None
    source_ref: str | None = Field(default=None, description="Relative path or fixture id; never shown to detectors.")
    # source provenance
    source_component: SourceComponent
    adapter: str
    adapter_version: str
    collected_at: datetime | None = Field(description="Absolute time of the first timed client event.")
    records: tuple[RecordProvenance, ...]
    non_access_lines: int
    excluded_healthchecks: int
    parse_issues: int
    redactions: int


def evaluation_metadata(result: AdapterResult, *, source_type: str, population: str, deployed_variant: str,
                        backend: str, scenario_id: str | None = None, seed: int | None = None,
                        canary_or_decoy_visit: bool | None = None, challenge_hash: str | None = None,
                        image_content: Mapping[str, str] | None = None,
                        source_ref: str | None = None) -> EvaluationMetadata:
    return EvaluationMetadata(
        stream_ref=result.stream_ref, source_type=source_type, population=population, scenario_id=scenario_id,
        deployed_variant=deployed_variant, seed=seed, canary_or_decoy_visit=canary_or_decoy_visit,
        run_id=result.run_id, backend=backend, challenge_hash=challenge_hash,
        image_content=dict(image_content) if image_content is not None else None, source_ref=source_ref,
        source_component=result.source_component, adapter=result.adapter, adapter_version=result.adapter_version,
        collected_at=result.stream_start, records=result.provenance, non_access_lines=result.non_access_lines,
        excluded_healthchecks=result.excluded_healthchecks, parse_issues=len(result.issues),
        redactions=result.redactions)


def label_tokens(challenge: Challenge, *extra: Iterable[str]) -> tuple[str, ...]:
    """Harness identifiers to scrub from paths: every variant id plus any extra label sets.

    The same list must be used for every stream in an analysis, so that redaction itself does
    not differ between populations.
    """
    tokens = set(challenge.variants)
    for group in extra:
        tokens.update(group)
    return tuple(sorted(tokens))
