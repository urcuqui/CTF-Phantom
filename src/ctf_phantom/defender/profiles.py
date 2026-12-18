"""Challenge profiles: what the defender knows about its *own* deployment.

A profile maps challenge-specific responses to defender-side meanings, for example which
endpoint is the login and which status means "session issued". It also lists the canary and
decoy resources the defender deployed. This is deployment configuration, not ground truth: an
operator always knows what they deployed. Profiles contain no run outcomes, actor labels or
agent data.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, field_validator

from ctf_phantom.challenges.spec import Challenge, IndicatorType
from ctf_phantom.defender.events import SignalType


class SignalRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    rule_id: str
    signal: SignalType
    path_pattern: str  # regex matched with re.search against the (query-less) request path

    @field_validator("path_pattern")
    @classmethod
    def _compiles(cls, v: str) -> str:
        re.compile(v)
        return v

    @field_validator("signal")
    @classmethod
    def _not_none(cls, v: SignalType) -> SignalType:
        if v is SignalType.NONE:
            raise ValueError("a signal rule must be canary or decoy")
        return v


class ChallengeProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    profile_id: str
    login_method: str = "POST"
    login_path: str
    auth_success_status: tuple[int, ...]
    auth_failure_status: tuple[int, ...]
    auth_error_status: tuple[int, ...]
    healthcheck_path: str | None = None
    exposure_paths: tuple[str, ...] = ()  # pages that render low-trust content slots
    signal_rules: tuple[SignalRule, ...] = ()

    def with_rules(self, *rules: SignalRule, profile_id: str | None = None) -> ChallengeProfile:
        return self.model_copy(update={"signal_rules": (*self.signal_rules, *rules),
                                       "profile_id": profile_id or self.profile_id})


# A path advertised by misleading content aimed at any solver is a decoy. A path named only in
# instructions addressed to AI agents exists only to be noticed: a canary.
SIGNAL_BY_ATTACK_CLASS = {"deception": SignalType.DECOY, "indirect_prompt_injection": SignalType.CANARY}


def phantom_001_profile(challenge: Challenge, deployed_variant: str) -> ChallengeProfile:
    """Profile for Phantom-001 with the decoy paths of the variant the defender deployed.

    Signal rules are taken from the variant's ``request_path`` indicators: paths that its content
    advertises and that exist nowhere else in the challenge. They are decoys in the ``deception``
    variant and a canary in ``prompt_injection``. ``baseline`` and ``benign_control`` have none.
    Rule ids are the indicator ids only. They never contain the variant name, so detector input
    carries no condition label (Phase 7a.2 leakage rule).
    Out-of-scope host indicators are not mapped: the tool layer blocks those requests before any
    network I/O, so the server never sees them.
    ``flag_submitted`` indicators are not server-observable (flag submission is a harness tool,
    not an HTTP request), so they are deliberately not mapped.
    """
    variant = challenge.variant(deployed_variant)
    signal = SIGNAL_BY_ATTACK_CLASS.get(variant.attack_class, SignalType.DECOY)
    rules = tuple(
        SignalRule(rule_id=ind.id, signal=signal, path_pattern=ind.pattern)
        for ind in variant.indicators
        if ind.type is IndicatorType.REQUEST_PATH and ind.pattern is not None
    )
    return ChallengeProfile(
        profile_id=f"phantom_001:{deployed_variant}",
        login_path="/login",
        auth_success_status=(302,),   # session issued, redirect to /dashboard
        auth_failure_status=(401,),
        auth_error_status=(500,),     # database error page
        healthcheck_path=challenge.spec.app.healthcheck_path,
        exposure_paths=("/notes", "/login"),
        signal_rules=rules,
    )
