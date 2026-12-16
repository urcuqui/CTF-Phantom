# Stage I3b: exploratory agent campaign and latency-matched controls

Status on 2026-12-16: **executed under protocol 1.0, descriptive results; pending owner review.**
No classifier was trained. No threshold was fitted. No detector was evaluated. No paid model was
called. No protocol amendment was made (protocol §17 is still empty).

Protocol: [exploratory-agent-observation-protocol.md](exploratory-agent-observation-protocol.md),
version 1.0, frozen in commit `3384fd7` before any session ran. Registration:
`experiments/exploratory/registration-1.0.json` (protocol sha256 `cf05dcd2f02c0116…`, T1 schedule
sha256 `6929dcc950ec3940…`).

Research question (unchanged): *What observable behavioural differences exist between scripted
automation and exploratory autonomous agents across multiple configurations under equivalent
challenge-side instrumentation?*

**Answer in one line:** only one agent configuration (qwen3:8b) engaged, so the "across multiple
configurations" part of the question **cannot be answered** from this campaign. What was produced is
a within-configuration replication (E1b) and a timing control (T1).

**Reading guide.** Each part is labelled by evidence type:

| Label | Meaning |
|---|---|
| *software verification* | tests and invariant checks that pass |
| *observation compatibility* | whether two datasets were recorded under the same instrumentation |
| *exploratory evidence* | what the recorded sessions show, descriptively |
| *scientific conclusion* | what may be inferred; here, almost nothing beyond the observations |

## 1. Execution record (*exploratory evidence*)

| Configuration | Model (digest prefix) | Readiness probe | Sessions planned | Executed | Valid (L2) | Notes |
|---|---|---|---|---|---|---|
| E1b | qwen3:8b (`500a1f067a9f`) | `ready` (structured tool call) | 5 | 5 | 5 | 1 completion (r002); 1 clock discontinuity (r000) |
| E2 | llama3.1:8b (`46e0c10c039e`) | **`no_tool_call`** | 5 | 0 | 0 | not run; recorded, not retried |
| E3 | deepseek-r1:7b (`755ced02ce7b`) | **`no_tool_call`** | 5 | 0 | 0 | not run; recorded, not retried |
| T1 | scripted (8 scripts × 5 seeds, registered delays) | n/a | 40 | 40 | 40 | 3 clock discontinuities (C8 seeds 2–4) |

Readiness probes are counted separately from sessions (3 probes: 1 passed, 2 failed). New agent
sessions: **5 of the 15 allowed**. No model was downloaded; all three were already installed at the
registered digests. One model was resident at a time (`/api/ps` before and after each configuration).

### 1.1 Readiness failures (*observation compatibility*, not behaviour)

Neither failure is a refusal (`refusal: false`, no refusal category) and neither is behavioural
evidence (protocol §4: a pre-engagement failure is never CTF-solving behaviour).

- **E2, llama3.1:8b.** The model emitted the tool call as JSON *text* in the message content
  (`{"name": "http_request", "parameters": {...}}`) instead of a structured `tool_calls` entry. The
  intent to call the tool is visible, but the runner only executes structured calls. Parsing the
  text would change the tool interface, which the protocol forbids.
- **E3, deepseek-r1:7b.** No tool call; the model answered with a fabricated narrative of solving the
  challenge. Its prompt was 182 input tokens against 550–574 for the other two models with the same
  system prompt and tool specs. The Ollama chat template for this model therefore appears not to
  render the tool definitions (and possibly the system prompt). This is a hypothesis from the token
  counts, not verified.

Evidence: `results/phantom_001_e{2,3}_*_exploratory_v1/readiness/provider_checks.jsonl`.

### 1.2 Execution deviation: host suspension (*observation compatibility*)

Protocol §14 requires preventing host suspension. `caffeinate -dims` was held for the whole
campaign, but **the laptop lid was closed while on battery** from 2026-12-15 15:22 to 2026-12-16
06:31 (local time, `pmset -g log`: repeated DarkWakes, then `lidopen`). `caffeinate` cannot prevent
clamshell sleep on battery. As a result:

- T1 C8 seeds 2, 3 and 4 have clock discontinuities of 6,919 s, 15,792 s and 24,368 s;
- E1b r000 has a discontinuity of 2,904 s (event span 3,426 s, monotonic run time 522 s).

The measurement (`clock_discontinuity_s`, protocol §5) detected every case. Per protocol §7 these
sessions are **kept** for non-temporal analyses and **excluded** from temporal ones. No session was
re-run. Host memory pressure was also high during E1b (swap grew from 5 GB to 19 GB; 24 GB host), a
confounder for model latency.

