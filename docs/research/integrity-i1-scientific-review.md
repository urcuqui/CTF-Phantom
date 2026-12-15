# Stage I1 scientific correctness review

Review date: 2026-12-10, after the I1 commit `d80ade7` and before stage I2 was implemented. The
review covers `ctf_phantom.integrity` and its fixtures, asking whether what a detector or an
evaluation can see could lead to a wrong scientific conclusion.

Each finding has a status:

- **fixed**: a code change, with a regression test;
- **guarded**: a validator warns or refuses;
- **documented**: a known limit with no code fix, because the fix needs data or design that
  does not exist yet.

No finding involves real participant data: none exists.

## Summary

| # | Finding | Severity | Status |
|---|---|---|---|
| R1 | Free-text `missing_observations` reach detectors and can name the cohort | high | **fixed**: controlled codes, detector view schema 1.1 |
| R2 | Wilson intervals are reported even when sessions are not independent | high | **fixed**: withheld, with `interval_status` |
| R3 | A partitioned session without the primary grouping key silently becomes its own unit | high | **fixed**: validation error |
| R4 | Cohorts observed through different instruments are separable by instrument | high | **guarded**: warning; I2 uses one collector for every cohort |
| R5 | Variant-specific `signal_rule_id` and `signal` reveal the deployed condition | medium | **fixed in I2 collection**: not emitted; documented for the 0.2 mapping |
| R6 | Derived events repeat offsets and distort inter-event timing features | medium | **fixed**: timing features use recorded events only |
| R7 | A detector can return score semantics that contradict its specification | medium | **fixed**: `run_detector` refuses |
| R8 | In-sample ECE could be read as calibration evidence | medium | **fixed**: note in the output; documented |
| R9 | Experiment names and run ids in observable artifacts carry model and condition names | medium | **fixed in I2 collection**: keyed pseudonyms |
| R10 | Completeness can act as a cohort proxy | medium | **documented**; reported per profile in research view |
| R11 | Inter-event timing encodes network and host differences, not only behaviour | medium | **documented**; coarse and order-only timing modes |
| R12 | Absolute timestamps link sessions to calendars and to each other | low | **fixed in I2 collection**: absent by default |
| R13 | Abstention changes the denominator of every accuracy metric | info | already handled: coverage reported; documented |
| R14 | Taxonomy needed a class for scripted controls | info | **fixed**: taxonomy 1.1 `scripted_automation` |

## Ground-truth leakage

**Direct leakage.** None found. `DetectorView` is an allow-list with `extra="forbid"`.
Research records live in a separate file and layer. `run_detector` accepts only a `DetectorView`.
The I1 separation tests cover this.

**Indirect leakage through permitted fields.**

- **R1.** `missing_observations` was copied verbatim into the view. A protocol note such as
  "agent harness crashed before log capture" is a label. Missing observations are now written as
  `"<code>: <detail>"` with a controlled `MissingObservation` code. The view carries only the
  sorted set of codes, and anything else becomes `unspecified`. The view schema is now 1.1, and
  detectors declare the schema they support. Tests:
  - `test_missing_observation_free_text_is_reduced_to_codes`;
  - `test_missing_observations_are_coded_and_never_invented`.
- **R5.** The Phase 7a defender adapter labels requests with `signal` and `signal_rule_id`. These
  come from the deployed variant's indicators (`decoy_archive_requested` exists only in
  `deception`), so the rule id identifies the condition. The rule ids were already kept free of
  variant names, but their *presence* still reveals the condition. The I2 collector does not emit
  either field: a request is described by method, path, status and authentication outcome only.
  A decoy path still appears as a path, because the request was genuinely observed. The
  `events_from_defender_input` mapping (Phase 7a 0.2 → integrity) still carries them for
  historical fidelity. Datasets built from it must treat them as condition-revealing. Test:
  `test_no_variant_specific_signal_fields`.
- **R9.** Experiment names in this repository embed the model and the condition (for example
  `…qwen3_8b_baseline_qualification_v1`). Run ids embed variant and repetition. The I2 collector
  replaces both with keyed pseudonyms (`exp_…`, `ses_…`). Scrub tokens remove run ids,
  experiment names, variant ids and scenario ids from paths and query keys. Test:
  `test_oracle_values_never_reach_the_session_or_view`.

## Experiment metadata leakage

`SessionArtifact.experiment_id`, `challenge_condition`, `policy_version`, provenance and
wall-clock times are in the artifact but **not** in the detector view. The I2 trace bridge reads
these trace types:

- `run_started`: its model, provider, seed and experiment go to the research record only;
- `environment_ready`: the time the challenge became available;
- `flag_submission`: correct and well-formed only, never the submitted value;
- `environment_logs`;
- `run_finished`: the stop reason, collapsed to an operator-visible end reason, so that
  `refusal` and `provider_error` become `participant_ended`.

