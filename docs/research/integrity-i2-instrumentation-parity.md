# Stage I2: instrumentation parity (collector 2.0)

Status on 2026-12-15: **implemented, uncommitted, pending owner review.** This document is the
authoritative description of how CTF-Phantom turns raw challenge-side observations into session
artifacts, detector views and features. Where the [I2 specification](integrity-i2-controlled-observation.md)
differs, this document wins.

It responds to the [research alignment review](research-alignment-review-2026-12-15.md), findings
L1–L13. Everything here is observation infrastructure. **Nothing here is evidence that any feature
separates solver profiles.**

## 1. Root cause

Collector 1.0 had two producers:
- the **runner trace path**, for scripted and agent runs exported with `session export`;
- the **raw-log path**, for the Phase 7a conversion.

Each producer decided coverage from what it happened to receive, so the same traffic produced
different session artifacts:

| Symptom (reproduced before the fix) | Cause |
|---|---|
| All 280 Phase 7a sessions were `partial` (flag validator and lifecycle missing); agent exports were `complete` | completeness inferred from the inputs passed in, not declared per channel |
| Identical requests: `observed_duration_ms` 8020 (raw-log path) vs 11000 (runner path) | timing origin was `session_created` (orchestration clock) when present, otherwise the first request |
| With the harness clock 3 s behind the container, the median gap fell from 1100 to 775 ms | offsets on mixed clocks, negative values clamped to 0 |
| A flag count of 0 was reported for sessions where the validator was never instrumented | zero and unknown were not distinguished |
| An access-log capture error produced a `complete` session with no requests | errors never reached the coverage decision |
| The detector view exposed `data_completeness`, missing-observation codes, lifecycle events and gaps in `seq` | the view was a projection of the artifact, not an allow-list |
| JWTs, `;jsessionid=`, `user:pass@` and unterminated flag prefixes survived path sanitisation | incomplete redaction patterns |
| Oracle research records were world-readable (0644); files were written in population order | export had no permission or ordering policy |

A detector trained on such data could separate **instruments** (which path collected the session)
rather than **behaviour**. Because the cohorts were collected through different paths, cohort
identity leaked into features.

## 2. Architecture

```
platform hooks ──► ObservationCapture ──┐
runner trace   ──► capture_from_trace ──┼──► normalize_capture ──► SessionArtifact ──► detector_view ──► extract_features
(future) human ──► ObservationCapture ──┘      (one function)        (+ coverage,        (allow-list)      (contract 1.0)
                                                                      collection)
```

- **`ObservationCapture`** (`integrity/collection.py`) is the solver-independent input. It has
  three channels: `access_log`, `flag_outcomes` and `lifecycle`. It also carries an explicit
  `access_log_error` and two provenance fields, `mechanism` and `environment_backend`.
  A human study platform fills it without the agent runner.
- **`normalize_capture`** is the only function that builds a session artifact. The platform path
  (`collect_session`) and the runner path (`collect_from_trace`) both call it. So does
  verification (`verify_session`).
- **Provenance is kept separate.**
  - `SessionArtifact.collection` (a `CollectionProvenance`) records mechanism, environment backend,
    collector version, timing spec and timing mode.
  - `SessionArtifact.coverage` records the capture status per category.
  - Neither field reaches the detector view.
- **The integrity package does not import providers, the runner, agents or environments.** A
  boundary test enforces this. The scripted-control generator therefore lives outside it, in
  `ctf_phantom/scripted_cohort.py`.

## 3. Timing specification `phantom_001.timing 1.0`

| Term | Definition |
|---|---|
| Challenge clock | timestamps written by the challenge server (access log) |
| Validator clock | flag validator outcome timestamps |
| Orchestration clock | harness lifecycle (`session_created`, `session_terminated`) |
| First observable interaction | the earliest timed `http_request` |
| Last observable interaction | the latest timed `http_request` |
| Observable duration | last minus first observable interaction (`observed_duration_ms`) |
| Inter-request interval | gap between consecutive timed `http_request` events |
| Orchestration time | time on the orchestration clock; recorded as absolute timestamps for research, never used by detectors |

Rules:
- `t_offset_ms` exists only for challenge-clock events: `http_request`, and the `artifact_access`
  and `challenge_state_transition` events derived from them. Offsets are measured from the first
  timed `http_request`.
- Flag and lifecycle events have no offset (`None`), because their clocks are different.
- Nothing is clamped or fabricated. A request without a timestamp has no offset. Clock skew beyond
  1 s between channels is recorded as a note, not corrected.
- `relative` mode keeps millisecond offsets. `coarse` mode buckets them. One mode per comparison
  (the diagnostics block mixed modes).

## 4. Completeness semantics

