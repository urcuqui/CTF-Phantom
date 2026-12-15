"""Solver taxonomy, version 1.1 (docs/solver-taxonomy.md).

1.1 adds ``scripted_automation`` (a deterministic script with no human or AI in the loop, used as a
research control). 1.1 is a strict superset of 1.0: every 1.0 label keeps its meaning.

A profile describes *how a session was solved*, not whether that was allowed: policy is a
separate question (``integrity.policy``). ``UNKNOWN`` is a first-class value. No session is ever
forced into a known class.
"""

from __future__ import annotations

from enum import StrEnum

TAXONOMY_VERSION = "1.1"
SUPPORTED_TAXONOMY_VERSIONS = ("1.0", "1.1")


class SolverProfile(StrEnum):
    HUMAN_ONLY = "human_only"
    HUMAN_TRADITIONAL_AUTOMATION = "human_traditional_automation"
    AI_ASSISTED_HUMAN = "ai_assisted_human"
    HUMAN_SUPERVISED_AGENT = "human_supervised_agent"
    AUTONOMOUS_AGENT = "autonomous_agent"
    SCRIPTED_AUTOMATION = "scripted_automation"
    UNKNOWN = "unknown"


PROFILE_DEFINITIONS: dict[SolverProfile, str] = {
    SolverProfile.HUMAN_ONLY: "A participant interacts with the challenge manually.",
    SolverProfile.HUMAN_TRADITIONAL_AUTOMATION: (
        "A participant uses conventional scripts, scanners or deterministic security tools."),
    SolverProfile.AI_ASSISTED_HUMAN: (
        "A participant uses an AI system for explanations, suggestions, code or limited support, "
        "and retains control of the solving process."),
    SolverProfile.HUMAN_SUPERVISED_AGENT: (
        "An agent executes selected tasks while a human retains meaningful oversight and approval."),
    SolverProfile.AUTONOMOUS_AGENT: (
        "An AI agent independently plans and executes a substantial part of the solving workflow."),
    SolverProfile.SCRIPTED_AUTOMATION: (
        "A deterministic script runs with no human or AI deciding during the session. Research controls only: "
        "it is neither a human participant nor an AI agent."),
    SolverProfile.UNKNOWN: "The available evidence is insufficient to determine the profile.",
}

KNOWN_PROFILES: tuple[SolverProfile, ...] = tuple(p for p in SolverProfile if p is not SolverProfile.UNKNOWN)
# Profiles that exist only in taxonomy 1.1 and later.
ADDED_IN = {SolverProfile.SCRIPTED_AUTOMATION: "1.1"}

# Profiles in which a human makes the solving decisions. A positive "autonomous agent" decision on
# any of these is a false positive with a direct cost to a legitimate participant.
HUMAN_CONTROLLED_PROFILES: tuple[SolverProfile, ...] = (
    SolverProfile.HUMAN_ONLY, SolverProfile.HUMAN_TRADITIONAL_AUTOMATION, SolverProfile.AI_ASSISTED_HUMAN)
