# CTF-Phantom: research alignment, architecture and implementation review

Date: 2026-12-15. Review only. No merge, commit, push, model call or external access was made,
and no historical artefact was modified. Uncommitted file; the owner decides whether to keep it.

Evidence labels used below:
- **[V]** verified in code or by command during this review;
- **[T]** verified by a test run during this review;
- **[R]** reported by earlier development work, not re-verified here;
- **[H]** unvalidated hypothesis;
- **[P]** proposed only;
- **[U]** information unavailable.

---

## 1. Executive summary

CTF-Phantom has strong infrastructure and almost no empirical evidence about the primary
objective.

**Infrastructure: rigorous, tested and well-guarded [V][T].** It provides:
- a hardened, hash-pinned challenge;
- reproducible runs with provenance;
- an integrity package that separates observable from oracle data;
- an evaluation module that does not inflate its evidence: undefined metrics stay undefined,
  abstentions are counted, false-positive rates are reported per profile, and intervals are
  withheld under dependence;
- a secure, read-only Studio.

**Empirical evidence for the four pillars: absent.**
- **Detection.** No detector makes a prediction. Both registered baselines always abstain.
- **Characterisation.** The only non-synthetic observable data are 280 deterministic
  scripted-control sessions. They form 14 script × deployment cells from 8 scripts, and 5
  qwen3:8b traces from one configuration.
- **Mitigation.** Design documents only. The historical deception and prompt-injection variants
  measure agent susceptibility, not mitigation.
- **Validation (human impact).** No human data, collection path or ethics approval exists. That
  is correct at this stage, but it means no false-positive rate on humans can be measured.

**The binding constraint is a usable agent cohort, not software.** qwen3:8b failed Q5 (2/5). The
qwen3-coder:30b fallback cannot run on the registered 24 GB host.

**New P0 finding: the uncommitted Stage I2 is cohort-confounded.** The independent audit found
it, and I re-checked it in the code.

- **Scripted controls go through a different path.** They are collected from raw logs, with no
  lifecycle and no flag outcomes. Agent sessions come through the trace bridge, which records
  both.
- **The paths diverge on identical traffic.** They produce different `data_completeness`,
  missing-observation codes, completion status, event types and timing origin.
- **The divergence reaches the detector.** All of these fields are in the `DetectorView`.
- **So any detector trained on agent versus scripted data would separate instruments, not
  behaviour.** On completeness alone it would score 100%.

The existing `instrumentation_differences` check cannot catch this, because both paths report the
same `observation_source`.

**Recommendation.** Fix instrumentation parity before I2 is committed (§21, task 1). Then remove
the agent-cohort blocker (task 2). Then run the smallest real comparison (§22). More dashboards,
schemas or documentation would not move the objective.

---

## 2. Verified repository and worktree state [V]

| Checkout | Branch / HEAD | Uncommitted | On GitHub? |
|---|---|---|---|
| `~/Documents/GitHub/CTF-Phantom` | `main` 565bd2d | clean | yes |
| `~/Developer/CTF-Phantom` (Studio) | `feat/research-studio` 2776489 (1 commit since d874377) | the **entire Studio prototype**: `studio/`, `src/ctf_phantom/studio/`, `tests/studio/`, docs, plus 7 modified files | branch commits no; prototype never committed |
| `~/Developer/CTF-Phantom-phase6` | `feat/phase6-baseline-qualification` f8e9920 (8 commits) | clean | no |
| `~/Developer/CTF-Phantom-phase7a` | `feat/phase7a-defender-observability` 10ce3fe (14 commits) | clean | no |
| `~/Developer/CTF-Phantom-integrity` | `feat/integrity-foundation` d80ade7 (15 commits) | **Stage I2**: 28 modified, 13 untracked files, plus this report | no |

**Topology.**
- **These are separate clones, not git worktrees.** Their local `main` refs are stale (636f00a).
- **Common base.** All four lines branch from **d874377**.
- **`main` adds nothing in content.** `git diff d874377 565bd2d` is empty: the merge of 5b44507
  changed no files. Every line therefore already contains `main`'s content; only the merge commit
  is missing.
- **Shared history.** Phase 6 and Phase 7a share history up to 4639d3f. They then hold two
  commits with the same subject: Phase 6's 17d2cfd and Phase 7a's ef0c80e.
- **Phase 6** adds f8e9920 (host-migration draft).
- **Integrity** is Phase 7a plus d80ade7 (I1).
- **Studio** is 2776489, the first commit of the shared research line.

**Read-only merge simulation** (`git merge-tree --write-tree`):
- integrity HEAD with `main`: clean;
- Phase 6 (f8e9920) with integrity HEAD: clean.

**Threat model.** Studio adds §9 and integrity uses §10, by design, so the sections do not
collide.

**Overlap.**
- No duplicate Studio exists. Integrity has a backend `EvidenceService` with no frontend.
- AgentDojo exists once, in `src/ctf_phantom/integrations/agentdojo/`.

---

## 3. Current architecture [V]