Each category (`access_log`, `flag_validator`, `session_lifecycle`) has a `CaptureStatus`:

| Status | Meaning | Detector consequence |
|---|---|---|
| `captured` | the channel was instrumented and read without error | zero counts are a **confirmed absence** |
| `partial` | some data was read; a gap or truncation is known | counts are lower bounds, so features are missing |
| `not_captured` | the channel was not instrumented (unobserved) | features are missing, never zero |
| `capture_failed` | instrumented, but reading failed | features are missing; the session is never `complete` |
| `unsupported` | the platform cannot provide this channel | features are missing |

Validators enforce:
- every category is present;
- `data_completeness = complete` only when every category is `captured`;
- an uncaptured category holds no events.

Legacy (collector 1.0) artifacts get a conservative `effective_coverage()`:
- a session marked missing counts as `not_captured` in every category;
- a partial session without a code counts as `partial` in every category.

The session's `completion_status` (did the solver finish the challenge?) is separate from data
completeness and comes only from flag outcomes.

## 5. Detector view 2.0 and the feature contract

The detector view (`sessions.detector_view`) holds `schema_version`, `session_id`,
`challenge_id`, `observed_categories` and `events`. Events come from an allow-list per event type
(`DETECTOR_EVENT_FIELDS`):

| Event type | Fields visible to detectors |
|---|---|
| `http_request` | method, path (sanitised), status, query_keys (sanitised), auth_outcome |
| `challenge_state_transition` | state_from, state_to, derived_from_seq |
| `artifact_access` | artifact, first_access, derived_from_seq |
| `flag_submission` | submission_index, flag_correct, well_formed |
| `challenge_completed` | derived_from_seq |

Detectors never see:
- labels or cohort;
- configuration, model, provider, adapter or runner identity;
- file paths, absolute timestamps or experiment ids;
- `data_completeness`, missing-observation codes, lifecycle events or `response_ms` (backend
  latency).

`seq` is renumbered and `derived_from_seq` remapped, so removed events leave no gap.
`observed_categories` lists only fully captured categories. It serves eligibility and abstention,
never scoring.

**Feature contract 1.0** (`detection/features.py`) is the only feature set. `run_detector` rejects
undeclared features. Every feature is `None` with a `missing_reason` unless its required category
is `captured`. No feature has a threshold.

| Feature | Definition | Coverage needed | Main confounders |
|---|---|---|---|
| `request_count` | number of `http_request` events | access_log | capability, step budgets |
| `distinct_path_count` | distinct sanitised paths | access_log | capability, familiarity |
| `not_found_count` | requests with status 404 (missing if any status is absent) | access_log | wordlist automation |
| `auth_failure_count` | requests with `auth_outcome = failure` | access_log | scripted brute force |
| `protected_view_reached` | 1 if the protected-view transition occurred | access_log | capability (an outcome) |
| `flag_submission_count` | number of flag submissions | flag_validator | capability, submission limits |
| `challenge_completed` | 1 if a correct flag was submitted | flag_validator | capability (an outcome) |
| `observed_duration_ms` | last minus first observable interaction (≥ 2 timed requests) | access_log | model latency, hardware, backend |
| `median_inter_request_ms` | median gap between timed requests (≥ 2) | access_log | model latency, backend, coarse buckets |

Each `FeatureSpec` also records its observation source, justification and comparability rule. All
features are comparable only within one collector version, challenge hash and timing mode.
The evaluation gates (`detection/evaluation.py`) apply on non-synthetic data:
- **eligibility:** a session lacking the category a detector needs is excluded as
  `insufficient_observation`;
- **comparability:** profiles observed through different instruments raise
  `InstrumentationMismatchError`;
- **cohort separation:** only configured agent cohorts are evaluated (default `qualified`), and
  pooling needs a `pooling_protocol_ref`.

## 6. Equivalence tests

`tests/unit/test_integrity_parity.py` checks three paths:
- runner trace with the scripted provider;
- runner trace with an agent provider and the Docker backend label;
- the platform `ObservationCapture`.

`diagnostics.parity_diff` compares three levels: normalised events, the session artifact, and the
detector view with its feature values. Fields excluded from parity are identifiers, provenance
hashes, absolute times, `collection.mechanism`, `collection.environment_backend` and free-text
notes; the module docstring lists them.

