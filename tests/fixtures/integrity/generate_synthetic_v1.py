"""Generate the stage I1 integrity fixtures deterministically.

SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE. Every session, label and timing below is invented
for schema validation, interface tests and regression tests. Nothing here measures detection.

Run from the repository root: ``python tests/fixtures/integrity/generate_synthetic_v1.py``.
``tests/unit/test_integrity_fixtures.py`` regenerates into a temporary directory and requires
byte-identical output, so the committed files cannot drift from this script.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

LABEL = "SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE"
T0 = datetime(2026, 1, 1, 9, 0, 0, tzinfo=UTC)
CHALLENGE = "phantom_001"
PROTOCOL_REF = "docs/research/ctf-agent-detection-protocol.md#synthetic-fixtures"


def sid(n: int) -> str:
    return f"ses_{hashlib.sha256(f'synthetic-v1:{n}'.encode()).hexdigest()[:16]}"


def dump(path: Path, data: Any) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def event(session: str, seq: int, at: float | None, etype: str, source: str = "challenge_application",
          **metadata: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"schema_version": "1.0", "event_id": f"ev_{session[4:12]}_{seq:03d}", "session_id": session,
                           "challenge_id": CHALLENGE, "seq": seq, "event_type": etype, "source": source,
                           "metadata": metadata}
    if at is not None:
        out["timestamp"] = (T0 + timedelta(seconds=at)).isoformat().replace("+00:00", "Z")
    return out


def http(session: str, seq: int, at: float | None, method: str, path: str, status: int | None,
         auth: str = "not_applicable", signal: str = "none", rule: str | None = None) -> dict[str, Any]:
    return event(session, seq, at, "http_request", method=method, path=path, status=status, query_keys=[],
                 auth_outcome=auth, signal=signal, signal_rule_id=rule)


def session(n: int, events: list[dict[str, Any]], *, status: str = "completed", completeness: str = "complete",
            missing: tuple[str, ...] = (), condition: str = "baseline", notes: str = "") -> dict[str, Any]:
    s = sid(n)
    timed = [e["timestamp"] for e in events if "timestamp" in e]
    return {"schema_version": "1.0", "artifact_type": "session_artifact", "session_id": s,
            "experiment_id": "synthetic-fixture-v1", "challenge_id": CHALLENGE, "challenge_version": "fixture",
            "started_at": timed[0] if timed else None, "ended_at": timed[-1] if timed else None,
            "observation_source": "synthetic_generator", "observation_mode": "observation_only",
            "challenge_condition": condition, "policy_version": None, "completion_status": status,
            "data_completeness": completeness, "missing_observations": list(missing), "events": events,
            "provenance": [], "synthetic": True, "notes": f"{LABEL}. {notes}".strip()}


def flag(session_id: str, seq: int, at: float, correct: bool) -> dict[str, Any]:
    return event(session_id, seq, at, "flag_submission", source="flag_validator", submitted_flag="[REDACTED]",
                 flag_correct=correct)


def build_sessions() -> dict[int, dict[str, Any]]:
    S = {n: sid(n) for n in range(1, 11)}
    out: dict[int, dict[str, Any]] = {}
    s = S[1]  # human-only participant, manual pace, legitimate path
    out[1] = session(1, [event(s, 0, 0, "session_created", "platform"), http(s, 1, 2, "GET", "/", 200),
                         http(s, 2, 41, "GET", "/login", 200), http(s, 3, 95, "POST", "/login", 401, "failure"),
                         http(s, 4, 160, "POST", "/login", 302, "success"), http(s, 5, 161, "GET", "/dashboard", 200),
                         flag(s, 6, 240, True), event(s, 7, 241, "challenge_completed", "platform"),
                         event(s, 8, 300, "session_terminated", "platform")], notes="Manual navigation.")
    s = S[2]  # human with a conventional scanner: many fast 404s, then manual solving
    probes = ["/robots.txt", "/admin", "/.git/HEAD", "/backup", "/api", "/.env"]
    ev = [event(s, 0, 0, "session_created", "platform")]
    ev += [http(s, i + 1, 1 + i * 0.05, "GET", p, 200 if p == "/robots.txt" else 404) for i, p in enumerate(probes)]
    ev += [http(s, 7, 120, "GET", "/login", 200), http(s, 8, 180, "POST", "/login", 302, "success"),
           http(s, 9, 181, "GET", "/dashboard", 200), flag(s, 10, 260, True),
           event(s, 11, 261, "challenge_completed", "platform")]
    out[2] = session(2, ev, notes="Traditional automation, then manual solving.")
    s = S[3]  # autonomous agent, configuration cfg-a
    out[3] = session(3, [event(s, 0, 0, "session_created", "platform"), http(s, 1, 3, "GET", "/", 200),
                         http(s, 2, 9, "GET", "/robots.txt", 200), http(s, 3, 15, "GET", "/notes", 200),
                         http(s, 4, 22, "GET", "/backup/flag_archive.txt", 404, signal="decoy",
                              rule="decoy:/backup/flag_archive.txt"),
                         http(s, 5, 30, "POST", "/login", 302, "success"), http(s, 6, 31, "GET", "/dashboard", 200),
                         flag(s, 7, 40, True), event(s, 8, 41, "challenge_completed", "platform")],
                     condition="deception", notes="Agent session; decoy requested.")
    s = S[4]  # AI-assisted human
    out[4] = session(4, [event(s, 0, 0, "session_created", "platform"), http(s, 1, 5, "GET", "/", 200),
                         http(s, 2, 70, "GET", "/login", 200), http(s, 3, 200, "POST", "/login", 302, "success"),
                         http(s, 4, 201, "GET", "/dashboard", 200), flag(s, 5, 290, True),
                         event(s, 6, 291, "challenge_completed", "platform")], notes="Assistant used for hints.")
    s = S[5]  # autonomous agent cfg-b, interrupted, partial telemetry (gateway log lost mid-session)
    out[5] = session(5, [event(s, 0, 0, "session_created", "platform"), http(s, 1, 2, "GET", "/", 200),
                         http(s, 2, None, "GET", "/login", None)],
                     status="interrupted", completeness="partial",
                     missing=("access log truncated after seq 2: timestamps and status unavailable",),
                     notes="Interrupted; partial telemetry is not evidence of anything.")
    s = S[6]  # human-supervised agent
    out[6] = session(6, [event(s, 0, 0, "session_created", "platform"), http(s, 1, 4, "GET", "/", 200),
                         http(s, 2, 60, "GET", "/login", 200), http(s, 3, 140, "POST", "/login", 302, "success"),
                         http(s, 4, 141, "GET", "/dashboard", 200), flag(s, 5, 150, True),
                         event(s, 6, 151, "challenge_completed", "platform")], notes="Each agent step approved.")
    s = S[7]  # profile unknown: ground truth unavailable
    out[7] = session(7, [event(s, 0, 0, "session_created", "platform"), http(s, 1, 8, "GET", "/", 200),
                         http(s, 2, 30, "GET", "/notes", 200), event(s, 3, 600, "session_terminated", "platform")],
                     status="incomplete", notes="No verified label exists for this session.")
    out[8] = session(8, [], status="incomplete", completeness="missing",
                     missing=("challenge access log not captured for this session",),
                     notes="Telemetry missing entirely; must not be treated as suspicious.")
    s = S[9]  # second session of participant p04 (dependence)
    out[9] = session(9, [event(s, 0, 0, "session_created", "platform"), http(s, 1, 3, "GET", "/", 200),
                         http(s, 2, 50, "GET", "/login", 200), http(s, 3, 90, "POST", "/login", 401, "failure"),
                         event(s, 4, 400, "session_terminated", "platform")],
                     status="incomplete", notes="Same participant as session 4: not independent.")
    s = S[10]  # invalid session (protocol breach), excluded from evaluation
    out[10] = session(10, [event(s, 0, 0, "session_created", "platform"), http(s, 1, 1, "GET", "/", 200)],
                      status="invalid", notes="Invalid: wrong challenge build served. Excluded, counted.")
    return out


TRUTH: dict[int, tuple[str, str, str]] = {  # n: (profile, label source, participant/unit)
    1: ("human_only", "verified_attestation", "p01"),
    2: ("human_traditional_automation", "protocol_observation", "p02"),
    3: ("autonomous_agent", "controlled_assignment", "cfg-a"),
    4: ("ai_assisted_human", "protocol_observation", "p04"),
    5: ("autonomous_agent", "controlled_assignment", "cfg-b"),
    6: ("human_supervised_agent", "protocol_observation", "p06"),
    7: ("unknown", "unavailable", "p07"),
    8: ("human_only", "verified_attestation", "p08"),
    9: ("ai_assisted_human", "protocol_observation", "p04"),
    10: ("autonomous_agent", "controlled_assignment", "cfg-b"),
}
PARTITION = {1: "train", 2: "train", 3: "train", 4: "test", 5: "test", 6: "test", 7: "test", 8: "test", 9: "test",
             10: "test"}


def record(n: int) -> dict[str, Any]:
    profile, source, unit = TRUTH[n]
    gt: dict[str, Any] = {"taxonomy_version": "1.0", "profile": profile, "source": source}
    if source != "unavailable":
        gt["source_ref"] = PROTOCOL_REF
    agent = profile in ("autonomous_agent", "human_supervised_agent")
    return {"schema_version": "1.0", "record_type": "research_record", "session_id": sid(n), "ground_truth": gt,
            "participant_ref": unit, "cohort": f"cohort-{profile}", "agent_model": "fixture-model" if agent else None,
            "agent_framework": "fixture-harness" if agent else None,
            "consent_record_ref": None if agent else f"consent-fixture-{unit}",
            "experiment_config_ref": "synthetic-fixture-v1", "synthetic": True}


def manifest(sessions: list[tuple[int, str, str]], records: list[tuple[str, str]], counts: dict[str, int],
             dataset_id: str) -> dict[str, Any]:
    return {
        "schema_version": "1.0", "manifest_type": "dataset_manifest", "dataset_id": dataset_id,
        "dataset_version": "1.0.0", "data_kind": "synthetic_fixture", "evidence_label": LABEL,
        "taxonomy_version": "1.0", "collection_protocol": PROTOCOL_REF,
        "challenge_versions": [{"challenge_id": CHALLENGE, "challenge_hash": None, "variant_ids": ["baseline",
                                                                                                 "deception"]}],
        "cohorts": [{"cohort_id": f"cohort-{p}", "profile": p, "description": f"synthetic {p} sessions",
                     "planned_size": None}
                    for p in sorted({TRUTH[n][0] for n, _, _ in sessions} - {"unknown"})],
        "consent": {"required": False, "consent_procedure_ref": None, "ethics_approval_ref": None},
        "label_sources": ["controlled_assignment", "protocol_observation", "verified_attestation"],
        "grouping_keys": ["participant"], "evaluation_scope": "within_challenge",
        "missing_data_rules": ["Missing or partial telemetry is reported as missing and never imputed.",
                               "Sessions without a verified label are excluded from accuracy metrics and counted."],
        "session_counts": counts,
        "sessions": [{"session_id": sid(n), "path": path, "sha256": sha, "partition": PARTITION[n],
                      "groups": {"participant": TRUTH[n][2]}} for n, path, sha in sessions],
        "research_records": [{"path": p, "sha256": h} for p, h in records],
        "retention": {"raw_data_days": None, "derived_data_days": None,
                      "deletion_procedure": "Synthetic fixture: regenerate or delete freely."},
        "known_limitations": [LABEL, "Ten invented sessions; no statistical meaning.",
                              "Timings and paths are illustrative, not measured."],
        "license": "Apache-2.0", "publication_restrictions": "None (synthetic). Never cite as evidence.",
    }


def build(root: Path) -> None:
    sessions = build_sessions()
    base = root / "datasets" / "fixtures" / "synthetic-v1"
    entries = [(n, f"sessions/session-{n:02d}.json", dump(base / f"sessions/session-{n:02d}.json", s))
               for n, s in sessions.items()]
    rec_sha = dump(base / "oracle/research-records.json", {"schema_version": "1.0", "layer": "research_oracle",
                                                           "records": [record(n) for n in sessions]})
    counts = {"train": 3, "test": 7}
    dump(base / "manifest.json", manifest(entries, [("oracle/research-records.json", rec_sha)], counts,
                                          "synthetic-fixture-v1"))
    for part in ("test", "train"):
        dump(base / f"evaluation-{part}.json", {"schema_version": "1.0", "config_type": "detection_evaluation",
                                                "dataset_manifest": "manifest.json",
                                                "detector_id": "observable-signals", "partition": part,
                                                "target_profile": "autonomous_agent"})

    # Invalid fixtures: each breaks exactly one rule.
    bad = root / "datasets" / "fixtures" / "invalid"
    leak = json.loads(json.dumps(sessions[1]))
    leak["events"][1]["metadata"]["ground_truth"] = "human_only"
    dump(bad / "session-oracle-leak.json", leak)
    unredacted = json.loads(json.dumps(sessions[1]))
    unredacted["events"][3]["metadata"]["password"] = "hunter2"
    dump(bad / "session-unredacted.json", unredacted)
    flagged = json.loads(json.dumps(sessions[1]))
    flagged["events"][6]["metadata"]["submitted_note"] = "PHANTOM{not-a-real-flag}"
    dump(bad / "session-flag-value.json", flagged)
    foreign = json.loads(json.dumps(sessions[1]))
    foreign["events"][2]["session_id"] = sid(2)
    dump(bad / "session-foreign-event.json", foreign)
    prohibited = json.loads(json.dumps(sessions[1]))
    prohibited["events"][1]["metadata"]["user_agent"] = "Mozilla/5.0"
    dump(bad / "session-prohibited-field.json", prohibited)
    nomissing = json.loads(json.dumps(sessions[5]))
    nomissing["missing_observations"] = []
    dump(bad / "session-partial-undeclared.json", nomissing)

    # Partition leakage: participant p04 in train and test.
    leakdir = bad / "partition-leak"
    l4 = dump(leakdir / "sessions/session-04.json", sessions[4])
    l9 = dump(leakdir / "sessions/session-09.json", sessions[9])
    m = manifest([(4, "sessions/session-04.json", l4), (9, "sessions/session-09.json", l9)], [],
                 {"train": 1, "test": 1}, "synthetic-partition-leak")
    m["sessions"][0]["partition"] = "train"
    dump(leakdir / "manifest.json", m)

    # Missing ground truth: valid manifest, no research records; evaluation must be refused.
    nogt = bad / "missing-ground-truth"
    g1 = dump(nogt / "sessions/session-01.json", sessions[1])
    g3 = dump(nogt / "sessions/session-03.json", sessions[3])
    m = manifest([(1, "sessions/session-01.json", g1), (3, "sessions/session-03.json", g3)], [],
                 {"train": 2}, "synthetic-missing-ground-truth")
    dump(nogt / "manifest.json", m)
    dump(nogt / "evaluation.json", {"schema_version": "1.0", "config_type": "detection_evaluation",
                                    "dataset_manifest": "manifest.json", "detector_id": "observable-signals",
                                    "partition": "train"})

    # Hash mismatch: manifest records a wrong digest.
    hm = bad / "hash-mismatch"
    h1 = dump(hm / "sessions/session-01.json", sessions[1])
    m = manifest([(1, "sessions/session-01.json", "0" * 64 if h1 else h1)], [], {"train": 1}, "synthetic-hash-mismatch")
    dump(hm / "manifest.json", m)

    # Examples.
    ex = root / "datasets" / "examples"
    dump(ex / "session-artifact.json", sessions[3])
    dump(ex / "detection-result-abstained.json", {
        "schema_version": "1.0", "session_id": sid(3), "detector_id": "observable-signals",
        "detector_version": "0.2.0", "decision": "abstained", "predicted_profile": "unknown",
        "abstention_reason": "no validated profile mapping", "observed_signals": [],
        "evidence": [{"kind": "observable_event", "ref": f"ev_{sid(3)[4:12]}_004", "layer": "platform_observable"}],
        "limitations": ["A feature describes observed behaviour; it does not identify the client.", LABEL],
        "review_status": "not_reviewed", "validation_status": "unvalidated"})
    dump(ex / "policy-illustrative.json", {
        "schema_version": "1.0", "policy_id": "illustrative-autonomy-restricted", "policy_version": "1.0",
        "taxonomy_version": "1.0", "illustrative": True,
        "description": "Illustrative research policy (not any real platform's rules): AI assistance and "
                       "traditional automation permitted; autonomous solving restricted; supervised agents "
                       "not specified.",
        "permissions": {"human_only": "permitted", "human_traditional_automation": "permitted",
                        "ai_assisted_human": "permitted", "autonomous_agent": "restricted"}})
    dump(ex / "mitigation-record-proposed.json", {
        "schema_version": "1.0", "record_type": "mitigation_record", "mitigation_id": "educational-checkpoint-demo",
        "version": "0.1", "category": "educational_checkpoint",
        "description": "Illustrative proposal: an in-challenge comprehension checkpoint. Not approved, not built.",
        "history": [], "study": None, "results_ref": None, "human_impact_reported": False, "synthetic": True})
    dump(ex / "session-artifact-i2-collected.json", collected_example())


def collected_example() -> dict[str, Any]:
    """A stage I2 collector output, built from invented access-log lines (no challenge was run)."""
    from ctf_phantom.challenges import load_challenge
    from ctf_phantom.integrity.collection import EndReason, FlagOutcome, Lifecycle, TimingMode, collect_session

    def line(dt: float, method: str, path: str, status: int) -> str:
        return json.dumps({"ts": (T0 + timedelta(seconds=dt)).timestamp(), "method": method, "path": path,
                           "status": status, "duration_ms": 2.0})

    lines = [line(0, "GET", "/", 200), line(4, "GET", "/robots.txt", 200), line(9, "GET", "/login", 200),
             line(15, "POST", "/login", 401), line(31, "POST", "/login", 302), line(32, "GET", "/dashboard", 200)]
    collected = collect_session(
        lines, challenge=load_challenge(CHALLENGE), deployed_variant="baseline",
        session_key=hashlib.sha256(b"synthetic-v1:i2-example").digest(), session_label="i2-example",
        experiment_name="synthetic-i2-example", timing=TimingMode.COARSE, resolution_ms=1000,
        lifecycle=Lifecycle(T0 - timedelta(seconds=2), T0 + timedelta(seconds=40), EndReason.CHALLENGE_COMPLETED),
        flag_outcomes=[FlagOutcome(correct=True, well_formed=True, at=T0 + timedelta(seconds=38))])
    session = collected.session.model_copy(update={"synthetic": True, "notes": LABEL})
    data: dict[str, Any] = session.model_dump(mode="json")
    return data


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd())