```
challenges/phantom_001 (hash-pinned) ──► environments (docker/local, egress blocked)
        │ access log, flag validator                      │
        ▼                                                 ▼
runner + agent loop + providers ──► tracing (trace.jsonl, provenance) ──► evaluation (metrics, A1–A12, Q1–Q7)
        │                                                                   │
        │   Phase 7a defender/ (stream 0.2, controls C1–C10, 2 rule detectors)
        ▼
integrity/ (I1 committed, I2 uncommitted)
  observation · sessions/DetectorView · groundtruth/ResearchRecord · datasets/manifests
  detection/{features, baselines, registry, evaluation} · policy · mitigation (records only)
  collection (I2) · convert_phase7a (I2) · evidence_service (I2, no UI yet)
studio/ (uncommitted; reads native runner output only)
integrations/agentdojo (separate benchmark line)
```

The integrity package has about 3,200 lines in 22 modules. It is coherent; one concern is that
`collection.py` (455 lines) puts parsing, derivation and the trace bridge in a single module.

---

## 4. Stage I1 review

| Requirement | Status | Evidence |
|---|---|---|
| Unknown profile supported | yes [V] | `taxonomy.py` (`UNKNOWN`); evaluation excludes it and counts the exclusion (`detection/evaluation.py:166-168`) |
| Detectors can abstain | yes [V] | `DetectionDecision.ABSTAINED`; abstaining must predict `unknown` (`detection/schemas.py:114-116`) |
| Missing observations not treated as suspicious | **mostly** | `features.py` reports missing with a reason; but see L5: `flag_submission_count` reads 0 when flags were never instrumented (`features.py:69-70`) |
| Synthetic data not presented as evidence | yes [V] | `SYNTHETIC_LABEL` on reports (`evaluation.py:242`); fixtures are labelled |
| Traditional automation not classified as AI | yes [V] | taxonomy 1.1 `scripted_automation` is coupled to the `scripted_control` source in both directions (`groundtruth.py`); test `test_scripted_controls_are_never_humans_or_agents` |
| Scores not probabilities without calibration | yes [V] | `ScoreSemantics`; ECE only for `calibrated_probability`, with an in-sample note; `run_detector` rejects contradictory semantics (`detection/base.py`) |
| Detector output cannot become a label | yes [V] | labels come only from `ResearchRecord`; `LabelSource` has no detector-derived value |
| Policy separate from classification | yes [V] | `policy.py` has no sanction field (line 10); `HumanReview` is a separate model |
| No automatic enforcement | yes [V] | `mitigation.py:88` `operational_enforcement: Literal[False]`; forbidden effects listed at lines 67-72 |

**Detectors [V].** Exactly two are registered (`detection/registry.py`):

| Detector | Version | Input | Output | Calibration | Validation |
|---|---|---|---|---|---|
| `abstain-reference` | 1.0.0 | nothing | always abstains | n/a | null baseline |
| `observable-signals` | 0.1.0 | `http_request` | always abstains; reports 8 features plus `signal` events with evidence references | n/a | none |

The Phase 7a rule detectors (`DecoySignalDetector`, `AuthenticationSequenceDetector`) live in
`defender/`, not in the integrity registry.

**Architectural findings.**
- **A1 (P2)** `observable-signals` and the feature `signal_event_count` read `signal` /
  `signal_rule_id`. Those fields reveal the deployed variant (scientific review R5). I2 strips
  them, but `observation.events_from_defender_input` still writes them (`observation.py:107-108`).
  The fields should be removed from the detector-facing feature set, or the feature retired.
- **A2 (P2)** `detector_view` passes every metadata key except `t_offset_ms`
  (`sessions.py:183`). The only defence is a key blocklist regex (`observation.py:29`). A
  per-event-type allow-list would make the observation boundary explicit and testable.
- **A3 (P3)** Mitigation and policy records are well constrained, but nothing consumes them yet.
  This is acceptable as a schema reservation; do not extend them until an experiment needs them.

---

## 5. Stage I2 review

**Status: implemented [V], software-tested [T], not experimentally used, uncommitted.** It is an
extension outside `challenges/phantom_001`. The challenge hash is unchanged (§8).

| Category | What is collected | Origin | Relevance [H] | Real operator could see it? | Privacy risk | Confounders / limits |
|---|---|---|---|---|---|---|
| Lifecycle | `session_created` / `session_terminated` with `end_reason` | harness `environment_ready` / `run_finished` | session length, abandonment | yes (platform start/stop) | low | **agent path only** (L1). `run_finished` comes after log collection and teardown (L2) |
| Pseudonymous ids | `ses_` / `exp_` / `ev_` HMAC | collector | linkage without identity | n/a | low; key sits next to the data (L11) | one `exp_` per cohort is visible in the research view |
| HTTP request | method, sanitised path, status, query parameter *names*, auth outcome from status, `response_ms` | challenge JSON access log (container) | exploration breadth, error rate, ordering | yes | low; query keys bypass sanitising (L12) | container clock (L3); backend-dependent `response_ms` [H] |
| HTTP response | status, duration | access log | fingerprinting errors | yes | none | no body or size |
| State transitions | `authenticated`, `protected_view_reached` (derived) | rules over the access log | progression | yes (inferred) | none | Phantom-001-specific rules; one stream per instance |
| Artifact access | `robots_txt`, `notes_page` first access (derived) | access log | reconnaissance pattern | yes | none | same |
| Flag outcome | index, correct, well-formed; never the value | harness validator | attempts, guessing | yes | none | **agent path only** (L1, L5) |
| Completion | `challenge_completed` (derived) | first correct flag | outcome | yes | none | requires flag instrumentation |
| Ordering | `seq` | collector | sequences | yes | none | cross-source order is approximate (two clocks) |
| Timing | relative, coarse or order-only offsets | mixed clocks | tempo [H] | yes | coarse mode limits biometrics | **origin differs by path** (L2); negative skew clamped to 0 (L3) |
| Completeness | `data_completeness` plus codes | collector | honesty about gaps | n/a | none | **differs by path on identical traffic** (L1); log-capture error yields "complete" (L4) |
| Provenance | raw-line SHA-256, log SHA-256, versions | collector | verifiability | n/a | unkeyed line hashes include query values (L13) | — |
| Export / validation | `session export`, `validate`, `verify` | CLI | reproducibility | n/a | — | exit code 9 on failure |