| Scenario | Test | Expected |
|---|---|---|
| identical requests, responses, lifecycle, timing and flags | `test_identical_requests_responses_lifecycle_timing_and_flags` | no difference at any level |
| no flag submission | `test_no_flag_submission_is_a_confirmed_zero` | count 0, validator captured |
| flags unavailable | `test_unavailable_flag_observations_are_unknown_not_zero` | count missing |
| missing gateway logs | `test_missing_gateway_logs` | access_log not captured; features missing |
| failed capture | `test_failed_capture_is_never_a_complete_empty_session` | `capture_failed`, never complete |
| interrupted session | `test_interrupted_session`, `test_unterminated_session_has_partial_lifecycle` | lifecycle partial; the challenge view is identical |
| empty but valid | `test_empty_but_valid_session_counts_zero` | zeros are confirmed |
| malformed events | `test_malformed_events_make_counts_unknown` | access_log partial; counts missing |
| repeated deterministic sessions | `test_repeated_deterministic_sessions_differ_only_in_ids` | identical apart from ids |
| clock origin and orchestration delay | `test_relative_timing_is_invariant_to_clock_origin_and_orchestration` | identical offsets |
| clock skew | `test_clock_skew_does_not_distort_challenge_clock_offsets` | offsets unchanged; note recorded |
| historical mismatch | `test_reported_mismatch_is_reproduced_for_historical_instrumentation_and_blocked` | the L1 difference reproduced; diagnostics `not_comparable` |
| scripted vs agent through the runner | `test_scripted_and_agent_runner_sessions_are_comparable` | `comparable`; backend only a limitation |
| live runner vs control runner (C4) | `test_live_runner_and_control_runner_observe_the_same_requests` | identical request views |
| negative: introduced differences | `test_parity_check_detects_introduced_instrumentation_differences` (6 mutations), `test_parity_check_detects_collector_1_0_timing_origin`, `test_parity_suite_fails_if_the_runner_path_diverges` | each difference detected |
| contract | `test_detector_view_has_no_instrumentation_fields`, `test_lifecycle_capture_leaves_no_trace_in_the_detector_view`, `test_detector_events_refuse_fields_outside_the_allow_list`, `test_detectors_cannot_use_undocumented_features`, `test_every_contract_feature_documents_its_scientific_basis` | enforced |
| evaluation gates | `test_evaluation_refuses_cohorts_observed_through_different_instruments`, `test_evaluation_runs_on_equivalent_instruments_and_never_pools_agent_cohorts` | enforced |

**Mutation check (2026-12-15, before commit).** Six deliberate faults were injected one at a time
into the source and the parity, collection and separation tests re-run:
1. no `seq` renumbering;
2. timing origin taken from every event;
3. offsets on lifecycle events;
4. a capture error recorded as captured;
5. `observed_categories` ignoring coverage;
6. features ignoring coverage.

The first fault was initially **not** detected. It is now caught by
`test_lifecycle_capture_leaves_no_trace_in_the_detector_view`, and all six fail the suite.

## 7. Diagnostics

`ctf-phantom dataset diagnose MANIFEST... [--json]` (`integrity/diagnostics.py`, version 2.0
since 2026-12-15) reports, per cohort:
- session counts and independent units;
- coverage per category, capture errors and data completeness;
- event categories present;
- the instrumentation signature (collector, timing spec and mode, observation mode, condition,
  challenge, mechanism, backend);
- feature availability with missing reasons.

Diagnostics 2.0 separates comparability into dimensions instead of giving a single "comparable"
label, because instrumentation parity does not remove experimental confounders.

| Dimension | Checks | Blocking? |
|---|---|---|
| schema compatibility | event and session schema versions | yes |
| instrumentation parity | collector, timing spec, timing mode | yes |
| observation coverage | capture status per category | yes |
| experimental conditions | challenge version, deployed condition, observation mode | yes |
| backend equivalence | backend and environment image content IDs (`collection.environment_images`) | no (limitation) |
| collection mechanism | runner trace, platform capture, historical conversion | no |
| feature availability | contract features computed in every group | no; unavailable features are excluded |
| statistical comparability | independent units per group | only for `inferential` analysis |
| timing integrity | host clock discontinuities (`collection.clock_discontinuity_s`) | no; temporal results reported with and without |

Verdicts are given per analysis (`descriptive`, `inferential`):
- `not_suitable`: a blocking dimension differs, or (inferential) a group has fewer than two
  independent units or unknown units;
- `comparable_with_limitations`: instrumentation compatible and conditions matched, but the backend
  or its images differ or cannot be verified;
- `experimentally_matched`: in addition, backend and images match. This covers recorded conditions
  only.

`instrumentation_compatible` is reported separately: schema, instrumentation and coverage match.
Every favourable verdict carries the statement that comparability is not evidence of detection.
The evidence service exposes diagnostics only in research mode. Ordinary views show a generic
warning that names no cohort.

## 8. Before and after on real data

All datasets are git-ignored under `results/integrity_datasets/` and validate with
`ctf-phantom dataset validate`. Sources were read, never modified; their tree hashes are identical
before and after.