It never reads `llm_*`, `tool_*` or `agent_note` payloads. A sentinel test plants model, seed,
run id, experiment, prompt, reasoning and tool-result strings in a trace, and checks that none
reaches the session or the view (`test_trace_bridge_splits_observable_and_oracle`).

## Cohort-specific instrumentation

- **R4.** If agent sessions come from the trace bridge and human sessions from a different
  collector, a detector can separate them by instrument alone. Two examples: one source records
  `response_ms` and another does not, or one records lifecycle and another does not.
  `validate_manifest` now compares observation sources across ground-truth profiles and warns
  when they differ. `dataset inspect` reports the per-profile instrumentation table, a
  research-only view (`test_instrumentation_by_cohort_is_flagged`).

  Mitigation by design: I2 uses **one** collector (`phantom_001.observation` 1.0) for agent
  traces and for the Phase 7a scripted controls. A future human cohort must use the same
  collector on the same challenge deployment.
- The check compares observation sources, not event-type sets. Event-type sets legitimately
  differ by behaviour: a solver who never submits a flag has no `flag_submission`. A difference
  in *available instrumentation* shows up instead as different `missing_observations` codes per
  cohort (R10).

## Partition contamination and repeated-session dependence

- **R3.** `partition_overlaps` checks that no grouping unit spans partitions. A session without
  the primary grouping key used to escape that check and counted as an independent unit. It is
  now an **error** for any session in train, validation or test. Unassigned sessions only warn
  (`test_partitioned_sessions_need_the_primary_grouping_key`).
- **R2.** Wilson intervals assume independent Bernoulli trials. When a metric's denominator
  counts more sessions than independent units (participants or agent configurations), the
  interval is now **withheld** (`wilson95: null`), and `interval_status` says why. It used to be
  printed with a note. No replacement interval is offered: a cluster-aware method (for example
  a cluster bootstrap over units) needs enough units to be meaningful, and none of the current
  datasets has them (`test_intervals_are_withheld_when_sessions_are_not_independent`).
- Phase 7a scripted controls: 280 sessions come from 8 scripts (C1, C2, C4–C9; C3 is not realisable and C10 was not run on held-out seeds), run in 14
  script × deployment cells with 20 seeds each. The script configuration is the independent unit
  for any question about the scripts. The dataset declares
  `agent_configuration` as its primary grouping key, so any interval over it is withheld.

## Calibration, missing data and abstention

- **R7.** `DetectionResult` already refused a score without semantics. `run_detector` now also
  refuses a result whose `score_semantics` differs from the detector's specification, so a
  detector cannot quietly upgrade an unvalidated score to a probability.
- **R8.** ECE is computed only for `calibrated_probability` detectors. When it is computed on the
  evaluated partition, it measures calibration on that sample; it does not establish
  calibration. The output now says so. A calibration record must come from a partition separate
  from the one evaluated.
- **Missing data.** Missing observations are never evidence. Features report `missing_reason`
  rather than zero, the reference detectors abstain on incomplete data, and evaluation counts
  exclusions. **R10:** completeness itself can still be a proxy. If agent sessions are complete
  more often than human sessions, a detector that abstains on partial data has different coverage
  per cohort. Per-profile coverage must be reported alongside per-profile FPR. The research view
  of `dataset inspect` makes the comparison possible. No automated check is added, because no
  threshold for "too different" can be justified yet.
- **R13. Abstention.** Precision, recall and FPR are computed on covered sessions. Coverage is
  reported with its own denominator. A detector that abstains on hard cases can show high
  precision at low coverage, so every result reports both.

## Relative timing

- **R6.** Derived events (state transitions, artifact access, completion) repeat the offset of the
  event they came from. Counted as events, they add zero gaps: on the collector test session, the
  median inter-event gap fell from 1100 ms to 480 ms. Timing features now use recorded events
  only (`test_timing_features_ignore_derived_events`).
- **R11.** Inter-event timing mixes solver behaviour with network latency, host load, model
  inference speed and container clocks. Cross-host comparisons are confounded. The collector
  offers three modes:
  - `relative` (ms offsets);
  - `coarse` (offsets floored to a bucket, response time to 10 ms);
  - `order_only` (no timing).

  A dataset should choose the coarsest mode its research question allows.
- **Cross-source ordering.** The access log (container clock) and flag-validator outcomes (harness
  clock) are ordered by time only when every event is timed. Ordering across sources is then
  approximate. When any flag outcome lacks a time, flags are placed after access events and
  `flag_submission_order_unknown` is recorded.
- **R12.** Absolute times are omitted from artifacts by default (`include_absolute_times=False`).
  Offsets are measured from the session start, or from the first event when there is no
  lifecycle. The detector view converts any absolute times to offsets.

## What this review does not establish

- That any feature separates any cohorts. There is no agent cohort that engages with the
  challenge (Phase 6 incomplete) and no human cohort.
- That the controlled vocabularies are complete. They will grow with new instruments, each
  growth versioned.
- Independence structure beyond the declared grouping keys. Shared infrastructure (one host, one
  day) can induce dependence that no key records.