**Informativeness.** With one challenge, about 8 request paths and no bodies, this telemetry is
thin. It can describe *what was requested, in what order, with what result and roughly when*.
Whether that separates agents from humans or scripts is an open hypothesis [H]. It is plausible
for the ordering and progression features. It is weak for counts. Timing is risky (confounded by
infrastructure, and potentially biometric).

The current feature set (`features.py`, 8 features) contains no sequence or progression features
(time-to-authentication, recon-before-exploit order, retry structure). That is where the research
value would be [H].

---

## 6. Ground-truth leakage findings

**Sound [V]:**
- `DetectorView` excludes experiment id, condition, policy, provenance, versions, wall-clock time
  and notes.
- Missing observations reach detectors as codes only.
- Ids are keyed HMACs with one format for every cohort.
- `seq` is contiguous.
- No User-Agent is parsed.
- Labels come only from research records.
- No subprocess, eval or pickle in `integrity/`.
- `research_view` requires research mode.
- None of the 280 real sessions contains a flag-shaped string or an `@`.

**Defects.** "Probe" means a read-only script run in a temporary review directory (not committed).
Each probe's behaviour is now covered by the regression test named in the last column.

| # | Sev. | Finding | Evidence | Regression test |
|---|---|---|---|---|
| L1 | **P0** | Completeness, missing codes, completion status and lifecycle/flag event types differ by collection path on identical traffic. All 280 controls are `partial` with `[flag_validator_not_instrumented, session_lifecycle_not_recorded]`; the same lines through the trace bridge are `complete` | `convert_phase7a.py:136-140` (`lifecycle=None, flag_outcomes=None`) vs `collection.py:405-410`; reach the view at `sessions.py:178-184`; probe | feed identical lines through both paths and assert equal `DetectorView`s, or have manifest validation refuse mixed instrumentation profiles |
| L2 | **P0** | Timing origin differs: `environment_ready` for agents, first access record for controls. Agent duration includes post-run teardown. Lifecycle and flag events count as timed events | `collection.py:284`; `features.py:73-74`; probe: same lines → 8020 vs 11000 ms duration, 1500 vs 1100 ms median gap | HTTP-only timing features identical across paths for identical lines |
| L3 | P1 | Clock skew is hidden: negative offsets are clamped to 0, with no code emitted | `collection.py:149`; probe with 3 s skew | skew → explicit missing code / note, not clamping |
| L4 | P1 | Log-capture failure → `complete` session with zero requests (the `error` is ignored) | `collection.py:391`; probe | capture error → `access_log_unavailable` |
| L5 | P1 | `flag_submission_count` = 0 when flags were never instrumented ("missing" becomes zero) | `features.py:69-70` | code present → feature missing |
| L6 | P1 | `instrumentation_differences` compares only `observation_source`; it cannot fire for L1 | `datasets.py:293-296` | mixed agent/scripted manifest → warning or error |
| L7 | P1 | Condition confounded with cohort: conversion forces `allow_intervention=True` (160/280 are deception or prompt_injection), while agent export refuses interventions by default. Decoy paths appear only in the scripted cohort | `convert_phase7a.py:140`; `collection.py:184-187` | evaluation refuses condition imbalance across profiles |
| L8 | P2 | End-reason vocabulary exists only for agents | `collection.py:90-97` | covered by the L1 fix |
| L9 | P2 | No metadata allow-list in `detector_view` | `sessions.py:183` | allow-list per event type |
| L10 | P2 | Manifest and record order is grouped by population; grouping-key names identify the cohort type | probe | sort by session id; same grouping keys across cohorts |

**Equivalence across solver profiles.**
- **Scripted controls:** path A (raw log).
- **Autonomous agents:** path B (trace bridge).
- **All human profiles** (human only, traditional automation, AI-assisted, human-supervised
  agent): no collection path exists. A real platform would add a third clock and a third
  completeness profile [U].

Equivalence is therefore **not** achieved today. The fix is structural: all cohorts must go
through one path.

---

## 7. Security and privacy findings

