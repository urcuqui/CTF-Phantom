# Human baseline: prerequisites for an authorised cohort

Version 0.1, 2026-12-15. This is a review of the
[participant study protocol](participant-study-protocol.md) (draft 0.1) against what the
observation pipeline now provides.

**No participant has been recruited, observed or recorded.** None will be under this document. No
simulated session is, or may be, presented as human data.

## 1. Why a human baseline is required

Every claim that a detector "preserves legitimate participation" needs measured false-positive
behaviour on real, consented people, per legitimate profile. Scripted controls cannot stand in for
this, and neither can agents of any maturity
([cohort definitions](cohort-definitions.md) §4). Until a human cohort exists:
- every human false-positive rate is **unavailable**;
- no human-versus-agent statement is permitted.

## 2. Prerequisites

| # | Area | Status | What is needed before any session |
|---|---|---|---|
| 1 | **Ethics approval** | open | responsible institution and board (protocol §7.1); approval reference recorded in the dataset manifest (`consent.ethics_approval_ref`) |
| 2 | **Informed consent** | drafted (protocol §4) | approved consent text: what is recorded and what is not, purpose, retention, access, withdrawal, no effect on grades or rankings, disclosure that mitigations may exist |
| 3 | **Recruitment criteria** | open | channel, inclusion and exclusion, compensation (protocol §7.2); no recruitment through competitions or employers that could act on results |
| 4 | **Data minimisation** | implemented on the challenge side | challenge-side telemetry only (`telemetry-specification.md`); no device data, User-Agent, IP, keystrokes, screens or request bodies. The collector already redacts emails, tokens, JWTs, session parameters and credentials in paths |
| 5 | **Pseudonymisation** | implemented | keyed session ids; the key stays with the responsible researcher, outside the repository; participant references are study pseudonyms |
| 6 | **Retention and deletion** | partially implemented | the manifest declares finite raw-data retention, which validation enforces for empirical human data; the periods are open (protocol §7.5); withdrawal deletes the data and records a count |
| 7 | **Challenge-side observation** | interface implemented, platform not built | `ObservationCapture` / `collect_session` is the solver-independent entry point. A study platform must still supply the access log, flag-validator outcomes and session lifecycle. Platform hooks do not exist yet |
| 8 | **Accessibility** | principle stated (protocol §4) | assistive-technology users included, analysed for differential impact, never as anomalies; accessible challenge UI checked before the study |
| 9 | **Ground-truth handling** | schema implemented | `verified_attestation` / `protocol_observation` label sources; unverifiable attestations become `unknown`, never inferred from behaviour; the verification method is open (protocol §7.3) |
| 10 | **Experimental conditions** | defined for agents | baseline deployment only for the first cohort; the same challenge hash and timing mode as the agent cohorts |
| 11 | **Participant-level analysis** | supported | the `participant` grouping key; sessions of one participant are dependent; intervals only over participants |

## 3. Comparability risks specific to humans

These must be resolved, or reported as limitations, before any human-versus-agent comparison:

- **Browser versus HTTP tool.**
  - Humans use browsers, which request assets and `/favicon.ico` and follow redirects
    automatically. The agents' `http_request` tool issues single requests.
  - This changes `request_count`, `distinct_path_count` and `not_found_count` for reasons unrelated
    to autonomy.
  - Either filter asset requests by a documented rule applied to every cohort, or treat these
    features as non-comparable.
- **Timing integrity.**
  - Human sessions have only the challenge server's wall clock. There is no runner, so
    `clock_discontinuity_s` is not measurable for them.
  - Temporal features for humans include breaks and interruptions by design, so they are not
    comparable with agent tempo.
- **Session boundaries.** A human session's start and end come from the platform lifecycle, not
  the runner. The lifecycle coverage semantics are the same (`session_lifecycle`).
- **Backend.** The study instances must run the same images as the agent cohorts, verified by
  content ID, or the backend dimension will report a limitation.
- **Instructions.** Human cohorts receive different instructions (protocol §3). The instructions are
  part of the condition and must be recorded per cohort.

## 4. What may be done before approval

Only work that touches no person:
- build the platform-side `ObservationCapture` integration and test it with scripted traffic,
  labelled as scripted;
- write the asset-request rule;
- draft the accessibility review.

Any data produced this way is scripted automation evidence, never human evidence.