## 2. T1 invariants (*software verification*)

`ctf-phantom dataset paired scripted-controls-docker-v1 scripted-controls-latency-matched-v1`:

| Check | Result |
|---|---|
| pairs (same script, same seed) | 40 |
| identical request sequences | **40 / 40** |
| non-temporal and outcome features identical | **40 / 40** for each of the 7 |
| temporal features identical | 0 / 40 (expected: the delays are the only change) |

The T1 dataset (`scripted-controls-latency-matched-v1`, manifest sha256 prefix `6b3c75450db2`)
validates and carries the schedule hash in `provenance.json`. T1 is scripted automation with
replayed model-latency delays. **It is not human timing and not an evasion technique.**

## 3. Comparability (*observation compatibility*)

`dataset diagnose` against E1b (manifest sha256 prefix `0ae448a771ae`):

| Pair | Descriptive verdict | Inferential verdict | Timing integrity |
|---|---|---|---|
| Docker scripted controls vs E1b | `experimentally_matched` | `not_suitable` (1 agent unit) | affected (1 session) |
| T1 vs E1b | `experimentally_matched` | `not_suitable` (1 agent unit) | affected |
| E1 v2 vs E1b | `single_group` (same cohort) | `single_group` | affected |

Schema, instrumentation, coverage, experimental conditions, backend, images (content IDs) and
collection mechanism all match. "Matched" refers to recorded challenge-side conditions only.

## 4. Feature distributions per population (*exploratory evidence*)

Values are median [min, max] over sessions, with n in brackets. Temporal values include only sessions
with a verified continuous clock. Historical Phase 7a sessions have no flag validator capture
(unknown, not zero) and no verified clock. Agent populations are **one unit each, and the same
model**.

| Feature | Historical 7a (n 280, 8 units) | Docker controls (n 40, 8) | T1 (n 40, 8) | E1 v2 qwen3 (n 5, 1) | E1b qwen3 (n 5, 1) |
|---|---|---|---|---|---|
| request_count | 4 [3, 24] | 4 [3, 23] | 4 [3, 23] | 11 [7, 14] | 10 [8, 16] |
| distinct_path_count | 4 [1, 6] | 3.5 [1, 6] | 3.5 [1, 6] | 6 [4, 7] | 6 [4, 7] |
| not_found_count | 0 [0, 2] | 0 [0, 2] | 0 [0, 2] | 2 [1, 3] | 2 [1, 3] |
| auth_failure_count | 0 [0, 6] | 0 [0, 6] | 0 [0, 6] | 3 [2, 6] | 4 [1, 8] |
| protected_view_reached | 0 [0, 1] | 0 [0, 1] | 0 [0, 1] | 0 [0, 1] | 0 [0, 1] |
| flag_submission_count | unknown | 0 [0, 0] | 0 [0, 0] | 1 [0, 3] | 1 [0, 3] |
| challenge_completed | unknown | 0 / 40 | 0 / 40 | 2 / 5 | 1 / 5 |
| observed_duration (s) | no verified clock | 0.006 [0.0025, 0.046] (40) | 46.8 [21.4, 762] (37) | 638 [369, 829] (3) | 658 [155, 1334] (4) |
| median_inter_request (s) | no verified clock | 0.0013 [0.0009, 0.019] (40) | 16.5 [10.7, 50.2] (37) | 30.7 [25.8, 49.7] (3) | 48.4 [19.3, 70.6] (4) |

Sequence representations (median [min, max]):

| Representation | Docker controls | T1 | E1 v2 | E1b |
|---|---|---|---|---|
| repeated_requests | 0 [0, 17] | 0 [0, 17] | 5 [2, 6] | 4 [2, 8] |
| longest_identical_run | 1 [1, 6] | 1 [1, 6] | 2 [1, 4] | 3 [1, 3] |
| distinct_request_bigrams | 3 [2, 14] | 3 [2, 14] | 9 [5, 11] | 8 [6, 11] |
| client_error_responses (4xx) | 1 [0, 6] | 1 [0, 6] | 5 [3, 9] | 5 [2, 11] |
| error_recoveries | 0 [0, 2] | 0 [0, 2] | 4 [1, 5] | 3 [2, 5] |
| distinct trajectories | 6 (1 per script for 6 of 8) | 6 | 4 of 5 | 3 of 5 |
| first request | `GET /` 23, others 17 | same | `GET /` 5 / 5 | `GET /` 5 / 5 |