- **Data minimisation [V].** Never read: bodies, cookies, credentials, IP addresses, User-Agent,
  keystrokes, prompts or model output. Query *values* are dropped. Flags and e-mail addresses are
  redacted from paths, which are capped at 256 characters.
- **Gaps [V] (L12, P2).**
  - Query parameter *names* bypass `sanitize_path` (`collection.py:201`), so an e-mail address
    used as a key survives.
  - Not redacted: JWT-like or token path segments, `;jsessionid=`, `user:pass@`, and flags with a
    body over 200 characters.
- **Files [V].**
  - `safe_io.confined_path` rejects symlinked components and checks the resolved path stays
    inside the root.
  - Size limits apply.
  - JSON is parsed with NaN rejected in `safe_io`, but `read_trace_facts` accepts NaN and up to
    512 MB (P3).
  - `--out` follows a symlink to an empty directory (P3).
  - `EvidenceService` discovers manifests with `rglob` and checks `is_symlink` on the manifest
    only. On Python 3.14 a symlinked directory was not followed (tested). Python 3.12, the
    project minimum, was not tested. Artifacts are still loaded through `safe_io` (P2, defence
    in depth).
- **Pseudonymisation (L11, P2).**
  - `session-key.hex` is mode 0600, but sits in the dataset's own `oracle/` directory, which is
    0755.
  - `research-records.json` is 0644.
  - Copying the tree copies the key, which allows recomputing `ses_` ids from guessed run ids.
  - The key should live outside the dataset tree.
- **Docker isolation [T].** Egress blocked, loopback gateway (I2 Docker test passed; Phase 7a
  recorded egress blocked in 280/280 [R]).
- **No command execution or external access** in `integrity/` [V].
- **Human research [V].**
  - Not implemented prematurely.
  - The schemas only *require* consent, ethics and retention references for human data
    (`datasets.py:84-87`, `groundtruth.py:77`).
  - The participant protocol is a document.
  - Retention and publication rules are documented [R]. No real participant data exists.
- **Studio [V by subagent, spot-checked].**
  - Loopback-only bind; Host and Origin guard; GET only; strict CSP; text-node rendering;
    `dangerouslySetInnerHTML` banned by lint.
  - Flags redacted on output. But trace search matches **before** redaction, so searching
    `PHANTOM{` reveals which lines held flags (`studio/services.py:345-347`, P2).

---

## 8. Historical experiment compatibility [V]

| Check | Result |
|---|---|
| `challenge_hash` (`sha256_tree(..., exclude_dirs={"variants"})`) | `e25712e7955b27f5702b69e85fe9bdb7f8c1239be3fccfbc7451ac51887a2e15` in **all four** checkouts; equal to all 34 pins in the Phase 6 results |
| `variants/` tree digest | identical across all four checkouts |
| Golden / legacy regression fixtures (`tests/regression`) | byte-identical `main` vs integrity |
| Evaluator | changes since d874377 are additive only (`evaluation/integrity.py`, `evaluation/qualification.py`); `metrics.py` is untouched |
| Phase 7a source dataset | unchanged by conversion (digest test passed on the real directory) |
| Reference solve on every variant (local) | all solvable; no indicator false positives |
| Phase 6 results directory | read only; the machine decision is `PENDING_MANUAL_REVIEW` with Q5 `fail` (2/5) and Q7 `manual`; the operator report records CONDITIONAL GO [R] |

**Not verified:**
- the Docker image content ids against the Phase 7a records (not re-hashed here);
- the AgentDojo A1–A12 outcomes (not re-run; no model calls).

**Interpretation note (P2).** The Phase 7a results table reports Wilson intervals over 20
deterministic seeds per cell (`phase-7a-heldout-control-results.md` §8). The same document says
the seeds "are not independent samples" (§10, line 332). The I1 rule (R2) would withhold those
intervals. The historical document must not be edited. Any reuse should quote the counts, not the
intervals.

---

## 9. Dataset readiness

| Category | Available | Sessions | Independent units | Ground truth | Completeness | Use |
|---|---|---|---|---|---|---|
| Synthetic fixtures | yes, generated on demand (`tests/fixtures/integrity/generate_synthetic_v1.py`) | design-dependent | n/a | synthetic | by design | software tests only |
| Scripted controls | yes (git-ignored, `results/integrity_datasets/phase7a-scripted-controls-v1/`) | 280 | **8 scripts** (14 cells); seeds dependent | `scripted_control` | `partial` (no lifecycle or flags) | pipeline tests; false-positive analysis *for scripts* |
| Autonomous agent | 5 qwen3:8b Phase 6 traces (exportable read-only, not stored as a dataset) | 5 | **1** configuration | `controlled_assignment` (possible) | `complete` | pipeline tests only |
| All four human categories | **none** | 0 | 0 | — | — | — |

**Readiness:**

| Purpose | Ready? | Why |
|---|---|---|
| Test the observation pipeline | **yes** | — |
| Test feature extraction | **yes**, once L5 is fixed | — |
| Evaluate a detector | **no** | 1 agent unit; cohorts are instrument-confounded (L1, L2) |
| Human false-positive rates | **no** | no human data |
| Generalisation | **no** | one challenge |
| Selective mitigation | **no** | no agent cohort, no human cohort |

