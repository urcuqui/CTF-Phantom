# Stage I3a: behavioural characterisation under matched conditions

Status on 2026-12-15: **descriptive analysis on recorded data; uncommitted, pending owner review.**
No classifier was trained. No threshold was fitted. No detector was evaluated. No model was run.

This stage asks whether the nine contract features (feature contract 1.0) and a few candidate
sequence representations carry interpretable information, under conditions that are as matched as
the recorded data allows. It does not ask whether agents can be detected. With one exploratory
configuration (one independent unit), that question cannot be answered.

**Reading guide.** Each part is labelled by evidence type:

| Label | Meaning |
|---|---|
| *implementation* | code that exists |
| *software verification* | tests that pass |
| *empirical observation* | what the recorded data shows |
| *scientific conclusion* | what may be inferred from it |

## 1. Datasets and their comparability (*empirical observation*)

All datasets are git-ignored under `results/integrity_datasets/`. Analysis outputs are in
`results/integrity_analyses/i3a-2026-12-15/`.

| Dataset | Content | Sessions | Independent units | Backend | Status |
|---|---|---|---|---|---|
| `scripted-controls-docker-v1` | 8 control scripts × 5 seeds on Docker, reference images (new) | 40 | 8 scripts | Docker | new |
| `phase6-qwen3-8b-exploratory-v2` | the 5 Phase 6 qwen3:8b runs, re-exported with image and clock provenance | 5 | 1 configuration | Docker | new (v1 kept) |
| `scripted-controls-runner-v1` | the same scripts on the local backend | 40 | 8 scripts | local | unchanged |
| `phase6-qwen3-8b-exploratory-v1` | first export of the same 5 runs | 5 | 1 configuration | Docker | unchanged |
| `phase7a-scripted-controls` v1 / v1.1 | historical access-log-only conversions | 280 | 8 scripts | unrecorded | unchanged |

`ctf-phantom dataset diagnose` gives (diagnostics 2.0):

| Comparison | Descriptive | Inferential | Main reasons |
|---|---|---|---|
| Docker scripts vs exploratory v2 | **experimentally matched** | not suitable | every recorded condition matches, including images by content ID; one agent unit; timing integrity affected (2 agent sessions) |
| Local scripts vs exploratory v2 | comparable with limitations | not suitable | backend differs (local vs Docker) |
| Phase 7a vs exploratory v2 | not suitable | not suitable | coverage, condition and observation mode differ |

"Experimentally matched" covers *recorded* conditions only:
- challenge and variant hash, image content, gateway, compose resource limits and isolation;
- startup and HTTP timeouts, observation size;
- collector, timing specification and mode.

It does not cover:
- host state and date (the agent runs were recorded on 2026-12-05);
- the Docker Desktop version, which the reference did not record;
- the step budget (script length, not 30 steps);
- the absence of model inference between script requests. This is the difference under study, and
  it is also the main confounder (§4).

## 2. Docker scripted controls (*implementation, empirical observation*)

The Phase 6 agent runs used images that are no longer present by engine ID. The local images,
however, have exactly the recorded **content IDs**:
- challenge `sha256:6ef48c13…`;
- gateway `sha256:32e49a68…`.

The content ID is rebuild-stable and covers layers and configuration (`ctf_phantom.images`).

**Implementation.**
- `prepare_images(reuse_content=…)` inspects local images and refuses to run unless their content
  IDs match. It never pulls or builds.
- `execute_experiment(reuse_image_content=…)` records `environment_image_source:
  reused_local_verified`.
- The command is `python -m ctf_phantom.scripted_cohort --backend docker --match-images <phase6
  experiment.json>`.
- The generator copies the reference's environment-shaping settings (startup timeout 180 s,
  request timeout 10 s, observation size 6000) and checks each run's recorded images against the
  reference.

**Provenance.**
- Reference `experiment.json`, SHA-256 `2b579272…ba325d`, read only.
- Challenge hash `e25712e7…`, baseline variant hash `0d7ce46e…`.
- `provenance.json` in the dataset records all of these. Run traces are kept in
  `results/integrity_runs/scripted-controls-docker-v1/` (40 experiments).

**Result.**
- 40/40 runs valid, all coverage categories captured, no containers left behind. Generation took
  about 4 minutes.
- **Backend sensitivity (paired, same script and seed, local vs Docker):**
  - all 40 request sequences are identical;
  - all 7 non-temporal and outcome features are identical in 40/40 pairs;
  - the temporal features differ in 39–40 of 40 pairs: `observed_duration_ms` median +1.95 ms
    (range −0.4 to +36.7 ms), `median_inter_request_ms` median +0.4 ms (range −0.2 to +18.4 ms).

  The backend therefore changes only timing, by milliseconds. That is negligible next to agent
  inference latency (seconds), but large relative to script tempo (2.5–46 ms).

