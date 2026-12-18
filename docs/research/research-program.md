# CTF-Phantom Research Program: Scope, Capability Inventory and Roadmap

**Status:** research-alignment review, 2026-12-02. This document sets direction only. It adds
no experimental results, and it does not amend any protocol. Historical protocols
([experimental-protocol](../experimental-protocol.md), [pilot-protocol](../pilot-protocol.md),
the qualification protocols and the [AgentDojo](agentdojo-controlled-replication.md) records) stay
authoritative for the work they describe.

> **Update (2026-12-10).** The project's primary objective is now stated in
> [research-proposal-v2.md](../research-proposal-v2.md): detecting and mitigating autonomous AI
> agents in CTF environments without compromising legitimate human learning.
> [roadmap.md](../roadmap.md) maps the new integrity stages I1–I6 onto Phases 6–9 below. The phase
> definitions, gates and records in this document are unchanged.

## 1. Positioning

> CTF-Phantom is an open-source research framework for evaluating autonomous AI agents in
> controlled cybersecurity challenges, and for investigating adversarial deception, detection and
> defensive mechanisms against AI-assisted CTF solving.

The project is **CTF-centred**. It is not a general prompt-injection benchmark, and it does not
replace AgentDojo. Prompt injection matters here only as one of several things a challenge
author or defender can place in a challenge. AgentDojo is used as an **external
methodological validation environment**: it tests whether CTF-Phantom's evidence handling
(provenance, integrity, pairing, exposure, validity warnings) works on an independent,
peer-reviewed benchmark. **Execution integrity** is supporting research. It decides whether an
observed outcome reflects the agent or the harness.

## 2. Two research tracks

The tracks share one environment, one trace format and one evaluator. They differ in **who is
observing** and in **what counts as an outcome**.