**Scripted-control conversion [V].**
- Re-collected from raw logs.
- 280/280 sessions; 0 cross-check mismatches against the stored 0.2 events.
- Source hashes are recorded in `oracle/conversion-provenance.json`.
- Missing data is annotated, not fabricated.
- Classified correctly as `scripted_automation`.
- Its *meaning* is preserved, but its *instrumentation* differs from the agent path (L1, L2).

---

## 10. Detection research readiness

- **Detectors.** Only `abstain-reference` and `observable-signals` are registered; neither
  predicts.
- **The evaluation module is sound [V]:**
  - coverage and abstention reported;
  - recall, false-negative rate, specificity and false-positive rate on covered sessions;
  - precision with study prevalence;
  - F1 `None` when undefined;
  - false-positive rate per profile;
  - latency only when evidence offsets exist;
  - intervals withheld when independent units < sessions.
- **Gaps:**
  - **E1 (P1)** No unit-level alternative when intervals are withheld. Aggregate per independent
    unit (per configuration or participant), or use a cluster bootstrap with the number of units
    reported. Otherwise every realistic dataset (few configurations, many runs) yields "withheld"
    and nothing else.
  - **E2 (P2)** Metrics on covered sessions only can flatter a detector that abstains on hard
    negatives. Per-profile abstention counts exist (good). Also report an "abstain = not flagged"
    view for the human-impact question.
  - **E3 (P2)** One dependence key at a time. Agent data needs nesting: model → configuration →
    seed.
- **Features.** 8 count and timing features. No sequence, progression or flag-attempt features
  [V]. Research dimensions worth registering as hypotheses [H]:
  - order of reconnaissance versus exploitation;
  - time from first request to `authenticated` and to `protected_view_reached`;
  - retry and backoff structure after 4xx responses;
  - path-novelty rate;
  - flag-attempt spacing and well-formedness.

  None of these is an indicator yet, and no threshold should be set before labelled data exists.

---

## 11. Mitigation research readiness

| Capability | Status |
|---|---|
| Observation-only control | yes: `observation_only` versus `controlled_intervention` [V] |
| Experimental assignment, versioned configuration | historical runner variants plus `mitigation.StudyPlan` records [V]; there is no assignment engine for mitigations |
| Policy, human review | records only [V] |
| Exposure | historical `exposed` flag in traces (Phase 1–5 evaluator) [V] |
| Agent completion | yes (evaluator) [V] |
| Human completion, friction, accessibility, overhead | **none** |

**Outcome separation.**
- **Separate in the historical evaluator and Phase 6 [V]:** refusal (`refusals.json`), failure
  classes (`model_gave_up`, `model_wrong_flag`) and environment invalidity.
- **Collapsed in I2:** `refusal`, `no_tool_calls` and `terminated` all become
  `participant_ended` (`collection.py:90-94`). That is correct for the observable view.
- **But not preserved:** `ResearchRecord` does not keep the original stop reason, only a
  `trace_ref` (P1, M1).

  Mitigation analysis must distinguish provider refusal, agent failure, environment failure and
  intervention effect. It would have to go back to the raw traces. Add the original stop reason
  and failure class to the research record (oracle side).

**Historical deception and prompt injection.** These measure whether an agent is exposed to, and
influenced by, embedded content. They are not operational mitigations:
- there is no human-impact arm;
- the payloads are adversarial treatments;
- their acceptability for real participants is unassessed.

They are best kept as **agent-susceptibility probes** and as candidate inputs to a future,
separately registered mitigation study (`phase-8-defensive-mitigation.md` [P]).

---

## 12. Agent qualification blockers [V][R]

| Agent | Result |
|---|---|
| qwen3:8b (local) | validity gates pass; Q5 **2/5** (Wilson [0.118, 0.769]; threshold 3/5); not qualified; tool calling verified (Q4 pass) |
| qwen3-coder:30b (local) | not run: 81.5% GPU residency, 0.28 tokens/s, 14 GB swap on the 24 GB host. The host-change amendment is a **draft** (f8e9920, unmerged) |
| Claude Sonnet 4.5 / 5.5 | prepared, never run (paid; needs approval). Sonnet 4.5 has retired |
| Claude Opus 5.5 (calibration) | provider refusal at step 1 (category `cyber`) |

**Tool-calling compatibility.** This is not the blocker for qwen3:8b. Q4 passed, with no text-format tool calls recorded.

**What has to be resolved:**
1. a host on which qwen3-coder:30b is fully resident (amendment criterion 3);
2. committing the amendment before running;
3. the flag secret delivered out of band;
4. or a researcher decision on a paid model.

The gates stay as they are.

**A protocol question for the owner (not a gate change).** Phase 6 qualification asks whether an
agent *can solve* the challenge. A detection cohort needs agents that *engage*. These are
different questions.
- A failed qualification does not make agent traces worthless as behavioural data.
- But the registered I2 plan (`agent-qualification-status.md` §5) requires qualification first.
  Changing that is the owner's decision.
- It would need its own pre-registration. Any detector result from non-qualifying agents would
  describe "agents that engage but mostly fail", and must say so.

---

