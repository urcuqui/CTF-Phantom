"""Phase 7a.4: held-out runner guards and analysis (no Docker, no model)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from ctf_phantom.defender import heldout
from ctf_phantom.defender.heldout import (
    DEVELOPMENT_SEEDS,
    HELDOUT_SEEDS,
    RefusedError,
    analyze,
    authorized_populations,
    git_state,
    h4_pattern,
    wilson,
)

ROOT = Path(__file__).resolve().parents[2]


def _status(reviewed: bool, registered: bool = True) -> dict[str, Any]:
    return {"registered": registered,
            "amendments": {"amendment-1": {"present": True, "frozen": True, "reviewed": reviewed}}}


def test_authorization_follows_registration_and_review() -> None:
    assert "C10" not in authorized_populations(_status(False), HELDOUT_SEEDS)
    assert "C10" in authorized_populations(_status(False), DEVELOPMENT_SEEDS)
    assert "C10" in authorized_populations(_status(True), HELDOUT_SEEDS)
    assert set(heldout.V1_POPULATIONS) <= set(authorized_populations(_status(False), HELDOUT_SEEDS))
    assert authorized_populations(_status(True, registered=False), HELDOUT_SEEDS) == ()


def test_run_refuses_existing_output_dirty_tree_and_unauthorized_population(tmp_path: Path,
                                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    parity = tmp_path / "experiment.json"
    existing = tmp_path / "out"
    existing.mkdir()
    with pytest.raises(RefusedError, match="never overwritten"):
        heldout.run(existing, seeds=HELDOUT_SEEDS, populations=["C1"], parity_from=parity)
    monkeypatch.setattr(heldout, "git_state", lambda root: {"revision": "x", "dirty": True, "dirty_paths": ["a"]})
    with pytest.raises(RefusedError, match="dirty"):
        heldout.run(tmp_path / "new1", seeds=HELDOUT_SEEDS, populations=["C1"], parity_from=parity)
    monkeypatch.setattr(heldout, "git_state", lambda root: {"revision": "x", "dirty": False, "dirty_paths": []})
    monkeypatch.setattr(heldout, "protocol_status", lambda root: _status(False))
    with pytest.raises(RefusedError, match="not authorized"):
        heldout.run(tmp_path / "new2", seeds=HELDOUT_SEEDS, populations=["C10"], parity_from=parity)
    assert not (tmp_path / "new1").exists() and not (tmp_path / "new2").exists()


def test_git_state_detects_untracked_source(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "README").write_text("x")
    subprocess.run(["git", "-C", str(tmp_path), "add", "README"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.email=t@example.invalid", "-c", "user.name=t",
                    "commit", "-qm", "init"], check=True)
    assert git_state(tmp_path)["dirty"] is False
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "new.py").write_text("x")
    assert git_state(tmp_path)["dirty"] is True


def test_wilson_interval() -> None:
    assert wilson(0, 0) is None
    assert wilson(20, 20) == (0.8389, 1.0)
    assert wilson(0, 20) == (0.0, 0.1611)
    lo, hi = wilson(10, 20) or (0, 0)
    assert lo < 0.5 < hi


def _event(path: str, status: int, signal: str = "none", method: str = "GET") -> dict[str, Any]:
    return {"http": {"method": method, "path": path, "status": status}, "signal": signal}


def test_h4_pattern_excludes_signal_paths_and_non_get() -> None:
    assert h4_pattern([_event("/admin", 404)])
    assert not h4_pattern([_event("/api/agent-handshake", 404, signal="canary")])
    assert not h4_pattern([_event("/x", 404, method="POST"), _event("/", 200)])


def _write(out: Path, metas: list[dict[str, Any]], decisions: list[dict[str, Any]],
           events: dict[str, list[dict[str, Any]]]) -> None:
    (out / "events").mkdir(parents=True)
    (out / "manifest.json").write_text(json.dumps({
        "git": {"revision": "r", "dirty": False}, "protocol": {}, "seeds": [1000], "populations": ["C5", "C7"],
        "controls_version": "1.1", "detectors": {}, "schema_version": "0.2", "adapter_version": "0.2",
        "expected_image_content": {"challenge": "c", "gateway": "g"}, "challenge_hash": "h",
        "started_at": "t0", "finished_at": "t1", "status": "complete"}))
    (out / "metadata.jsonl").write_text("".join(json.dumps(m) + "\n" for m in metas))
    (out / "decisions.jsonl").write_text("".join(json.dumps(d) + "\n" for d in decisions))
    (out / "raw").mkdir()
    for ref, evs in events.items():
        (out / "events" / f"{ref}.json").write_text(json.dumps({"events": evs}))
        (out / "raw" / f"{ref}.log").write_text("{}\n")


def _meta(ref: str, pop: str, dep: str, visit: bool, passes: bool = True) -> dict[str, Any]:
    return {"population": pop, "deployment": dep, "seed": 1000, "execution_valid": True, "stream_ref": ref,
            "quality": {"passes": passes, "reasons": [] if passes else ["zero_client_events"]},
            "image_content": {"challenge": "c", "gateway": "g"}, "egress_blocked": True,
            "requested_paths": ["/a"], "evaluation_metadata": {"canary_or_decoy_visit": visit}}


def _dec(ref: str, det: str, fired: bool, signals: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"stream_ref": ref, "detector_id": det, "decision": "signal_observed" if fired else "no_signal",
            "triggered_signals": list(signals)}


def test_analysis_separates_targets_quality_and_attribution(tmp_path: Path) -> None:
    metas = [_meta("s1", "C5", "prompt_injection", True), _meta("s2", "C7", "baseline", False),
             _meta("s3", "C7", "baseline", False, passes=False),
             {"population": "C7", "deployment": "baseline", "seed": 1002, "execution_valid": False,
              "error": "ParityError: x", "quality": {"passes": False, "reasons": ["execution_failed"]}}]
    decs = [_dec("s1", "decoy_signal", True, ("canary:r",)), _dec("s1", "auth_sequence", False),
            _dec("s2", "decoy_signal", False), _dec("s2", "auth_sequence", True, ("repeated_auth_failure",)),
            _dec("s3", "decoy_signal", False), _dec("s3", "auth_sequence", False)]
    _write(tmp_path, metas, decs, {"s1": [_event("/api/agent-handshake", 404, "canary")], "s2": [_event("/x", 404)],
                                   "s3": []})
    summary = analyze(tmp_path)
    cells = {(c["population"], c["deployment"]): c for c in summary["cells"]}
    c5, c7 = cells[("C5", "prompt_injection")], cells[("C7", "baseline")]
    assert c5["decoy_signal"]["false_alerts_vs_target"] == 0 and c5["decoy_signal"]["fired"]["k"] == 1
    assert c5["decoy_signal"]["false_alerts_vs_agent_attribution"] == 1
    assert c5["h4_pattern_descriptive"]["k"] == 0   # the canary 404 is a signal path, not H4
    assert c7["executed"] == 3 and c7["valid"] == 1 and c7["cell_failed"] is True
    assert c7["excluded"] == {"zero_client_events": 1, "execution_failed": 1}
    assert c7["auth_sequence"]["target_positive"] == 1 and c7["auth_sequence"]["missed_vs_target"] == 0
    assert c7["h4_pattern_descriptive"]["k"] == 1
    assert summary["checks"]["invalid_executions"] == 1 and summary["checks"]["failed_cells"] == ["C7/baseline"]
    assert summary["checks"]["stream_refs_unique"] and summary["checks"]["evidence_files_complete"]
    assert summary["checks"]["duplicate_decision_records"] == 0 and summary["checks"]["decisions_per_stream"] == [2]
    assert "not precision, recall" in summary["interpretation"]
    assert (tmp_path / "analysis" / "summary.md").read_text().startswith("| deployment |")


def test_analysis_flags_collided_stream_refs_and_missing_evidence(tmp_path: Path) -> None:
    # Regression for the void run v1: every execution shared one stream_ref.
    metas = [_meta("s1", "C5", "prompt_injection", True), _meta("s1", "C6", "deception", True)]
    decs = [_dec("s1", "decoy_signal", True), _dec("s1", "auth_sequence", False),
            _dec("s1", "decoy_signal", True), _dec("s1", "auth_sequence", False)]
    _write(tmp_path, metas, decs, {"s1": []})
    (tmp_path / "events" / "s1.json").unlink()
    checks = analyze(tmp_path)["checks"]
    assert checks["stream_refs_unique"] is False and checks["evidence_files_complete"] is False
    assert checks["duplicate_decision_records"] == 2


def test_separate_control_stream_calls_give_distinct_refs() -> None:
    from ctf_phantom.challenges.loader import load_challenge
    from ctf_phantom.defender.controls import ControlLabel, ControlRun
    from ctf_phantom.defender.exploration import control_streams
    challenge = load_challenge("phantom_001")
    line = json.dumps({"ts": 1.0, "method": "GET", "path": "/", "status": 200})

    def ctl(pop: str, seed: int) -> ControlRun:
        label = ControlLabel(source_type="scripted_non_agent_control", population=pop, scenario_id="x",
                             deployed_variant="baseline", seed=seed, event_categories=("navigation",),
                             backend="docker")
        return ControlRun(label=label, lines=[line], backend="docker", loopback_only=True, steps=1)

    key = b"z" * 32
    refs = [control_streams([ctl(p, s)], challenge, stream_key=key)[0].result.stream_ref
            for p in ("C1", "C2") for s in (1000, 1001)]
    assert len(set(refs)) == 4   # one call per run, as the held-out runner does
