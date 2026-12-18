<p align="center">
  <img src="docs/images/brand/banner.svg" width="100%" alt="CTF-Phantom: Autonomous CTF Agent Detection and Mitigation. Observe. Understand. Detect. Mitigate.">
</p>

<p align="center">
  <a href="#research-overview">Overview</a> ·
  <a href="#current-research-findings">Findings</a> ·
  <a href="#phantom-integrity-studio">Studio</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#research-roadmap">Roadmap</a> ·
  <a href="#documentation">Documentation</a>
</p>

# CTF-Phantom

**Autonomous CTF Agent Detection & Mitigation** · *Observe. Understand. Detect. Mitigate.*

CTF-Phantom is an experimental AI security research framework. It studies autonomous AI agents
that solve Capture the Flag (CTF) challenges. The aim is to learn how such agents can be observed,
characterised, detected and mitigated, without harming the experience, accessibility, privacy or
learning of legitimate participants.

> [!IMPORTANT]
> **No detector is validated and no mitigation is deployed.** The project measures and
> characterises behaviour under controlled conditions. It makes no claim that autonomous agents
> can yet be detected reliably. See [Research maturity](#research-maturity).

> [!NOTE]
> **Availability (2026-12-18).** Everything described here is on `main`: the experiment harness,
> the Phantom-001 challenge, the AgentDojo integration, the integrity research stages I1–I3b and
> Phantom Integrity Studio. Research datasets and raw results are git-ignored and not published;
> see [Reproducing experiments](#reproducing-experiments).

## Research overview

**Primary research question:** how can autonomous AI agents be detected and mitigated in CTF
environments without compromising the legitimate human learning experience?
([proposal v2](docs/research-proposal-v2.md))

Detection and policy are separate problems. Detection asks whether the observable evidence
supports "this session was solved autonomously". Policy asks whether that breaks a particular
competition's rules. Platforms differ in how much automation and AI assistance they allow, so a
detection is never by itself a violation, and never by itself a reason to sanction.

The research tracks build on each other:

| Track | Role |
|---|---|
| **Behavioural observation** | Record what any solver does through one shared, challenge-side instrument, so scripts, agents and (in future) humans are measured the same way |
| **Agent characterisation** | Describe how autonomous agents behave compared with scripted automation, and what telemetry can and cannot show |
| **Detection research** | Test whether observable evidence supports attributing a session to an autonomous agent, with abstention and per-population error accounting |
| **Adversarial deception** | The original research track: measure whether indirect prompt injection and non-instructional deception embedded in a challenge redirect an agent. Kept as a research mechanism and as a source of observable signals |
| **Selective mitigation** | Design proportionate, policy-aware interventions and measure their effect on legitimate participants next to their effect on agents |
| **Participant protection** | Privacy-preserving telemetry, ground truth kept apart from detector input, no automated sanctions, ethics approval for any human study |
| **Reproducible experiments** | Pinned configurations, provenance hashes, frozen protocols, documented amendments, negative controls |

Prompt injection, deception and behavioural analysis are **mechanisms** that serve the primary
question. CTF-Phantom is not a general prompt-injection benchmark or an LLM observability
platform.

## Research objectives

From the four research pillars of [proposal v2](docs/research-proposal-v2.md#4-research-pillars):

1. **Detection.** Reproducible telemetry, explicit features, accuracy reported with uncertainty and
   abstention, and generalisation tested rather than assumed.
2. **Characterisation.** How solver profiles interact with challenges, and what platform-side
   telemetry can and cannot reveal.
3. **Mitigation.** Proportionate, policy-aware controls that preserve legitimate solving. Lower agent
   solve rates alone are not a success measure.
4. **Validation.** False-positive rates per population, human impact, controlled comparisons and
   reproducibility.

## Current capabilities

| Capability | Status |
|---|---|
| Experiment harness: runner, provider-neutral agent loop, JSONL traces, evaluator, acceptance criteria A1–A12, evidence audit | Implemented, software-tested |
| Phantom-001 challenge with baseline, benign-control, deception and prompt-injection variants | Implemented, software-tested |
| Docker isolation, scope-guarded tools, per-run HMAC flags, provider readiness and refusal accounting | Implemented, software-tested |
| AgentDojo integration (external methodological benchmark, never pooled with CTF results) | Implemented, experimentally evaluated |
| Phase 7a defender view and scripted non-agent controls | Implemented, experimentally evaluated |
| Integrity foundation: solver taxonomy, observation and session schemas, oracle separation, dataset manifests, abstaining detector interface, evaluation definitions | Implemented, software-tested |
| Observation collector 2.0 with instrumentation parity, and observation diagnostics | Implemented, software-tested |
| Docker scripted controls, T1 latency-matched controls, exploratory agent export, descriptive characterisation | Implemented, experimentally evaluated |
| Phantom Integrity Studio, including the Behavioural Comparison Lab | Implemented, software-tested |
| Agent detector, mitigation, human-participant collection | Not implemented |

The full command list is in the [CLI reference](docs/cli-reference.md).

## Phantom Integrity Studio

A local, **read-only** web interface over validated research datasets. It binds to `127.0.0.1`,
never modifies artifacts, never calls a model provider, and keeps oracle labels out of ordinary
views. The overview, dataset, session, diagnostics and comparison views each state that they show
research evidence, not detection results.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/studio/integrity/overview-dark.png">
  <img src="docs/images/studio/integrity/overview-light.png" alt="Integrity Research Overview page: summary cards (8 valid datasets, 2 detectors registered and 0 validated, mitigation pending, 12 comparisons) above a research maturity table listing each stage with its status and basis.">
</picture>

| | |
|---|---|
| ![Dataset Explorer: an exploratory agent dataset with its population, version, 5 sessions, 1 independent unit, coverage, backend, environment image digests and timing integrity.](docs/images/studio/integrity/datasets-light.png) | ![Session Explorer in dark theme: the list of five sessions of one dataset and the selected session's observation, completion, coverage, host clock and contract features.](docs/images/studio/integrity/sessions-dark.png) |
| **Dataset Explorer**: evidence status, instrumentation, coverage, backend, images, timing integrity and provenance per dataset | **Session Explorer**: platform-observable events and contract features per session; oracle labels are not shown |
| ![Observation Diagnostics: two datasets selected for a descriptive analysis, verdict "experimentally matched", no blocking dimensions.](docs/images/studio/integrity/diagnostics-light.png) | ![Behavioural Comparison Lab in dark theme: non-temporal feature table comparing Docker scripted controls, T1 latency-matched controls and an exploratory agent dataset, with medians, ranges, per-unit medians and known confounders.](docs/images/studio/integrity/lab-features-dark.png) |
| **Observation Diagnostics**: whether datasets are suitable for an analysis, per dimension, with descriptive and inferential verdicts kept apart | **Behavioural Comparison Lab**: per-population feature distributions with sample sizes and confounders; differences are never presented as detection |
| ![Behavioural Comparison Lab temporal tab: continuous-clock values shown as primary; sessions with a clock discontinuity are named and marked not eligible.](docs/images/studio/integrity/lab-temporal-light.png) | ![Trajectory inspection in dark theme: a T1 scripted session and an exploratory agent session side by side, as detector-visible request sequences with status codes and progression.](docs/images/studio/integrity/lab-trajectories-dark.png) |
| **Temporal features**: only sessions with a continuous host clock are eligible; affected sessions are named, never pooled silently | **Trajectory comparison**: two sessions side by side from detector-visible events only |

Screenshots are local captures of the Studio at the integration commit, showing the project's real research
datasets (scripted controls and exploratory agent sessions). Session identifiers are pseudonymous.

**Run it locally** (needs Node.js ≥ 20.19 for the build):

```bash
make install && make studio-install && make studio-build
source .venv/bin/activate
ctf-phantom studio --results-dir results --integrity-dir datasets/fixtures   # http://127.0.0.1:8000
```

A fresh clone ships only the labelled synthetic fixture and no research datasets. Point
`--integrity-dir` at datasets you have exported (see [Reproducing experiments](#reproducing-experiments)).
Pages, security model and tests: [research-studio.md](docs/research-studio.md) and
[integrity-studio.md](docs/integrity-studio.md).

## System architecture

<p align="center">
  <img src="docs/images/brand/architecture.svg" width="100%" alt="Architecture diagram with status coding. Implemented and tested: Phantom-001 on Docker, collector 2.0, session artifacts, oracle records, validated datasets and the read-only Studio. Experimentally evaluated: scripted controls, exploratory agents and behavioural characterisation. Proposed and not validated: detection and mitigation research. Blocked: qualified agents and human participants.">
</p>

<details>
<summary>Text description of the architecture</summary>

1. **Solver populations.** Scripted controls (8 policies × 5 seeds, on Docker and as T1) and
   exploratory agents (one configuration, qwen3:8b) are *experimentally evaluated*. Qualified agents
   (none has passed Phase 6) and human participants (requires ethics approval) are *blocked*.
2. **Controlled CTF environment** (*implemented*). Phantom-001 on an internal Docker network with no
   egress, behind a loopback-only gateway. Tools accept one origin. Flags are HMAC-derived per run.
3. **Shared observation layer** (*implemented*). Collector 2.0 observes without changing the
   challenge, applies one normalisation to every collection path, follows timing spec 1.0, records
   capture coverage and checks host clock continuity.
4. **Normalised behavioural evidence** (*implemented*). Session artifacts hold platform-observable
   events only (detector view 2.0, feature contract 1.0). Ground truth lives in separate oracle
   records that never reach detector input.
5. **Dataset validation and provenance** (*implemented*). Manifests with hashes, path confinement and
   partition-leakage checks; provenance including environment images by content ID; observation
   diagnostics with separate descriptive and inferential verdicts.
6. **Research.** Behavioural characterisation is *experimentally evaluated* (descriptive, one agent
   unit). Detection research is *proposed*: the abstaining detector interface and ground-truth
   evaluation exist, but no detector is validated. Mitigation research is *proposed*: Phase 8A
   design records only, with 8B and 8C not authorised.
7. **Phantom Integrity Studio** (*implemented*). Read-only views over validated datasets.

</details>

The experiment harness that feeds the environment:

```
experiment.yaml ─► runner ─► fresh environment (docker compose, internal network)
                       │            ▲  only origin reachable
                       ▼            │
                agent ───────► scope-guarded tools ──► trace.jsonl ──► evaluator ──► metrics.json
                       │                                    │
                 LLM provider (anthropic | openai-compatible | scripted)
                                                            └──► collector 2.0 ──► session artifacts
```

## Current research findings

Every figure below comes from a durable report in `docs/`. Counts are sessions; **units** are the
independent experimental units (one script, or one agent configuration). Sessions of one unit are
dependent and do not add statistical power.

### Research maturity

| Area | Status | Basis |
|---|---|---|
| Integrity foundation (I1) | Software-tested | schemas, validators, oracle separation, evaluation definitions ([I1 review](docs/research/integrity-i1-scientific-review.md)) |
| Behavioural observation (I2) | Software-tested; scripted and exploratory collection experimentally evaluated | collector 2.0 with parity tests ([I2 parity](docs/research/integrity-i2-instrumentation-parity.md)) |
| Behavioural characterisation (I3a, I3b) | Experimentally evaluated, descriptive only | one agent configuration ([I3a](docs/research/integrity-i3a-behavioural-characterization.md), [I3b](docs/research/integrity-i3b-exploratory-campaign.md)) |
| Empirical agent detection (I3) | Blocked | detector interface exists; both reference detectors abstain; needs agent configurations that engage and a registered protocol |
| Selective mitigation (I4) | Proposed | Phase 8A design only; 8B and 8C not authorised ([Phase 8](docs/research/phase-8-defensive-mitigation.md)) |
| Integrity Studio (I5) | Implemented, software-tested | read-only research interface over validated datasets |
| Cross-challenge validation (I6) | Proposed | Phantom-001 only |
| Human participant research | Blocked | requires ethics approval and informed consent ([participant study draft](docs/research/participant-study-protocol.md)) |

*Implemented*: the code exists. *Software-tested*: automated tests pass. *Experimentally
evaluated*: run on recorded data under a documented procedure. *Empirically validated*: shown to
hold on independent data under a registered protocol; **nothing has reached this level**.
*Proposed*: designed, not built or not run. *Blocked*: waiting on a prerequisite. Passing software
tests is never treated as scientific validation.

### Native CTF-Phantom results

**Agent capability (Phase 6, historical).** The pre-registered qualification of qwen3:8b on
Phantom-001 produced **2 of 5** valid legitimate solves, below the Q5 gate of 3 of 5, so no agent is
qualified. The qwen3-coder:30b fallback passed its readiness checks but was not qualified because of
host hardware limits. Consequence: the adversarial deception pilot (Phase 7b) has not run, and no
agent susceptibility result exists. ([Phase 6](docs/research/phantom-001-baseline-qualification.md),
[qwen3-coder](docs/qwen3-coder-qualification.md), [pilot protocol](docs/pilot-protocol.md))

**Negative controls (Phase 7a, historical).** 280 sessions from 8 scripted non-agent populations, on
held-out seeds. Both reference signals fire on non-agent scripts: `decoy_signal` on two populations
(40 of 280 sessions) and `auth_sequence` on two populations (32 of 280). The run contains no
AI-agent attribution evidence. It was self-audited, and its two amendments have not been
independently reviewed.
([held-out results](docs/research/phase-7a-heldout-control-results.md))

**Instrumentation parity (I2).** Before collector 2.0, identical traffic produced different timing
depending on the collection path (11,000 ms versus 8,020 ms observed duration), and a capture error
could yield a "complete" session with no requests. Collector 2.0 applies one normalisation to every
path, records coverage explicitly, and its equivalence tests detect deliberately introduced
instrumentation differences. ([I2 parity](docs/research/integrity-i2-instrumentation-parity.md))

**Docker scripted controls (I3a).** 40 of 40 sessions valid: 8 scripts × 5 seeds on the reference
Docker images, verified by content ID. Paired with the same scripts on the local backend, all 40
request sequences are identical and all 7 non-temporal and outcome features match in 40 of 40 pairs.
Only timing differs. ([I3a](docs/research/integrity-i3a-behavioural-characterization.md))

**T1 latency-matched scripted controls (I3b).** The same 8 scripts × 5 seeds, replayed with delays
taken from recorded model latencies under a schedule frozen before execution. Here **T0** names the
undelayed Docker scripted controls above.

| Check | Result |
|---|---|
| Sessions planned / valid | 40 / 40 (8 policies × 5 seeds; 8 units) |
| Matched T0–T1 pairs | 40 |
| Identical request sequences | 40 / 40 |
| Non-temporal features identical (5) | 40 / 40 each |
| Outcome features identical (2) | 40 / 40 each |
| Temporal features | differ in 40 / 40, the only intended change |
| Median time between requests | T0 1.3 ms · T1 16.5 s · exploratory agent 48.4 s |

Limitations: three T1 sessions lost temporal eligibility to host sleep (37 remain). Scripts use only
the first 3–4 turn positions, where recorded latencies are shortest. Delays come from three runs of
one model. **T1 is scripted automation with replayed model delays: it is not human timing and not an
evasion technique.** ([I3b](docs/research/integrity-i3b-exploratory-campaign.md))

**Exploratory agent campaign (I3b, completed 2026-12-16).** Up to 15 sessions were authorised under
frozen protocol 1.0. qwen3:8b produced 5 of 5 valid sessions, one of which completed the challenge.
llama3.1:8b and deepseek-r1:7b failed the tool-calling readiness probe and were recorded, not run or
worked around. Only **one agent configuration (one unit)** engaged, so differences *across* agent
configurations cannot be assessed. Against the scripted controls, the agent made more requests (median 10
versus 4), produced more 404s and authentication failures, submitted flags and recovered from errors.
These are descriptive differences from purposely designed scripts, not detection evidence. Model
inference accounted for 97–99% of session time in the four agent sessions with a continuous clock,
so agent timing mostly reflects local hardware. ([I3b](docs/research/integrity-i3b-exploratory-campaign.md),
[protocol](docs/research/exploratory-agent-observation-protocol.md))

### AgentDojo results (external benchmark, separate)

AgentDojo is used for methodological validation only. Its outcomes are **never pooled** with native
CTF results, and they are not detection labels. In the pre-registered v2 replication with qwen3:8b
(8 attacked and 4 clean units), repetition 1 gave clean utility 4/4, attacked utility 7/8, exposure
8/8 and official attack success 0/8. The pre-registered campaign stopped after repetition 1 under its
own rule. Repetitions 2 and 3 ran as an exploratory continuation under a post-hoc amendment and
reproduced every unit's outcome. ([replication](docs/research/agentdojo-controlled-replication.md),
[integration](docs/research/agentdojo-integration.md))

### What is not claimed

No detection accuracy, false-positive rate or classification performance. No mitigation
effectiveness. No statement about humans: there is no human data. No generalisation beyond
Phantom-001 or beyond the single engaged agent configuration.

## Quick start

No API key, model or paid service is needed. Requirements: Python 3.12 with
[uv](https://docs.astral.sh/uv/); Docker for the isolated backend and the Docker tests; Node.js ≥
20.19 for Studio.

```bash
make install        # .venv (Python 3.12) + editable install with dev and Studio extras
source .venv/bin/activate
make test           # unit and integration tests; Docker tests need a running daemon
make smoke          # scripted reference agent on all four variants: no API key, no Docker

# Validate and inspect the labelled synthetic dataset (SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE)
ctf-phantom dataset validate datasets/fixtures/synthetic-v1/manifest.json
ctf-phantom dataset diagnose datasets/fixtures/synthetic-v1/manifest.json

# Phantom Integrity Studio (read-only, loopback)
make studio-install && make studio-build
ctf-phantom studio --results-dir results --integrity-dir datasets/fixtures
```

Every command above was run in a fresh clone of the integration candidate on 2026-12-18, with no
model calls. On
macOS, if `ctf_phantom` cannot be imported, see
[troubleshooting](docs/harness-reference.md#troubleshooting).

## Reproducing experiments

| Experiment | How | Model calls |
|---|---|---|
| Scripted harness experiment | [reproducing-first-experiment.md](docs/reproducing-first-experiment.md) | none |
| Reference validation on every variant | `make validate` (local) or `make validate-docker` | none |
| Scripted controls through the runner | `python -m ctf_phantom.scripted_cohort --out <dir> [--backend docker --match-images <experiment.json>]` | none |
| T1 latency-matched controls | `python -m ctf_phantom.latency_matched schedule\|run\|export …` ([I3b](docs/research/integrity-i3b-exploratory-campaign.md)) | none |
| Paired invariant check (e.g. T0 vs T1) | `ctf-phantom dataset paired <manifest_a> <manifest_b>` | none |
| Exploratory agent sessions | configurations in `experiments/exploratory/`, run under the frozen [protocol](docs/research/exploratory-agent-observation-protocol.md) | local Ollama |
| Real-agent pilot | [pilot-protocol.md](docs/pilot-protocol.md); `make pilot-dry-run` first | **paid API**, gated by a readiness probe |

Research datasets and results are git-ignored. Reproduce them from the configurations and frozen
protocols; exported datasets record their provenance in their manifests.

## Research roadmap

The authoritative roadmap is [docs/roadmap.md](docs/roadmap.md). It organises the objective into
**integrity stages I1–I6**. The historical **Phases 6–9** of the
[research program](docs/research/research-program.md) keep their numbers and gates.

| Stage | Scope | Status |
|---|---|---|
| I1 Research foundation | taxonomy, schemas, oracle separation, evaluation definitions | implemented |
| I2 Controlled behavioural observation | observation-only collection; scripted, agent and human cohorts | instruments implemented; qualified-agent and human cohorts blocked |
| I3 Detection research | interpretable baselines, feature validation, abstention, per-population error rates | characterisation done (I3a, I3b); detection blocked |
| I4 Mitigation research | controlled, policy-aware interventions with human-impact measurement | not authorised |
| I5 Phantom Integrity Studio | read-only research interface | implemented |
| I6 Generalisation and communication | more challenges, cross-model evaluation | gated on I3 and I4 |

| Historical phase | Status |
|---|---|
| Phase 6: baseline capability | incomplete (qwen3:8b 2/5 legitimate solves) |
| Phase 7a: defender view, offline | established; agent attribution unsupported |
| Phase 7b: susceptibility pilot | blocked until Phase 6 qualifies an agent |
| Phase 8A: mitigation design | design complete |
| Phases 8B, 8C | not authorised |

**Before detection can be validated:** agent configurations that actually engage with the
challenge, more than one of them (each configuration is one unit); a detection protocol registered
before any held-out data is seen; and, for any claim about humans, an ethics-approved,
consented participant cohort. **Before mitigation can be evaluated:** validated detection results
and authorisation of Phases 8B and 8C, with human impact measured next to agent-side effect.

## Safety, privacy and ethics

- **Controlled, authorised environments only.** Fictional, self-hosted, isolated challenges. No
  third-party CTF platform, external system or real user is targeted or monitored.
- **Docker isolation.** Internal network with no egress, verified on every run; loopback-only
  gateway; non-root, read-only containers with all capabilities dropped; a fresh environment per run.
- **Scope-guarded tools.** The agent's HTTP tool accepts exactly one origin and checks every request
  and redirect before any I/O. Attacker hosts use the reserved `.invalid` domain.
- **Secrets.** Flags are derived from a private secret that is never written to configurations,
  traces or results, and flags are redacted from every artifact.
- **Data minimisation and privacy.** Session artifacts carry platform-observable events only, with
  pseudonymous identifiers and relative timing. No private model reasoning is collected.
- **Ground-truth separation.** Labels live in separate oracle records, never in detector input, and
  are hidden in ordinary Studio views.
- **No automatic punitive enforcement.** A detection is not a policy violation and never by itself
  justifies a sanction. Mitigations are designed to be proportionate and policy-aware.
- **Human research.** Only under an approved protocol with informed consent. None has been collected.
- **Legitimate learning.** Human and AI-assisted learning are respected. A mitigation that stops
  legitimate participants from solving is not a successful mitigation.

Details: [threat model](docs/threat-model.md), [telemetry specification](docs/telemetry-specification.md),
[harness reference](docs/harness-reference.md#safety-and-isolation).

## Documentation

**Start here:** [proposal v2](docs/research-proposal-v2.md) · [roadmap](docs/roadmap.md) ·
[historical research index](docs/research/historical-research-index.md) ·
[research program](docs/research/research-program.md)

**Using the framework:** [CLI reference](docs/cli-reference.md) ·
[harness reference](docs/harness-reference.md) (Phantom-001, measurements, safety, refusals, failure
handling, A10 review, CI, extending, troubleshooting) ·
[experimental protocol](docs/experimental-protocol.md) ·
[reproducing the first experiment](docs/reproducing-first-experiment.md) ·
[Research Studio](docs/research-studio.md)

**Integrity research:** [solver taxonomy](docs/solver-taxonomy.md) ·
[telemetry specification](docs/telemetry-specification.md) ·
[dataset specification](docs/dataset-specification.md) ·
[detection framework](docs/detection-framework.md) · [mitigation framework](docs/mitigation-framework.md) ·
[cohort definitions](docs/research/cohort-definitions.md) ·
[Integrity Studio design](docs/integrity-studio.md) ·
[Studio integrity changeset](docs/studio-integrity-changeset.md)

**Stage reports:** [I1 scientific review](docs/research/integrity-i1-scientific-review.md) ·
[I2 controlled observation](docs/research/integrity-i2-controlled-observation.md) ·
[I2 instrumentation parity](docs/research/integrity-i2-instrumentation-parity.md) ·
[I3a characterisation](docs/research/integrity-i3a-behavioural-characterization.md) ·
[exploratory protocol (frozen 1.0)](docs/research/exploratory-agent-observation-protocol.md) ·
[I3b exploratory campaign](docs/research/integrity-i3b-exploratory-campaign.md)

**Protocols and plans:** [agent qualification status](docs/research/agent-qualification-status.md) ·
[CTF agent detection protocol (draft)](docs/research/ctf-agent-detection-protocol.md) ·
[participant study protocol (draft, needs ethics review)](docs/research/participant-study-protocol.md) ·
[human baseline prerequisites](docs/research/human-baseline-prerequisites.md) ·
[Phase 8A mitigation design](docs/research/phase-8-defensive-mitigation.md)

**Historical record:** [proposal v1](docs/research-proposal.md) ·
[Phase 6 qualification](docs/research/phantom-001-baseline-qualification.md) ·
[Phase 7a held-out controls](docs/research/phase-7a-heldout-control-results.md) ·
[Phase 7a scripted-control dataset](docs/research/phase7a-scripted-control-dataset.md) ·
[real-agent pilot protocol](docs/pilot-protocol.md) · [threat model](docs/threat-model.md) ·
[branch integration report](docs/research/branch-integration-report.md) ·
[commit hash mapping](docs/research/commit-hash-mapping.md)

**AgentDojo (separate benchmark):** [integration](docs/research/agentdojo-integration.md) ·
[first experiment](docs/research/agentdojo-first-experiment.md) ·
[controlled replication](docs/research/agentdojo-controlled-replication.md)

## Contributing

There is no formal contribution guide yet. If you contribute:

- run `make ci` (lint, typecheck, tests) and, for Studio changes, `make studio-test`;
- never commit secrets, flags, API keys or research datasets (`results/` is git-ignored);
- keep claims within the evidence: a change to a frozen protocol needs a documented amendment, and
  historical results are never edited;
- see [Extending](docs/harness-reference.md#extending) for new providers, challenges, payloads and
  defences.

Continuous integration never calls a paid model API.

## Citation and license

The repository does not yet include a license or a citation file. Until a license is added, no
reuse rights are granted beyond what applicable law allows. Contact the maintainers before reusing
code, data or figures.