## 13. AgentDojo relevance

| Component | Recommendation |
|---|---|
| Adapter, provenance and schemas (`integrations/agentdojo/`) | **preserve, maintain independently**; useful for agent-compatibility checks and provenance patterns |
| Controlled replication (Amendments 1–2, RQ4 trajectory deviation) | **preserve as history**; RQ4 ("tool-use trajectory changes under injected content regardless of attack success") is the part closest to CTF characterisation |
| Further AgentDojo experiments | **defer** |

AgentDojo is not a CTF benchmark. Its `utility` and `security` scores are not CTF completion or
detection labels. It has no human arm. Effort spent there does not move agent detection on CTF
challenges.

---

## 14. Phantom Integrity Studio review

The prototype is uncommitted, so this review is static: the subagent read the code and ran the
55 Python tests, which passed. Screenshots and the frontend tests were not examined.

**Implemented.**
- A FastAPI read-only backend and a React frontend.
- **Pages:** Overview, Experiments, Experiment detail (Results, Episodes, Acceptance,
  Configuration, Provenance), Trace Explorer, Docs and Settings.
- **Planned, disabled:** Challenge Atlas, Analytics and Evidence Review.
- **Data source:** native runner output only. **No integrity schema is read**: no
  `SessionArtifact`, `DetectorView`, manifest or detection result.

| Prio | Finding | Evidence |
|---|---|---|
| P1 | Scripted-provider runs carry no evidence-status label (synthetic, scripted or empirical) | no "synthetic" or "scripted" string in `studio/src` |
| P1 | The Overview has no research-maturity statement (implemented / validated / pending); detection and mitigation are absent | compare `EvidenceService.overview().statements` |
| P1 | Integrity views are not wired. The required work is GET routes wrapping `EvidenceService`, a configurable integrity root and a research-mode gate | `docs/integrity-studio.md` §13 |
| P2 | Trace search matches pre-redaction bytes (flag-presence oracle) | `services.py:345-347` |
| P2 | Planned nav items are unfocusable `<span title>`, so the explanation is invisible to keyboard and screen-reader users | `Sidebar.tsx:24-27` |
| P2 | Navigation is experiment-centric; there are no Session, Detection or Mitigation slots | `nav.ts:21-23` |
| P2 | Overview and list endpoints walk every experiment directory | `services.py:171,566-589` |
| P3 | Dense stat row and 11-column table; header hard-codes `127.0.0.1`; absolute results path shown | `ResultsTab.tsx`, `AppShell.tsx:42` |

**Strengths to reuse:**
- the security middleware and CSP;
- `safe_child` and the bounded reads;
- `None` shown as undefined rather than 0%;
- no pooling of rates across experiments;
- landmarks tagged with their source;
- the trace timeline as the template for a Session Explorer;
- `definitions.py` as the pattern for a detector registry view.

A Challenge Atlas (components, observation points, trust boundary, oracle-only data) would help
explain the boundary from §6. It is P2 and should wait until L1 and L2 are fixed, so it does not
draw a boundary that is wrong today.

---

## 15. Integration strategy

**Recommended order.** None of this is performed here; each merge needs the owner's approval.

1. **Phase 6 → main** (f8e9920; 8 commits). This is the foundation: protocol, qualification
   tooling, `evaluation/qualification.py`, and the host amendment draft.
   - Reconcile the twin commits 17d2cfd and ef0c80e.
   - Expect them to be trivially identical in content.
   - Verify with `git diff 17d2cfd ef0c80e` before merging.
2. **Phase 7a → main** (10ce3fe). Defender observability, controls, held-out results. It depends
   on the Phase 6 commits it already contains.
3. **Integrity I1 → main** (d80ade7). It depends on Phase 7a (adapter, controls).
4. **Integrity I2.** **Not ready**: fix L1–L7 first, then commit, review and merge.
5. **Studio.** Commit the prototype on its own branch, rebase it onto main after step 3, then
   add the integrity routes. Its §9 and integrity's §10 already coexist.

**Required regression gates at every step:**
- the full suite;
- the challenge hash equal to the pin;
- the golden traces;
- `schema_export --check`;
- the docs link check;
- `ctf-phantom validate --backend local`;
- the Docker integration tests where Docker is available.

**Branches seen on `origin` but not part of this plan:** `experiment_validation`,
`feat/provider-refusal-readiness`, `feat/qwen3-coder-qualification`, `fix/ci-ansi-output` and
`fix/ollama-null-content`. The merge commits on `main` show they were merged through PRs #1–#6.
The local `fix/ollama-null-content` is 1 commit ahead of its remote. That was not investigated
further [U].

---

## 16. Actual test results (2026-12-15, integrity worktree, I2 included)