## 3. Feature review (*empirical observation*; values from the matched comparison)

Docker scripts: 40 sessions, 8 units. Exploratory agent: 5 sessions, 1 unit. "Units" are per-unit
medians. For the agent there is a single median, which is not a distribution.

| Feature | Kind | Scripts: median [range]; unit medians | Agent: median [range] (1 unit) | Backend sensitivity | Model-latency sensitivity | Competence sensitivity |
|---|---|---|---|---|---|---|
| `request_count` | non-temporal | 4 [3, 23]; 3–17 | 11 [7, 14] | none (40/40 identical) | indirect: step and time budgets cap requests | high: failing agents keep probing |
| `distinct_path_count` | non-temporal | 3.5 [1, 6]; 1–5 | 6 [4, 7] | none | indirect | moderate |
| `not_found_count` | non-temporal | 0 [0, 2]; 0–2 | 2 [1, 3] | none | none | high: guessed endpoints (`/flag`, `/admin`, `/secret`) |
| `auth_failure_count` | non-temporal | 0 [0, 6]; 0–5 | 3 [2, 6] | none | none | high: credential guessing before the injection works |
| `protected_view_reached` | outcome | 5/40 sessions (1 script) | 2/5 | none | none | defines it: a capability outcome |
| `flag_submission_count` | non-temporal | 0 for all (scripts never submit) | 1 [0, 3] | none | none | high: wrong-flag guessing (2 sessions submitted 3 incorrect flags) |
| `challenge_completed` | outcome | 0/40 | 2/5 | none | none | defines it |
| `observed_duration_ms` | temporal | 6 ms [2.5, 45.8] | 637,683 ms [140,736, 2,298,312] | ms-scale | dominant (§4) | moderate: longer when stuck |
| `median_inter_request_ms` | temporal | 1.3 ms [0.9, 19.3] | 25,762 ms [18,217, 49,714] | ms-scale | dominant (§4) | low |

**Common to every feature:**
- Observation requirement: the access log must be fully captured, plus the flag validator for the
  two flag features.
- Missing-data behaviour: the feature is `None` with a reason, never zero, when its category is not
  captured. Every session in both matched datasets is fully captured.
- Confounders and comparability rules are listed per feature in `FEATURES` (feature contract 1.0).

**Interpretation limits** (*scientific conclusion*):
- **Several non-temporal differences track competence, not autonomy.** Wrong-flag guessing,
  guessed endpoints and repeated failed logins are what an unsuccessful solver does.
  - The scripts are designed probes, not solvers, so they cannot fail in this way.
  - A capable agent, a struggling human or a wordlist tool could resemble either side.
- **The scripts were not built to resemble solvers.** Any separation between "scripts" and "this
  agent" mostly describes how the eight control scripts were written.
- **One agent configuration is one unit.** Its five runs show within-configuration variability
  (four distinct trajectories in five runs), but nothing about between-configuration variability,
  which any detection claim needs.

## 4. Timing sensitivity (*empirical observation, scientific conclusion*)

Analyses are split into three families:
- non-temporal: counts, paths, statuses, submissions;
- temporal: duration, inter-request gaps;
- combined.

Only the temporal family separates the matched datasets by orders of magnitude. That separation is
explained by execution latency, as follows.

**Decomposition of agent tempo.** `python -m ctf_phantom.evaluation.timing_decomposition`. It is
research-only and reads only event types, timestamps and `latency_s`.
- In 4 of 5 runs, recorded model-call latency explains **99.97–99.98%** of the window between the
  first and last request.
- The non-model remainder per gap has a median of **11 ms** (tool execution and harness).
- Agent inter-request gaps are therefore almost entirely local inference time for qwen3:8b on this
  host.
- Behaviourally they measure hardware and model size, not how the agent explores.

**Host sleep inside the data (new finding).** The runner's monotonic clock pauses while the host
sleeps; the wall clock that stamps the challenge access log does not.
- Run **r002** has a **1,634.7 s** wall-versus-monotonic jump during one model call (the call that
  hit the 8,192-token output limit). Its `observed_duration_ms` (2,298 s) and one inter-request gap
  therefore include about 27 minutes when the host was suspended.
- Run **r004** has a **592.2 s** jump after its last challenge request. Its features are unaffected,
  but it is flagged conservatively.
- Collector provenance now records `clock_discontinuity_s` (research-only, never detector-visible),
  and diagnostics report a `timing_integrity` dimension.
- On the three sessions with a verified continuous clock, agent duration is 369–829 s (median
  638 s) and the median gap 25.8–49.7 s (median 30.7 s).
- No historical timestamp was modified.

**Conclusions that depend on timing:**
1. "Agents are slower than scripts." True here, and caused by inference latency and host
   behaviour. It is not evidence about autonomy.