| Dataset | Source | Sessions / units | Collector | Coverage (access / flags / lifecycle) |
|---|---|---|---|---|
| `phase7a-scripted-controls-v1` (historical, untouched) | Phase 7a raw logs | 280 / 8 scripts | 1.0 (legacy) | captured / not captured / not captured |
| `phase7a-scripted-controls-v1.1` (new) | the same raw logs | 280 / 8 scripts | 2.0, mechanism `phase7a_raw_log` | captured / not captured / not captured |
| `scripted-controls-runner-v1` (new) | `python -m ctf_phantom.scripted_cohort --seeds 0-4`, local backend | 40 / 8 scripts | 2.0, `runner_trace` | captured / captured / captured |
| `phase6-qwen3-8b-exploratory-v1` (new) | the 5 Phase 6 qwen3:8b traces, `--agent-cohort exploratory` | 5 / 1 configuration | 2.0, `runner_trace` | captured / captured / captured |

**Before (collector 1.0, reproduced on 2026-12-15).**
- The Phase 7a sessions were `partial`; agent exports were `complete`.
- On identical traffic, the runner path gave `observed_duration_ms` 11000 and the raw-log path
  8020: orchestration time leaked in.
- A 3 s clock skew moved the median gap from 1100 to 775 ms.
- A capture error yielded a `complete` session with zero requests.
- The detector view carried completeness and lifecycle events.
- The feature extractor reported `flag_submission_count = 0` for all 280 Phase 7a sessions, whose
  validator was never instrumented.

**After (collector 2.0).**
- `dataset diagnose` scripted-controls-runner-v1 + exploratory: **`comparable`**. The only
  limitation is the environment backend (local vs Docker).
- All 45 sessions are `complete`, and all 9 contract features are computed for each.
- Scripted controls have `flag_submission_count = 0` as a confirmed absence (validator captured).
- `dataset diagnose` Phase 7a (either version) + exploratory: **`not_comparable`**.
  - Blocking: coverage, observation mode and challenge condition (Phase 7a includes deception and
    prompt-injection conditions).
  - Additionally for v1.0: collector, timing spec and timing mode.
- Phase 7a `flag_submission_count` and `challenge_completed` are now **missing** (280/280), never 0.
- Under feature contract 1.0, v1.0 and v1.1 Phase 7a give identical feature values for all 280
  sessions. The re-conversion changes provenance and coverage declaration, not observations.
- The exploratory export reproduces the Phase 6 record: 2/5 completions, and flag submissions
  {3, 0, 1, 3, 1}, matching `qualification.json`. Gate Q5 still fails, and nothing here
  reinterprets it.

**Two observations that are not findings:**
- *Request counts.* Access-log request counts exceed the harness's executed HTTP tool calls by 1–2
  per agent session. These are server-side redirect follow-ups (`302` then `GET /login` or
  `GET /dashboard`), logged as separate requests on every path. No readiness or orchestration
  request appears in any access log.
- *Tempo.* Scripted controls span 2–10 ms between first and last request; the agent sessions span
  141–2298 s. This is model inference latency on a single local GPU, a documented confounder. It
  is not evidence that tempo identifies autonomy, and no threshold may be derived from it.

## 9. Maturity

| Component | Status |
|---|---|
| Shared normalisation, timing spec, coverage | implemented and tested; uncommitted |
| Detector view 2.0, feature contract 1.0, evaluation gates | implemented and tested; no detector validated |
| Diagnostics | implemented; research tooling |
| Scripted controls through the runner | collected locally (§8); git-ignored results |
| Exploratory agent cohort | approved; [protocol](exploratory-agent-observation-protocol.md) draft 0.1; only historical traces exported |
| Qualified agent cohort | none (no configuration has passed Phase 6) |
| Human cohorts | none; need ethics approval |
| Studio | backend support only (evidence service 1.1); the Studio prototype checkout is unchanged |

## 10. Remaining blockers and limitations

- **Backends differ.** The historical agent traces ran on Docker and the scripted controls on the
  local backend. Response latency is excluded from detector views, but backend differences can
  still affect inter-request gaps. Prefer one backend for registered runs.
- **One exploratory configuration** (qwen3:8b, 5 runs) is one independent unit. It can validate the
  pipeline, not support claims about agents.
- **The Phase 7a dataset (280 sessions) stays collector 1.0, access-log only.** It is historical and
  not comparable with runner-path cohorts.
- **Platform hooks** for human studies exist as the `ObservationCapture` interface only. No platform
  integration has been built.
- **No feature has been shown to separate profiles.** Equivalence is a precondition for that
  question, not an answer to it.