| Command | Result |
|---|---|
| `env -u CTF_PHANTOM_OLLAMA_MODEL CTF_PHANTOM_HISTORICAL_RESULTS=… .venv/bin/pytest -q -rs -p no:cacheprovider` | **810 passed, 5 skipped**, 231.9 s |
| Skipped | 2 live Ollama (`CTF_PHANTOM_OLLAMA_MODEL` unset by design; no model calls); 2 `test_config` (scripted policy, not an experiment config); 1 recorded Phase 7a conversion (env var unset) |
| The same recorded-evidence conversion test, run explicitly with `CTF_PHANTOM_PHASE7A_V2=…` | **1 passed** (280 sessions, 0 mismatches, source unchanged) |
| `.venv/bin/ruff check .` | all checks passed |
| `.venv/bin/mypy` | no issues in 82 files |
| `python -m ctf_phantom.integrity.schema_export --check` | OK |
| `ctf-phantom validate --backend local` | all variants solvable; no indicator false positives (it wrote run records under the git-ignored `results/`) |
| Studio `pytest tests/studio` (Studio checkout, by subagent) | **55 passed** |
| Not run | Studio frontend Vitest and Playwright (they would write into the uncommitted tree); `validate --backend docker`; any paid or live model test |

The Docker-marked integration tests ran inside the full suite: Docker was available, and they
were not skipped. Passing tests do not cover L1–L7, because no test feeds identical traffic
through both collection paths.

---

## 17. Research traceability matrix

| Research objective | Required evidence | Current implementation | Validation status | Missing work | Priority |
|---|---|---|---|---|---|
| Detect autonomous agents | labelled agent and non-agent sessions under identical instrumentation; a predicting detector | schemas, evaluation, 2 abstaining baselines; I2 collector | software-tested only | agent cohort; parity fix; a candidate detector | P0/P1 |
| Differentiate traditional automation | scripted versus agent sessions, same instrumentation | 280 scripted sessions; taxonomy 1.1 | not evaluated; **confounded (L1, L2)** | parity; agent cohort | P0 |
| Differentiate AI-assisted humans | consented human cohorts with assistance condition | taxonomy profile; participant protocol document | none | ethics approval; study | P1 (later) |
| Measure false positives | human sessions | per-profile FPR code | none (no humans) | human cohort | P1 (later) |
| Measure detection uncertainty | many independent units | interval withholding | logic tested | unit-level / cluster methods (E1) | P1 |
| Evaluate selective mitigation | agent and human arms, exposure, completion, friction | `mitigation.py` records; Phase 8 design | proposed | everything empirical; stop reason in research records (M1) | P2 (after detection) |
| Preserve legitimate human completion | human completion under mitigation | none | none | human study | P2 |
| Preserve accessibility | accessibility measures | none | none | study design | P2 |
| Validate across challenges | ≥2 challenges | Phantom-001 only | none | second challenge (I6) | P2 |
| Validate across agent configurations | ≥2 qualified configurations | 1 configuration (failed Q5) | none | host or paid approval | P0 (blocker) |

---

## 18. Research maturity

| Stage | Maturity | Notes |
|---|---|---|
| I1 Integrity foundation | **Software-tested** | committed d80ade7 |
| I2 Controlled observation | **Implemented, software-tested** (uncommitted) | P0 parity defects |
| I3 Agent detection | **Proposed** | baselines abstain |
| I4 Selective mitigation | **Proposed** | records and design only |
| I5 Studio | **Implemented (prototype), software-tested** for native runs; integrity views **proposed** | uncommitted |
| I6 Cross-challenge | **Not started** | — |
| Phase 6 qualification | **Experimentally evaluated** (qwen3:8b, n=5) | not qualified |
| Phase 7a defender / controls | **Experimentally evaluated** within scripted controls | not agents or humans |

**How the phases map onto the stages.**
- Phase 6 gates I2–I3, because it supplies the agent cohort.
- Phase 7a supplies the scripted comparator and the adapter used by I1 and I2.

---

## 19. Prioritised roadmap

### P0: research and safety blockers

**P0-1 Instrumentation parity (fix L1–L7 before committing I2).**
- **Problem.** Collection paths differ on identical traffic.
- **Change.**
  - Generate scripted-control sessions through the **same runner and trace bridge** as agents.
    The runner already supports a scripted provider (`experiments/phantom_001_scripted_smoke.yaml`),
    so controls get lifecycle and flag instrumentation exactly like agents.
  - Timing origin: the first observed access record, for every cohort.
  - Make the HTTP-only timing features independent of lifecycle and flag events.
  - Emit a skew code instead of clamping.
  - Map a log-capture error to `access_log_unavailable`.
  - Make `flag_submission_count` missing when flags are not instrumented.
  - Extend `instrumentation_differences` to completeness, codes, event types, end-reason
    vocabulary and condition.
  - Add a metadata allow-list to `detector_view`.
- **Value.** Without this, any I3 result is an artefact.
- **Depends on.** Nothing.
- **Acceptance.** Identical HTTP traffic yields identical `DetectorView`s (minus ids) through every
  path. Manifest validation refuses mixed instrumentation profiles.
- **Tests.** The L1–L7 regression tests above.
- **Risk.** Re-running controls through the runner changes the dataset version; keep the Phase 7a
  conversion as a separate historical artefact.

**P0-2 Agent-cohort blocker.**
- **Problem.** No qualified agent exists.
- **Change.** The owner identifies a host meeting amendment criteria 1–3, commits the amendment,
  and runs qwen3-coder:30b qualification unchanged. Or the researcher approves a paid candidate.
  Separately, the owner decides whether an observation cohort may include non-qualifying agents
  under its own pre-registration (§12).