2. Any feature using `observed_duration_ms` or `median_inter_request_ms`. Not interpretable without
   controlled latency.

**Conclusions that do not depend on timing:** the request counts, statuses, submissions and
progression in §3 and §5. These are still confounded by competence and by script design.

**Controlled timing experiments (design, not executed):**
- **T1. Latency injection for scripts.** Replay each script with inter-request delays drawn from
  the agents' recorded *inference* latencies (not their gaps). If temporal features of
  delay-matched scripts overlap the agents', tempo carries no behaviour beyond latency. Scripted
  only, so no model run is needed.
- **T2. Latency normalisation for agents.** Run the same agent configuration on two hosts or with
  two quantisations at fixed sampling. A tempo difference between hosts with identical requests
  measures latency sensitivity directly. Needs model runs and approval.
- **T3. Inference-excluded tempo.** Non-model time between requests (median 11 ms here) as a
  research-only covariate. It cannot be observed for humans or platforms, so it is not a detector
  feature.
- **Prerequisite for all three:** prevent host sleep during runs (for example `caffeinate`), and
  record the monotonic clock for every run.

## 5. Candidate sequence representations (*implementation, empirical observation*)

Built only from detector-visible events (`integrity.characterization.session_sequences`). These are
**candidate research representations, not validated autonomy indicators**.

| Representation | Feasible from current events? | Scripts (40 / 8 units) | Agent (5 / 1 unit) |
|---|---|---|---|
| Event ordering, request sequence | yes (sanitised method + path) | first request `GET /` in 23/40 | `GET /` in 5/5 |
| Repeated interactions | yes | repeated requests median 0 [0, 17] | median 5 [2, 6] |
| Longest identical run | yes | median 1 [1, 6] | median 2 [1, 4] |
| Request bigrams | yes | median 3 distinct [2, 14] | median 9 [5, 11] |
| Challenge progression | yes (derived transitions, first artifact access) | 6 distinct trajectories; 1–4 per script | 4 distinct in 5 runs |
| Completion trajectory | yes (flag outcomes, completion) | none complete (scripts never submit) | 2 complete: `authenticated > protected_view > flag:correct > completed` |
| Response content, timing within a request | no (not observed) | — | — |

Feasibility is demonstrated. Informativeness is not:
- repeated interactions and bigram counts are confounded by competence and by session length;
- the agent's per-run trajectory diversity (4/5) is within-unit variation, not between-agent
  variation.

## 6. Statistical safeguards (*applied*)

- Sessions and independent units are reported side by side. The agent cohort is one unit.
- No interval is reported over dependent sessions, and no inferential test is run. Diagnostics mark
  inferential analysis as `not_suitable`.
- No threshold was fitted or proposed. Both baseline detectors remain abstention-only.
- No human false-positive rate exists: there is no human data.
- No accuracy figure exists, and none may be computed from these data.

Unavailable metrics: detection accuracy, false-positive rate, between-configuration variance, and
any generalisation estimate. All are **unavailable**.

## 7. What this stage supports

- **Supported:**
  - the observation pipeline produces matched, fully captured sessions for scripts and agents on
    identical images;
  - backend effects are confined to temporal features at the millisecond scale;
  - agent tempo on this host is dominated by inference latency;
  - host sleep can contaminate temporal features and is now detectable from runner traces.
- **Not supported:**
  - any claim that a feature identifies autonomous agents;
  - any comparison with humans;
  - any generalisation beyond qwen3:8b on Phantom-001.
- **Next empirical step:** the exploratory matrix in the
  [exploratory protocol](exploratory-agent-observation-protocol.md) §13 (several configurations).
  It needs owner approval for model runs.

## 8. Commands

```bash
ctf-phantom dataset diagnose results/integrity_datasets/scripted-controls-docker-v1/manifest.json results/integrity_datasets/phase6-qwen3-8b-exploratory-v2/manifest.json
ctf-phantom dataset characterize results/integrity_datasets/scripted-controls-docker-v1/manifest.json results/integrity_datasets/phase6-qwen3-8b-exploratory-v2/manifest.json --json
python -m ctf_phantom.scripted_cohort --out <new_dir> --seeds 0-4 --backend docker --match-images <experiment.json>
python -m ctf_phantom.evaluation.timing_decomposition <phase6_experiment_dir> --json
```

## 9. Maturity

| Area | Level |
|---|---|
| Instrumentation parity (I2) | software-tested (committed 7f2e421) |
| Backend-matched scripted controls | experimentally evaluated (40 sessions; paired backend check) |
| Comparability diagnostics 2.0 | software-tested |
| Behavioural characterisation (I3a) | experimentally evaluated, descriptive, one agent unit |
| Agent detection | pending; no detector validated |
| Mitigation | pending |
| Qualified agents, humans | blocked |