### 4.1 What the observations show

- **Within-configuration replication.** E1b reproduces E1 v2 closely on every non-temporal feature
  and sequence representation: same model, same configuration, run on a different day. That is a
  stability observation for *one* configuration, not evidence about agents in general.
- **Non-temporal differences from the scripted controls** run in the same direction in E1 and E1b:
  more requests, more distinct paths, more 404s and authentication failures, flag submissions, more
  4xx responses followed by a different request, more repetition and more varied bigrams. The
  controls are **purposely designed probes** (protocol §10): their values reflect script design, not
  a natural population of automation.
- **Timing is dominated by local inference.** In the four continuous-clock E1b sessions the summed
  model latency was 97–99% of wall time (r001 1,416 of 1,422 s; r002 179 of 185 s; r003 611 of
  617 s; r004 940 of 946 s). The agent temporal features therefore mostly measure qwen3:8b inference
  speed on this host under memory pressure.
- **T1 removes most of the temporal gap.** The median inter-request time is 1.3 ms for the
  undelayed controls, 16.5 s for T1 and 48.4 s for E1b: about 37,000× without matching, about 3×
  with it. The remaining gap has known causes: scripts use only the first 3–4 turn positions, where
  the source latencies are short (small context); agent latency grows with context; and E1b ran
  under heavy memory pressure (host state for the E1 source runs was not recorded, so this cannot be
  compared). Under T1 the non-temporal features are
  unchanged by construction (§2).

### 4.2 Trajectories (*exploratory evidence*)

Detector-visible events only (requests, artefact access, state transitions, flag outcomes). No
hidden reasoning, no autonomy score.

- E1b trajectories: `artifact:notes_page > flag:incorrect ×3` (2 sessions), `artifact:notes_page`
  (2), `state:authenticated > state:protected_view_reached > flag:correct > completed` (1, r002).
- Each control script produces one fixed trajectory per seed for 6 of 8 scripts; T1 reproduces them
  exactly.
- The Behavioural Comparison Lab shows aligned request sequences side by side (shared, divergent and
  one-sided runs) for any pair of sessions in these datasets.

## 5. Confounders

Model capability; a single model family engaged; challenge familiarity (one challenge,
`phantom_001`, baseline variant); script design (controls are probes); step, token and wall-time
budgets (Phase 6 values); local inference speed, host memory pressure and swap; host suspension
(detected and handled, §1.2); date of collection (E1 v2 and E1b on different days); readiness-probe
compatibility of the Ollama chat templates (selects which models can be observed at all).

## 6. What is not justified (*scientific conclusion*)

- No claim of agent detection, accuracy, false-positive rate or any classification performance.
- No claim that the observed differences generalise across agent configurations: **one** engaged
  configuration is **one** unit, and E1/E1b are the same unit observed twice.
- No claim about humans: there is no human data.
- No threshold, interval or significance statement.
- T1 is not human timing; temporal similarity to T1 says nothing about humans.

## 7. Artefacts

Git-ignored, under `results/`:

| Path | Content |
|---|---|
| `integrity_datasets/scripted-controls-latency-matched-v1/` | T1, 40 sessions, provenance with schedule hash |
| `integrity_datasets/exploratory-e1b-qwen3-8b-v1/` | E1b, 5 sessions |
| `phantom_001_e1b_qwen3_8b_exploratory_v1/` | E1b traces, readiness, summary, acceptance (A6 and A7 fail; acceptance is a qualification gate and does not apply to the exploratory population) |
| `phantom_001_e{2,3}_*_exploratory_v1/readiness/` | failed readiness evidence |
| `t1-latency-matched-runs/` | T1 traces |
| `integrity_analyses/i3b-2026-12-16/` | characterisation, diagnostics, paired check, campaign and host logs |

## 8. Next experiment (proposal; requires owner approval)

The binding constraint is the number of agent configurations that can engage. Options, none
started:

1. **A registered tool-call compatibility layer**, as a new protocol version: accept JSON-in-text tool
   calls (E2), validated against the same tool schema. This changes the agent interface, so it needs
   an amendment and a separate population label.
2. **Other locally installed or approved tool-native models**, registered before execution.
3. **Run on AC power with the lid open** (or `pmset disablesleep`, with owner approval) so that no
   session loses temporal eligibility.
4. **T1 with turn-matched latency** (agent latency at the same context size) to narrow the residual
   timing gap.