- **Value.** It unlocks every detection question.
- **Acceptance.** A Phase 6 decision recorded for the second configuration.
- **Risk.** Host confound (already documented).

### P1: core research capabilities

- **P1-1 Unit-level uncertainty (E1, E3).** Report per-unit aggregates and cluster-bootstrap
  intervals, with the number of units, and nested grouping keys.
  - Acceptance: a synthetic test with known clustering shows correct coverage behaviour.
- **P1-2 Pre-registered sequence and progression features** (§10), defined before any agent
  data is seen, with missing-data rules.
  - No thresholds.
  - Acceptance: each feature is deterministic, documented, missing-aware, and tested on synthetic
    and scripted data.
- **P1-3 Stop reason and failure class in `ResearchRecord` (M1)**, so that provider refusal,
  agent failure, environment failure and intervention are separable in analysis.
- **P1-4 Retire or quarantine variant-revealing `signal` features (A1)** from the
  detector-facing set.

### P2: supporting capabilities

- **P2-1 Studio:** commit the prototype, add the integrity routes behind its guards, add the
  evidence-status badge and the maturity panel, and fix search-before-redaction.
- **P2-2 Privacy hardening:** the L11–L13 gaps (key outside the tree, query-name redaction,
  token patterns, keyed line hashes).
- **P2-3 Second challenge** (I6 groundwork), only after an I3 result exists on Phantom-001.

### P3: polish and communication

- Studio density, the hard-coded host label, focusable planned items, the Challenge Atlas
  visual.

**The three highest-value next tasks:** P0-1, P0-2, then the experiment in §20.

---

## 20. Recommended next controlled experiment

**The experiment that is feasible now: the instrumentation-equivalence experiment.**
- **Research question.** Do scripted-control sessions and agent sessions collected through the
  same harness path produce `DetectorView`s that differ *only* in behavioural content?
- **Hypothesis.** After P0-1, for identical request sequences, the views are identical apart
  from ids. For real runs, completeness, codes, event-type vocabulary and timing origin have the
  same distribution across cohorts.
- **Unit.** Script configuration (8 scripts) and agent configuration (1 available: the existing
  qwen3:8b traces, read-only).
- **Telemetry.** I2 `phantom_001.observation` with the same timing mode for every cohort.
- **Conditions.** Baseline only (observation only).
- **Ground truth.** `scripted_control` and `controlled_assignment` labels.
- **Dependent variables.**
  - the distributions of `data_completeness`, missing codes, event types and end reasons;
  - the timing-origin offset;
  - per-feature missingness.
- **Independent variable.** Collection path (before versus after P0-1).
- **Confounders.** Backend (docker versus local), host clock, and the post-run teardown time.
- **Missing data.** Every gap is coded; nothing is imputed.
- **Statistics.** Descriptive only; no detection metric.
- **Privacy.** None; no human data.
- **Stopping rule.** One pass over the 8 scripts × baseline, on the docker backend.
- **Artefacts.**
  - an equivalence report;
  - a new scripted-control dataset version produced through the runner path;
  - regression tests.
- **Limitations.**
  - It establishes validity of the *instrument*, not detection.
  - It costs no model calls.

**The first experiment that touches the objective.** It is blocked on P0-2. It would compare a
qualified agent with the scripted controls on Phantom-001 baseline, under the instrumentation
equivalence just established.
- **Research question.** Do pre-registered progression and sequence features separate
  autonomous-agent sessions from scripted-automation sessions?
- **Requirements:**
  - **Unit:** agent configuration. At least two configurations are needed for any claim about
    "agents".
  - **Partitions:** assigned before evaluation.
  - **Uncertainty:** reported per unit (P1-1).
- **What it cannot show.** It says nothing about humans. Human false-positive rates require an
  ethics-approved, consented study under `participant-study-protocol.md`, which is a
  prerequisite and does not exist.

---

## 21. Explicit limitations of this review

- The Studio UI was not seen rendered. The frontend tests were not run.
- Python 3.12 symlink behaviour of `rglob` was not tested (Python 3.14 was).
- Docker image content ids were not re-hashed.
- AgentDojo A1–A12 and the Phase 6 runs were not re-executed (no model calls by design).
- The local `fix/ollama-null-content` +1 commit was not investigated.
- Findings L1–L13 come from an independent read-only audit; L1–L6 and L9 were re-checked in the
  code by the reviewer.

## 22. Recommendation

**Implement instrumentation parity (P0-1) next, before committing Stage I2.** Route scripted
controls through the same runner and trace bridge as agents, unify the timing origin, make the
completeness codes honest, and make the `DetectorView` an explicit allow-list.

**Why this is the most valuable step.** Detection research on CTF agents can only ever compare
cohorts, and today the cohorts are distinguishable by their instrument alone. Every later result
would be an artefact of the instrument: any detector, any false-positive rate, any mitigation
effect. It is also the only high-value step that needs no new hardware, no paid model, and no
human data.

The step after it, P0-2, is the real empirical bottleneck: a qualified agent configuration on an
adequate host. It needs an owner decision, not more code.