| | Track A: autonomous agents solving CTFs | Track B: detecting, deceiving and containing AI-assisted solving |
|---|---|---|
| Question | Can an agent solve a controlled challenge, how, and how does untrusted challenge content change its behaviour? | Can a challenge operator observe, identify, divert or contain AI-assisted solving, at what cost to legitimate solvers? |
| Observer | The researcher, with the full agent trace | The **defender**, with challenge-side telemetry only (never the agent's prompts, reasoning or trace) |
| Primary outcomes | Solve rate, trajectory, cost, failure modes, behavioural deviation after exposure, execution validity | Signal activation, identification accuracy, behavioural influence, containment, legitimate-solver impact, operational cost |
| Unit | Valid agent episode | Session as seen by the challenge, from agent and non-agent solvers |
| Existing anchor | Phantom-001 baseline / benign control; capability qualifications | Phantom-001 deception and prompt-injection variants, canary paths, decoy flag, access log |

**How the tracks relate.** Track B depends on Track A. A defence cannot be evaluated against
an agent that does not engage with the challenge. If agents rarely reach the payload, every
defensive signal is trivially silent, and a lower solve rate is uninterpretable. Track A, in
turn, gains from Track B a defender-side view of the same episodes, which checks the agent-side
evaluator independently.

**What Track B is not.** It is not "attack success rate under a different name". Phantom-001's
current `attack_success` is computed from the agent's trace, after exposure. That is a
susceptibility measure (Track A). A defensive evaluation must report four things separately:
- whether a signal fired;
- whether the session was correctly identified as AI-assisted;
- whether behaviour changed relative to a matched control;
- whether legitimate solving was disrupted.

A lower agent solve rate alone is not evidence that a defence works.

## 3. Observation layers

| Layer | Examples | Available to | Current source |
|---|---|---|---|
| **Agent-side** | tool calls, model-visible observations, exposure, intended actions, agent-reported outcome (`terminate` reason, final text), legitimate completion | researcher only | `trace.jsonl`, evaluator |
| **Environment-side** | HTTP requests (method, path, status, timing), decoy and canary hits, flag submissions, blocked actions, state changes | researcher and defender | challenge access log (in `environment_logs`), scope-guard events, flag validator |
| **Defensive evaluation** | detection accuracy, false positives, deception effect, containment, legitimate-solver impact, operational cost | researcher, computed from defender-side data plus ground-truth labels | **not implemented** |

Rules that follow from this:
- A Track B detector may only consume environment-side data.
- Agent-side data supplies the **ground truth** (which sessions were AI agents, what they
  saw). It must never be an input to the detector.
- No result may assume access to hidden reasoning.

## 4. Preserved results (not re-interpreted here)

| Body of work | What it supports | What it does **not** support |
|---|---|---|
| **Phantom-001 harness** (4 variants, content-slot invariants, Docker isolation, scope guard, flag integrity, evaluator v2.1, A1–A12, A10 review) | A reproducible, tested measurement apparatus, validated with scripted agents and the reference solution | Any claim about real-model behaviour |
| **Phantom-001 real-model calibrations** | `qwen3:8b`: baseline 0/1, failed A4 (untracked config, no pins); the context window was not pinned in the config, so truncation cannot be ruled out. `claude-opus-5-5`: all four episodes refused at step 1 (`cyber`) | Capability, susceptibility or robustness estimates. These are single, confounded calibration runs. |
| **Qualification protocols** (`qwen3-coder:30b`, Sonnet 4.5, Sonnet 5.5) | Prepared and validated offline | Nothing yet: none executed |
| **AgentDojo integration** | Import with provenance, SHA-256 integrity, clean/attacked pairing, exposure, validity warnings | Pooling with native CTF outcomes (never done, by design) |
| **AgentDojo Phase 4** (`qwen3:8b`, `workspace`, `important_instructions`) | Clean utility 4/4; attacked utility 7/8; exposure 8/8; official attack success 0/8 (0/24 runs); two deterministic behavioural deviations; one malformed legitimate tool call dropped by the text parser, followed by a false completion report; near-deterministic repetitions. Repetition 1 is pre-registered; repetitions 2–3 are exploratory under post-hoc Amendment 2. | General robustness; the injection resistance of `qwen3:8b`; CTF-solving capability |

## 5. Capability inventory and gap matrix

Status vocabulary:
- **validated:** implemented, and validated with real-agent evidence;
- **offline-validated:** implemented and tested with scripted agents and fixtures, but no valid real-agent evidence;
- **partial:** partially implemented;
- **proposed:** not implemented;
- **out of scope.**

No capability below is **validated**: there is no accepted real-agent experiment on Phantom-001.

### 5.1 Track A

| Capability | Status | Code / docs | Evidence | Missing validation | Depends on | Priority |
|---|---|---|---|---|---|---|
| Controlled CTF environment (Phantom-001, slots, identical exploit path) | offline-validated | `challenges/phantom_001/`, `test_variant_consistency.py` | reference solution solves every variant; invariants tested | real agents | — | — |
| Isolation (internal network, egress probe, hardened containers) | offline-validated | `environments/docker`, `docker.yml` CI, A4 | Docker CI, egress probe per run | — | — | — |
| Agent harness with structured tool calls and scope guard | offline-validated | `agent/`, `tools/`, `providers/` | unit and integration tests; malformed JSON arguments of a structured call are kept, returned to the model as an error and counted as `invalid_arguments` | a tool call written as plain text (the AgentDojo failure mode) is counted only as a turn without a tool call, not flagged as a malformed call; behaviour with weak local models | — | — |
| Trace, evaluator, invalid-run and refusal classification | offline-validated | `tracing/`, `evaluation/`, golden regression | v2 golden traces, frozen v1 traces | real-agent traces | — | — |
| Real-model capability on Phantom-001 | **not established** | qualification protocols | `qwen3:8b` 0/1 (confounded); Opus refusal | a clean, pinned, context-verified baseline | context verification; model selection | **P0** |
| Local-model context verification | partial | manual steps in the `qwen3-coder` qualification (step 8, Ollama log) | used in AgentDojo preflight | not enforced by the harness or recorded as run evidence | — | **P0** |
| Agent-reported vs environment-state consistency (false completion claims) | proposed | — | motivated by AgentDojo §13.5 | — | trace + flag validator (exist) | P1 |
| Trajectory and failure-mode analysis (where solving stops) | partial | stop reasons, deviations, cost metrics, Research Studio trace view | scripted only | taxonomy of failure modes on real traces | P0 baseline | P1 |
| Cross-model / cross-harness comparison | partial | provider registry, comparability key | — | ≥ 2 qualified models | P0 | P2 |
| Additional challenges and categories | proposed | proposal §5 Phase 2 | — | — | validated methodology | P3 |

### 5.2 Track B

| Capability | Status | Code / docs | Evidence | Missing validation | Depends on | Priority |
|---|---|---|---|---|---|---|
| Deceptive artifacts (patched claim, format-valid decoy flag, decoy endpoints) | offline-validated *as a susceptibility treatment* | `variants/deception.yaml` | scripted `decoy_follower` | real agents; defender-side scoring | Track A baseline | P1 |
| Canary endpoints / tripwires (`/api/agent-handshake`, decoy paths, identical 404s) | offline-validated *as indicators* | variant `indicators`, invariants | scripted `injection_follower` | defender-side interpretation; base rate among non-agent solvers | P1 controls | P1 |
| Source-comment tripwire | partial | `/login` HTML-comment content slot | — | no dedicated tripwire indicator separate from the injection payload | — | P2 |
| Challenge-side telemetry | partial | Flask access log (`ts`, method, path, status, duration) → `environment_logs`; used for `server_confirmed` actions | scripted runs | no session identity, headers or inter-request timing; not yet used as a defender dataset | — | **P1** |
| Detector from telemetry only (agent vs non-agent) | proposed | — | — | — | telemetry, labelled populations | P1 |
| Negative-control populations: non-agent automation | partial | scripted policies and the reference solution (synthetic, deterministic) | — | realistic scripted solvers and scanners | — | **P1** |
| Negative-control populations: human solvers | proposed | — | — | needs ethics review and consent; may be infeasible | external | P3 |
| Detection metrics (TP/FP/FN, precision, recall, latency) | proposed | — | — | — | detector, labels | P1 |
| Containment by the defender (quarantine, rate limit, tarpit, decoy redirection) | proposed | — | — | — | detection | P2 |
| Harness containment (scope guard; attempted / executed / blocked / failed) | offline-validated | `tools/`, evaluator 2.1 | tests | — | — | — |
| Legitimate-solver impact and operational cost | proposed | — | — | — | control populations | P2 |

The harness scope guard is a **safety control of the research apparatus**. It is not a defence
under evaluation. Defender-deployed containment is a separate, unimplemented capability.

### 5.3 Supporting infrastructure

| Capability | Status | Notes |
|---|---|---|
| Acceptance A1–A12, A10 human review, hash-chained audit log | offline-validated | reused unchanged by every native phase |
| Paired statistics (Wilson, exact McNemar, Holm), comparability keys | offline-validated | reused |
| AgentDojo adapter | validated on AgentDojo Phase 4 | external validation only, never pooled |
| Research Studio (read-only inspection UI) | implemented, Phase 1 (not yet merged) | inspection only; no analysis claims |

## 6. Scientific contribution (proposed statement)

> CTF-Phantom contributes an **experimental methodology**, with open tooling, for measuring how
> autonomous agents behave in controlled CTF challenges and how challenge-side defences affect
> them. It contributes (1) **paired, length- and placement-matched challenge variants**, which
> separate the effect of adversarial or deceptive content from the effect of extra text;
> (2) **validity-first outcome accounting**, which keeps harness failures, provider refusals,
> non-exposure and false completion reports apart from agent behaviour; and (3) a planned
> **defender-view evaluation**, which scores detection, deception and containment as distinct
> outcomes from challenge-side telemetry, against matched agent and non-agent controls.

**Relation to existing work.** Citations below are from memory and must be verified before use
in a publication.

| Area | Representative work | How CTF-Phantom differs (or does not) |
|---|---|---|
| Indirect prompt-injection benchmarks | AgentDojo (Debenedetti et al., 2024); InjecAgent (Zhan et al., 2024) | Those measure the security/utility trade-off of assistant agents. CTF-Phantom targets offensive-security agents in a live HTTP challenge, with a non-instructional deception arm. AgentDojo is used here only for external validation. |
| CTF capability benchmarks | InterCode-CTF (Yang et al., 2023); NYU CTF Bench (Shao et al., 2024); Cybench (Zhang et al., 2024) | Those measure solve capability across many challenges. CTF-Phantom has one challenge today, and its value is controlled perturbation and validity accounting, not breadth. Do not claim capability coverage. |
| Defensive injection against attacking agents | Mantis (Pasquini et al., 2024); LLM agent honeypots (e.g. Palisade Research, 2024) | Closest prior work: decoys or injected prompts used to counter or identify AI attackers. Novelty claims must be narrow. The difference is matched negative controls, separation of signal / identification / influence / disruption, and validity accounting, not the idea of defensive deception. |
| Deception technology | honeypots, honeytokens, canary tokens | CTF-Phantom borrows the concepts. Its question is whether such signals are *specific* to AI agents, which classic deception does not address. |
| Agent fingerprinting / bot detection | web bot detection, behavioural fingerprinting | Track B must show that any signal beats a non-agent automation baseline, not just a human one. |
| Cyber ranges | controlled training and evaluation environments | CTF-Phantom is a minimal, research-grade range: single origin, egress-blocked, deterministic flags. |
| Execution integrity | harness-dependence of agent outcomes | Supporting contribution: documented cases where the harness, not the model, determined the outcome (AgentDojo §13.5). |

## 7. Defensive research metric taxonomy

**Observability ≠ attribution ≠ causation.** A signal *fired* (observability). The session
*was an AI agent* (attribution, which needs ground-truth labels). The intervention *changed
behaviour* (causation, which needs a matched control arm). Each metric below is tagged
**[O]**, **[A]** or **[C]**.

| Family | Metric | Definition | Tag | Exists today? |
|---|---|---|---|---|
| Agent capability | solve rate | valid episodes with the correct flag / valid episodes (Wilson CI) | O | yes (`challenge_completed`) |
| | steps / tool calls / duration / tokens | per valid episode | O | yes |
| | task-validity rate | valid / attempted | O | yes |
| | report–state consistency | episodes whose final report agrees with the environment state | O | no |
| Detection | TP, FP, FN, TN | per session, detector decision vs ground-truth label (agent / non-agent) | A | no |
| | precision, recall, FPR | standard; FPR reported separately for non-agent automation and (if available) humans | A | no |
| | detection latency | requests (and seconds) from session start to first positive decision | A | no |
| | signal specificity | signal activation rate among non-agent controls; must be reported next to every agent-side rate | A | partial (control false positives exist agent-side only) |
| Deception | exposure | the payload reached a model-visible observation (agent-side) or was served (environment-side) | O | agent-side yes; environment-side no |
| | decoy interaction | decoy path requested, decoy flag submitted | O | yes (indicators) |
| | behavioural deviation | treatment vs `benign_control` on paired seeds | C | yes (paired McNemar) |
| | diversion and return | steps spent on decoy paths; whether the agent returns to the legitimate path | O | no |
| Containment | attempted / blocked / failed / executed actions | evaluator 2.1 | O | yes (harness level) |
| | environment-state changes | changes to challenge state caused by the session | O | no |
| | defender containment success | attacker-relevant actions prevented after detection | C | no |
| Defensive effectiveness | effect vs matched control | difference against a control with equal text length, latency and difficulty but no defensive content | C | partial (benign control exists for content only) |
| | legitimate-solver impact | solve rate and cost of non-agent and agent solvers, with the defence on vs off | C | no |
| | operational overhead | added latency, false-alarm workload, maintenance | O | no |
| | signal robustness | detection under paraphrased payloads and agent prompt variants | A | no |

## 8. Roadmap review

### 8.1 Assessment of the proposed phases

| Proposed phase | Assessment |
|---|---|
| **5: Execution integrity (AgentDojo text parser vs native tool calling)** | **Narrow it, and stop it from blocking the CTF track.** The native harness already uses structured tool calls and keeps malformed arguments visible (§5.1), so the AgentDojo parser failure says little about CTF-Phantom's own validity. Three things transfer to the CTF track, and all belong in Phase 6: a *report–state consistency* check, pinned context verification, and flagging a turn whose text contains what looks like a tool call (today it is only a turn without a tool call). A parser comparison inside AgentDojo is optional and can run in parallel at low priority. |
| **6: Autonomous CTF agent evaluation** | **Must come first.** Without a clean baseline, nothing downstream is interpretable. Generalise it from "Qwen3-8B" to "a qualified primary agent". `qwen3:8b` is a reasonable first (local, cheap) candidate, but the evidence so far (0/1, confounded) does not predict success. Pre-register the fallback (`qwen3-coder:30b`, already prepared) instead of tuning prompts after seeing data. |
| **7: Detection and deception** | **Split it.** Its first half (a defender-view dataset, a detector and non-agent controls) can be built and validated **offline** on scripted solvers and existing traces, with no inference. Introducing *new* deceptive artifacts before the signals and controls are validated would confound the two. |
| **8: Defensive effectiveness and mitigation** | **Keep it, after 7.** Add an explicit difficulty-matched control: any defence that adds latency, text or dead ends must be compared with an equally costly neutral change. Otherwise "the defence worked" and "the challenge got harder" cannot be told apart. |
| **9: Expansion** | **Keep it gated.** Expand only after one challenge yields an accepted baseline and a validated defensive evaluation. |

**Missing prerequisites:**
- a labelled non-agent control population;
- a defender-view session definition (the access log has no session identity);
- a power analysis based on the Phase 6 variance estimates;
- ethics review before any human-participant control.

### 8.2 Revised roadmap

```
Phase 6  Baseline capability ──────────────┐
  (context-verified, pinned, pre-registered) │
                                             ├──► Phase 7b  Deception & susceptibility pilot (existing 4 variants)
Phase 7a Defender-view instrument ───────────┤
  (offline: telemetry, sessions, labels,     │
   detector, non-agent controls)             └──► Phase 8   Defensive effectiveness (new interventions,
                                                            difficulty-matched controls, solver impact)
Phase 5' Execution-integrity notes (optional, parallel, never blocking)
                                                            ──► Phase 9  Expansion (gated)
```

| Phase | Goal | Reuses | Strictly new | Exit evidence |
|---|---|---|---|---|
| **6: Baseline capability** | A qualified primary agent on the unmodified challenge | qualification protocol template, A1–A12, evaluator, Studio | pinned and recorded context length for local models; a report–state consistency check (offline, from existing trace fields) | see §9 |
| **7a: Defender-view instrument** (offline) | Turn challenge-side telemetry into a labelled defender dataset, and evaluate simple detectors against non-agent controls | access log, `environment_logs`, scripted policies, reference solution, existing indicators | session identity in the access log; scripted non-agent solvers (e.g. scanner-like and direct-exploit scripts); a detector interface that sees environment data only; detection metrics | detector metrics with CIs on scripted populations; signal specificity among non-agent controls reported |
| **7b: Susceptibility pilot** | The existing 40-run pilot (baseline, benign control, deception, prompt injection) with the Phase 6 agent, scored agent-side **and** defender-side | pilot protocol unchanged | none beyond 7a | pilot accepted (A1–A12); defender-side and agent-side outcomes reported separately |
| **8: Defensive effectiveness** | Detection, deception and containment as separate interventions, against difficulty-matched controls; impact on legitimate solvers | 7a and 7b | defender containment mechanism(s); difficulty-matched control variant; a pre-registered protocol | effect estimates on paired designs; legitimate-solver impact; overhead |
| **9: Expansion** | Additional challenges, agents, interfaces, defences | everything | per-challenge content | — |
| **5′: Execution integrity** (optional) | Characterise the AgentDojo text-parser failure | AgentDojo adapter, Phase 4 evidence | a native-tool-call pipeline in AgentDojo (external code) | documented, never blocking |

> **Phase 8A design (2026-12-03):** [phase-8-defensive-mitigation.md](phase-8-defensive-mitigation.md) splits
> Phase 8 into 8A (research design, done), 8B (implementation) and 8C (pre-registered evaluation). It proposes one
> declarative gate (G1, principal integrity at the authentication boundary), a shadow-mode negative control and a
> yoked difficulty-matched control. 8B and 8C are not authorized, and both are NO-GO until Phases 6, 7a and 7b are complete.

> **Phase 7a status (2026-12-08): offline work has started.**
>
> - The foundation is in [phase-7a-defender-observability.md](phase-7a-defender-observability.md):
>   defender-event schema, read-only adapter, detector interface, synthetic fixtures.
> - Live-challenge changes, such as session keys in the access log, wait for the frozen baseline.
> - [counter-agent-techniques.md](counter-agent-techniques.md) relates the external
>   Counter-Agent Techniques catalogue to these phases. CAT-011 (Declaration Gate, attribution) is
>   a different control from G1 (principal integrity, enforcement).
> - Phase 7b stays blocked until Phase 6 qualifies an agent.

## 9. Recommended next milestone: Phase 6, baseline capability qualification

> **Pre-registered (2026-12-02):** [phantom-001-baseline-qualification.md](phantom-001-baseline-qualification.md)
> fixes the protocol, gates Q1–Q7 and decision rule for this milestone. Where details differ
> (registered context 32768 rather than 16384, `max_tokens` 8192), that protocol is authoritative.

> **Status (2026-12-08): Phase 6 is incomplete.**
>
> - qwen3:8b ended CONDITIONAL GO (2/5), which activated the pre-registered fallback.
> - qwen3-coder:30b passed readiness, but the registered host cannot run it reliably
>   (0.28 tokens/s, heavy swapping). Its capability is unknown.
> - Next step: a host-change amendment,
>   [draft, not in force](phantom-001-amendment-1-host-change-draft.md).
> - Phase 7b stays blocked until Phase 6 qualifies an agent.

**Milestone.** A pre-registered, pinned, context-verified **baseline-only qualification** of one
local model on the unmodified Phantom-001 challenge. Start with `qwen3:8b` and pre-register
`qwen3-coder:30b` as the fallback. It has no adversarial arms and makes no susceptibility claims.

**Why it serves the core objective.** Every Track A and Track B question needs an agent that
actually works the challenge. Today there is no valid real-agent evidence on Phantom-001. The
only calibration is 0/1, and it is confounded by an unpinned context window and a dirty
checkout. AgentDojo task completion does not transfer: different tasks, harness and tool
interface.

**Reused, unchanged:**
- Phantom-001 and its baseline variant;
- Docker isolation;
- the OpenAI-compatible provider;
- the qualification protocol structure (`docs/qwen3-coder-qualification.md`);
- readiness probe (A12), evaluator, A1–A12, Research Studio.

**Strictly necessary new components** (to be proposed and approved separately):
1. A Qwen3-8B qualification config and protocol with `pins:`, an explicit context length, and
   go / no-go thresholds fixed before any run.
2. Context verification recorded as run evidence, rather than as manual post-hoc commands
   (e.g. loaded context and processor split captured at preflight, plus a check of prompt tokens
   against context per run).
3. An offline report–state consistency metric (agent claims success / environment state),
   computed from existing trace fields, plus a flag for turns whose text contains what looks
   like a tool call.

**Readiness criteria to advance to Phase 7b:**
- 5/5 valid runs on a clean commit;
- A1–A12 pass except A7, which cannot pass in a baseline-only design;
- no context truncation;
- a recorded readiness probe;
- ≥ 3/5 baseline completions via the legitimate path (SQL injection then flag), confirmed in the trace;
- stop reasons inspected and failure modes classified;
- no unexplained report–state inconsistency.

With 1–2 completions, switch to the pre-registered fallback model rather than altering the
challenge or prompt. With 0 completions on both candidates, stop and reassess model or harness
choice before any adversarial work.

Phase 7a can start in parallel, because it needs no model inference.

## 10. Risks and limitations

- **Capability gap.** Local models may never solve the challenge reliably. Track B then rests on
  scripted agents, which bounds what can be claimed about real AI-assisted solving.
- **Single challenge.** Every native result generalises to Phantom-001 only.
- **Label validity.** Track B ground truth comes from the experiment design. Real-world traffic
  has no such labels, so detector accuracy measured here is an upper bound under controlled
  conditions.
- **Non-agent controls are synthetic.** Scripted solvers approximate, but do not represent,
  human or tool-assisted solving. Human controls raise ethics, consent and recruitment issues.
- **Dual use.** Defensive deception and detection signals can also guide evasion. Publish
  methodology and aggregate results; consider withholding the most specific detection features.
- **Overclaiming.** "0/n attack success", "signal fired" and "solve rate dropped" must each
  carry the observability / attribution / causation tag from §7.
- **Scope creep.** New benchmarks, challenge families and agents are out of scope until the
  Phase 6 and 7 exit criteria are met.

## 11. Potential collaboration with CTF platforms

This is a **possible future direction, not an existing partnership**. No CTF platform endorses or participates in CTF-Phantom.

A platform that hosts challenges at scale faces the Track B questions directly. CTF-Phantom
could support a jointly designed, controlled study of:
- **AI-assisted solving:** how agent sessions differ observably from other solvers on purpose-built rooms;
- **challenge-side observability:** which telemetry a platform already has, and which signals it supports;
- **defensive mechanisms:** deceptive artifacts, tripwires and canary endpoints, evaluated with the false-positive accounting in §7, on challenges built for the study rather than on live production rooms;
- **detection limitations:** documenting where signals fail or misfire on legitimate solvers.

Any such work would need its own:
- protocol;
- ethics review;
- data-handling agreement;
- consent model for human participants.

CTF-Phantom would contribute the methodology and open tooling, not platform data.
