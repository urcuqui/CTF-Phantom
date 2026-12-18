# Detection Framework

Stage I1, 2026-12-10. Code: `ctf_phantom.integrity.detection`.

**Status: infrastructure only.**
- No detector is validated.
- Both registered detectors abstain on every session by design.
- Nothing here shows that autonomous agents can be detected.

That question needs labelled data and a pre-registered evaluation
([ctf-agent-detection-protocol.md](research/ctf-agent-detection-protocol.md)).

## 1. Relation to the Phase 7a detectors

Phase 7a built two **signal** detectors over defender streams (`decoy_signal`, `auth_sequence`,
in `ctf_phantom.defender.detectors`). They decide whether a signal fired, not who the client was.
Their held-out evaluation showed both fire on simple non-agent scripts
([results](research/phase-7a-heldout-control-results.md)). They are unchanged and remain governed
by protocol v1.0.

The integrity layer adds **profile-level** detection: a prediction over the
[solver taxonomy](solver-taxonomy.md), with abstention.

## 2. Interface

```
SessionArtifact ──detector_view()──► DetectorView ──run_detector(detector, view)──► DetectionResult
   (platform-observable)                (allow-list)                                  (validated)
ResearchRecord (oracle) ─────────────────────────────── used only by evaluation, never by detectors
```

- **`DetectorView`** holds the session id, challenge id, completion status, data completeness,
  missing observations, and events with relative offsets. Its `extra='forbid'` setting stops
  anything else being added.
- **`Detector`** is a protocol: a `spec: DetectorSpec` and a pure `detect(view) -> DetectionResult`.
- **`run_detector`** refuses any input that is not a `DetectorView`, checks the input schema
  version, and checks that the result names the right session, detector and version.

### `DetectorSpec`

Every detector declares:

| Field | Meaning |
|---|---|
| `detector_id`, `version` | identity (semantic version) |
| `supported_input_schema`, `taxonomy_version` | compatibility |
| `required_observations` | event types the detector needs |
| `features` | explicit `FeatureSpec`s: definition, unit, required events, when the feature is missing |
| `output_semantics` | what a decision means and does not mean |
| `score_semantics` | `none`, `unvalidated_score` or `calibrated_probability` |
| `limitations` | stated, not implied |
| `configuration`, `configuration_sha256` | configuration provenance |
| `validation_status` | `unvalidated` by default; changes only with an evaluation record |

### `DetectionResult`

Rules enforced by the schema:
- **Abstention is first-class.** `decision` is `profile_predicted` or `abstained`. An abstention
  predicts `unknown` and gives a reason. Predicting `unknown` *is* abstaining.
- **A prediction needs evidence.** A profile prediction must cite evidence, and every evidence
  reference must be platform-observable.
- **A score is not a probability.** A score must declare its semantics. `confidence` exists only
  for `calibrated_probability`, which must cite a calibration record and lie in [0, 1].
- **Signals are not classifications.** `observed_signals` lists behaviours seen, such as a decoy
  request. A signal can be reported while the detector abstains.
- **Results start unreviewed.** `review_status` starts at `not_reviewed`.

Example: [`datasets/examples/detection-result-abstained.json`](../datasets/examples/detection-result-abstained.json).

## 3. Features

`extract_features(view)` computes explicit, deterministic features:

| Feature | Definition |
|---|---|
| `request_count` | HTTP requests |
| `distinct_path_count` | distinct paths |
| `not_found_count` | 404 responses |
| `auth_failure_count` | failed authentications |
| `signal_event_count` | events carrying a platform signal |
| `flag_submission_count` | flag submissions |
| `observed_duration_ms` | last minus first event offset |
| `median_inter_event_ms` | median gap between timed events |

A feature is either computed or **missing with a reason**. It is never imputed. Missing is not
zero and not suspicious.

None of these features is, on its own, evidence of autonomous AI activity. Request rate, solve
speed, regular timing, tool use and 404 probing all occur in human and conventional-automation
sessions.

## 4. Registered detectors

| Id | Version | Behaviour |
|---|---|---|
| `abstain-reference` | 1.0.0 | Always abstains. The null reference: coverage 0, no errors. |
| `observable-signals` | 0.1.0 | Reports features and observed platform signals, with evidence references; always abstains on the profile. |

**No thresholds are shipped.** None has been justified by data. Experimental detectors are
registered explicitly in reviewed code (`registry.register`). An evaluation configuration names
a detector id; it cannot load code.

## 5. Evaluation

`evaluate(config, manifest)` and `ctf-phantom detection evaluate <config>`:

**Refusals.** It refuses, and computes nothing, when:
- the manifest is invalid;
- any session in the partition lacks a research record (exit code 10);
- a label source is not accepted by the configuration (exit code 10).

**Exclusions** are counted by reason, never hidden:
- ground truth `unknown`;
- `invalid` sessions.

**Metrics.** Every metric carries its definition, numerator, denominator, analysis population,
exclusions, detector version, dataset version, Wilson 95% interval and independent-unit count.

| Metric | Population |
|---|---|
| coverage, abstention rate | sessions with known ground truth |
| recall, false-negative rate, specificity, false-positive rate, precision | sessions with a prediction (abstentions excluded, and the population says so) |
| false-positive rate per non-target profile | each profile separately: `human_only`, `human_traditional_automation`, `ai_assisted_human`, `human_supervised_agent` |
| F1, balanced accuracy | derived; undefined when a component is undefined |
| detection latency | median first-evidence offset over true positives |
| ROC and precision-recall points | only when every prediction has a score |
| expected calibration error | only for `calibrated_probability` scores |

**Interpretation rules:**
- **Undefined is not zero.** An empty denominator yields `undefined`, never 0.
- **Precision depends on prevalence.** It is reported with the study prevalence, which the
  design sets. It is not a deployment estimate.
- **Sessions are not independent.** When sessions outnumber independent units (participants,
  agent configurations), the interval carries a warning that it assumes independence. Repeated
  deterministic runs are not independent participants.
- **No generalisation is claimed.** The dataset's `evaluation_scope` states whether results are
  within-challenge or for unseen challenges.
- **Synthetic stays synthetic.** Reports on synthetic datasets carry
  "SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE".

## 6. Commands

```bash
ctf-phantom detection list
ctf-phantom detection evaluate datasets/fixtures/synthetic-v1/evaluation-test.json
ctf-phantom detection evaluate --json datasets/fixtures/synthetic-v1/evaluation-test.json
```

On the synthetic fixture, both shipped detectors abstain on every evaluated session (coverage
0/5), so every predictive metric is `undefined`. That is the correct output.

## 7. Future extension points

The interface admits, without change:
- statistical classifiers;
- interpretable models;
- sequence models;
- anomaly detectors;
- calibrated models;
- ensembles.

**None will be trained** before a labelled dataset and a registered evaluation protocol exist.

Out of scope:
- payload optimisation;
- agent-manipulation optimisation;
- anything intended to compromise third-party AI systems.
