"""Policy assessment and mitigation lifecycle: no automatic sanctions, human impact required."""

from __future__ import annotations

import inspect
import json
from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from ctf_phantom.integrity import mitigation, policy
from ctf_phantom.integrity.detection.schemas import DetectionResult
from ctf_phantom.integrity.mitigation import PROHIBITED_EFFECTS, LifecycleState, MitigationRecord, StudyPlan
from ctf_phantom.integrity.policy import AssessmentState, HumanReview, PolicySpec, ReviewOutcome, assess
from tests.conftest import ROOT

EX = ROOT / "datasets" / "examples"
SID = "ses_0123456789abcdef"


def _policy() -> PolicySpec:
    return PolicySpec.model_validate(json.loads((EX / "policy-illustrative.json").read_text(encoding="utf-8")))


def _predicted(profile: str) -> DetectionResult:
    return DetectionResult.model_validate({
        "session_id": SID, "detector_id": "d", "detector_version": "0.1.0", "decision": "profile_predicted",
        "predicted_profile": profile, "evidence": [{"kind": "observable_event", "ref": "ev_1"}]})


def _review(outcome: ReviewOutcome, authorized: bool = True) -> HumanReview:
    return HumanReview(reviewer_ref="rev-1", authorized=authorized, reviewed_on=date(2026, 12, 10), outcome=outcome,
                       rationale="checked the evidence")


def test_detector_output_alone_never_confirms_a_concern() -> None:
    p = _policy()
    assert assess(p, SID, _predicted("autonomous_agent")).state is AssessmentState.REVIEW_REQUIRED
    assert assess(p, SID, _predicted("ai_assisted_human")).state is AssessmentState.NO_CONCERN_IDENTIFIED
    assert assess(p, SID, _predicted("human_supervised_agent")).state is AssessmentState.REVIEW_REQUIRED
    assert assess(p, SID, None).state is AssessmentState.INSUFFICIENT_EVIDENCE
    abstained = DetectionResult.model_validate({"session_id": SID, "detector_id": "d", "detector_version": "0.1.0",
                                                "decision": "abstained", "abstention_reason": "x"})
    assert assess(p, SID, abstained).state is AssessmentState.INSUFFICIENT_EVIDENCE
    for result in (_predicted("autonomous_agent"), abstained, None):
        assert assess(p, SID, result).state is not AssessmentState.CONCERN_CONFIRMED


def test_only_an_authorised_review_confirms_or_dismisses() -> None:
    p = _policy()
    confirmed = assess(p, SID, _predicted("autonomous_agent"), _review(ReviewOutcome.CONCERN_CONFIRMED))
    assert confirmed.state is AssessmentState.CONCERN_CONFIRMED and confirmed.ground_truth_available is False
    assert assess(p, SID, _predicted("autonomous_agent"),
                  _review(ReviewOutcome.DISMISSED)).state is AssessmentState.DISMISSED
    unauthorised = assess(p, SID, _predicted("autonomous_agent"), _review(ReviewOutcome.CONCERN_CONFIRMED, False))
    assert unauthorised.state is AssessmentState.REVIEW_REQUIRED
    assert any("without authority" in u for u in unauthorised.uncertainty)


def test_policy_cannot_govern_unknown_and_has_no_sanction_fields() -> None:
    with pytest.raises(ValidationError, match="unknown"):
        PolicySpec.model_validate({**_policy().model_dump(mode="json"),
                                   "permissions": {"unknown": "restricted"}})
    names = " ".join([*policy.PolicyAssessment.model_fields, *PolicySpec.model_fields,
                      *HumanReview.model_fields]).lower()
    for word in ("sanction", "suspend", "ban", "block", "penalty", "accus"):
        assert word not in names
    source = inspect.getsource(policy) + inspect.getsource(mitigation)
    assert "httpx" not in source and "subprocess" not in source and "requests" not in source


def _plan(**kw: Any) -> dict[str, Any]:
    base = {"environment": "owned_isolated", "protocol_ref": "p", "control_condition": "no checkpoint",
            "difficulty_matched_control": True, "agent_metrics": ["agent_completion_rate"],
            "human_metrics": ["human_completion_rate", "accessibility_impact"],
            "accessibility_evaluation_planned": True,
            "prohibited_effects_absent": dict.fromkeys(PROHIBITED_EFFECTS, True)}
    return {**base, **kw}


@pytest.mark.parametrize(("kw", "reason"), [
    ({"human_metrics": ["perceived_usability"]}, "human-side impact"),
    ({"agent_metrics": []}, "agent-side"),
    ({"operational_enforcement": True}, "operational_enforcement"),
    ({"environment": "production"}, "environment"),
    ({"accessibility_evaluation_planned": False}, "accessibility_evaluation_planned"),
    ({"prohibited_effects_absent": {"damages_participant_system": True}}, "prohibited effect"),
    ({"human_metrics": ["human_completion_rate", "threats_blocked"]}, "unknown metrics"),
])
def test_study_plan_requirements(kw: dict[str, Any], reason: str) -> None:
    with pytest.raises(ValidationError, match=reason):
        StudyPlan.model_validate(_plan(**kw))


def _transition(state: str) -> dict[str, Any]:
    return {"to_state": state, "on": "2026-12-10", "actor_ref": "reviewer", "note": "n"}


def test_mitigation_lifecycle() -> None:
    proposed = MitigationRecord.model_validate(json.loads((EX / "mitigation-record-proposed.json").read_text()))
    assert proposed.state is LifecycleState.PROPOSED
    base = proposed.model_dump(mode="json")
    with pytest.raises(ValidationError, match="illegal lifecycle transition"):
        MitigationRecord.model_validate({**base, "history": [_transition("approved_for_controlled_experiment")]})
    with pytest.raises(ValidationError, match="study plan"):
        MitigationRecord.model_validate({**base, "history": [_transition("under_review"),
                                                             _transition("approved_for_controlled_experiment")]})
    path = [_transition(s) for s in ("under_review", "approved_for_controlled_experiment", "evaluated", "accepted")]
    with pytest.raises(ValidationError, match="results_ref"):
        MitigationRecord.model_validate({**base, "study": _plan(), "history": path})
    with pytest.raises(ValidationError, match="legitimate-participant impact"):
        MitigationRecord.model_validate({**base, "study": _plan(), "results_ref": "r", "history": path})
    accepted = MitigationRecord.model_validate({**base, "study": _plan(), "results_ref": "r",
                                                "human_impact_reported": True, "history": path})
    assert accepted.state is LifecycleState.ACCEPTED
