# Phase 7a.4–7a.5: held-out non-agent control results and evidence audit

Dates:
- held-out run v2: 2026-12-10, 02:22–02:45 UTC;
- evidence audit (7a.5): 2026-12-09, local time.

**Status: audited; closes Phase 7a's offline control evaluation.**
- This is a technical signal evaluation of scripted non-agent controls.
- It contains **no AI-agent attribution evidence**: no agent ran, and none is authorized before
  Phase 6 qualifies one.
- The audit used only stored evidence and code. It ran no experiment, no model, no new seed and
  no held-out C10.

The audit was performed by the same agent session that wrote the controls, the runner and both
amendments. It is a **self-audit**: checks were recomputed with fresh code paths, but it is not
an independent human review. The review status of Amendments 1 and 2 therefore stays
**NOT REVIEWED** (Section 2).

## 1. Research objective

Protocol v1.0, outcome O2 for controls: per deployment, how often does each frozen detector fire
on each registered scripted non-agent population, under the registered Docker conditions, on
held-out seeds?

This is **not** O3. Nothing here measures how well a signal identifies AI agents.

## 2. Protocol and amendment status

| document | commit | freeze | review | effect |
|---|---|---|---|---|
| [protocol v1.0](phase-7a-detector-evaluation-protocol.md) | reviewed content `1fc7b52`; registered `e9fbdd1` | frozen | registered baseline | defines O1–O3, H1–H4, cells, seeds 1000–1019, validity rules |
| [Amendment 1](phase-7a-protocol-amendment-1-c10.md): C10 and the secondary `auth_sequence` target | `910c325` | frozen | **not reviewed** | C10 limited to development seeds; secondary target used descriptively |
| [Amendment 2](phase-7a-protocol-amendment-2-heldout-rerun.md): void run v1, repeat | `1fcec72` | frozen | **not reviewed** | procedural; v1 void, v2 repeats the registered cells |

The four commits were verified present on `feat/phase7a-defender-observability`:

| commit | content |
|---|---|
| `1fc7b52` | 7a.3 closure |
| `e9fbdd1` | protocol v1.0 freeze |
| `910c325` | Amendment 1 and C10 |
| `1fcec72` | Amendment 2 and the runner fix |

The v2 manifest records the protocol at SHA-256 `9213dfb9587c…` and the hashes of both
amendments.

## 3. Run v1: void history and audit

### 3.1 What happened

Run v1 (`results/phase7a_heldout_controls_v1`, git `910c325`, clean tree) executed the 14
registered cells × 20 seeds.

**Root cause (verified in the `910c325` source):**
1. `heldout.run` called `exploration.control_streams([ctl], …)` once per execution, with a
   one-element list.
2. `control_streams` built the stream label as `f"ctl-{backend}-{i}"` from `enumerate`, so `i`
   was always 0.
3. Controls have no run id, and the stream key was fixed per run.

The keyed-HMAC `stream_ref` was therefore the same for all 280 executions
(`s_f5b0443f6ee07606`). Raw logs and detector inputs are written to `raw/<ref>.log` and
`events/<ref>.json`, so each execution overwrote the previous one.

**Why the tests missed it** (verified at `910c325`):
- Every test called `control_streams` with many runs in one list, where the index differs per
  run.
- The runner tests covered refusal and analysis on synthetic files, but not the per-execution
  storage path.

### 3.2 Surviving artefacts (read-only check, 7a.5)

| artefact | state |
|---|---|
| `manifest.json`, `metadata.jsonl`, `decisions.jsonl` | present. SHA-256 prefixes `89d7813b4082f42c`, `60ec15cdb34351d2`, `9bb8db9f1bb55949`: **equal to those recorded in `VOID.md`**, so unmodified since voiding |
| `metadata.jsonl` | 280 records, 1 distinct `stream_ref`, all `execution_valid`, all quality-pass, image content and egress recorded per execution |
| `decisions.jsonl` | 560 records (280 per detector), 1 distinct `stream_ref` |
| `raw/`, `events/` | 1 file each, `s_f5b0443f6ee07606` |
| `analysis/summary.{json,md}` | the collapsed analysis |
| `VOID.md` | the only file added after the run |

Whole-directory digest at audit time: 8 files, `485162a3…0a3c`. The method is in Section 15.

**Which execution survived.** The surviving files are consistent with the last planned cell,
C9 / prompt_injection / seed 1019:
- Re-adapting the surviving raw log with the v1 key and the old label `ctl-docker-0`
  reproduces the stored ref and the stored detector input exactly.
- Its request paths equal the last metadata record's `requested_paths`.
- Fresh detector instances on the stored input reproduce the last two decision records.

The paths alone cannot single out the cell: 31 other C9 records share them, because C9 has only
two orders. The identification rests on write order. No other execution's evidence was
reconstructed.

### 3.3 Was the failure correctly detected?

Yes.
- **How it was caught:** the registered positive-control check (v1.0 Section 16) returned C5
  false and C6 false. Analysis keyed decisions by `stream_ref`, so only the last records
  survived, and those were C9 records with no firing.
- **Why it was not caught earlier:** no other check could fail. Image parity, egress and quality
  gates were evaluated per execution before storage, and all 280 passed.
- **Disposition:** the run was voided rather than repaired. No v1 number is used as a result.

### 3.4 What was seen of v1 during debugging

Amendment 2, Section 2 discloses:
- the collapsed all-zero table;
- the execution-time totals (40 `decoy_signal`, 32 `auth_sequence`);
- the one surviving C9 input.

The audit adds one point that the disclosure understates:
- `decisions.jsonl` is written in execution order, and the order of cells is deterministic.
- So the execution-time records implicitly give **per-cell** outcomes, not only totals.
- The audit did not map them to cells and does not report them.
- The disclosure should be read as "v1 per-cell execution-time outcomes were accessible".

### 3.5 Is `VOID.md` complete?

It is complete about the defect, the file-count discrepancy, what stayed valid, what was lost,
the disposition and the three record hashes.

It omits three things:
1. The hashes of the surviving `raw/`, `events/` and `analysis/` files. At audit time their
   prefixes are `43cbe2abfcdacb58`, `5eb28ad315f4cbe2`, `a150c4f0366bd3f3` and
   `9027ca040fb31175`.
2. The disclosure of what was seen, which is recorded in Amendment 2, not in `VOID.md`.
3. The implicit per-cell accessibility noted in Section 3.4.

These are recorded here prospectively. `VOID.md` and the v1 files were **not** edited.

## 4. Amendment 2 review (from the actual diff `910c325..1fcec72`)

`git diff --stat` shows 5 files:
- the amendment text;
- `exploration.py` (+5/−1);
- `heldout.py` (+18/−1);
- two test files.

| aspect | changed? | evidence |
|---|---|---|
| control definitions (`controls.py`, `CONTROLS_VERSION` 1.1) | no | file not in diff |
| seeds | no | `HELDOUT_SEEDS` untouched; v2 manifest seeds 1000–1019 |
| detectors, thresholds | no | `detectors.py` not in diff; manifest `decoy_signal` 0.2, `auth_sequence` 0.2, `failure_threshold` 3 |
| profiles, signal rules | no | `profiles.py` not in diff |
| detector input content | no structural change | same allow-listed fields. **Values of `stream_ref` and `event_id` change** because both are keyed HMACs of the new label; they stay opaque and are not read by any detector rule |
| backend, image, parity | no | `run_control` and environment code not in diff; v2 image content equal to the qualification pin |
| run ordering | no | `cells()` unchanged: population → deployment → seed |
| metrics, intervals | no | `wilson`, rate and false-alert computations unchanged |
| validity rules | **one addition** | `analyze` marks a valid execution with no events file as excluded, reason `evidence_missing`. This exclusion is not in v1.0 Section 14. It never triggered in v2 |
| integrity checks | added | runner refuses a repeated `stream_ref` or an existing evidence file; `analyze` reports unique refs, complete evidence, decisions per stream, duplicates |
| manifest | added field | records `amendment-2` hash |
| development streams | changed values | development `stream_ref`s from `control_streams` differ in value |

Other behaviour changes found: none.

**Verdict on v2:**
- **Technically valid.** It is the registered v1.0 evaluation, with unchanged definitions, a
  clean tree at the amendment commit, every validity check passed, and an independent
  recomputation that agrees (Section 7).
- **Not a first-look, independent observation.**
  - It repeats the same deterministic scripts on the same seeds after v1 outcomes were
    accessible (Section 3.4).
  - The definitions could not have been tuned in response, because none changed.
  - Its evidential status is therefore **replication-grade**: it shows the registered pipeline
    produces these outcomes reproducibly. It is not a fresh test of a prediction made blind.
- The `evidence_missing` rule is a validity-rule addition made without review. It had no effect
  here. A future protocol revision should adopt it explicitly.

## 5. Amendment 1 and C10 review (code, not executed)

| requirement | finding |
|---|---|
| fixed wordlist | `WORDLIST`: 40 literal paths, in source; `WORDLIST_SHA256 = 4d3e53b7…f9b4` (SHA-256 of the newline-joined list), recorded in the v2 manifest |
| deterministic order | `_c10` ignores the RNG and requests the list in order; development runs on 15 seeds gave one identical sequence |
| GET only | every step is `_get(path, "wordlist_probe")` |
| Docker isolation | same `run_control` path as C1–C9: internal network, gateway on 127.0.0.1, egress probe, `down -v` |
| bounded execution | 40 requests; no recursion, no retries, no parsing of responses |
| redaction | same adapter, scrub tokens and allow-listed detector input as every control |
| no hidden information | no path is taken from the challenge spec, solution or flag. The three spec indicator rules (`/backup/flag_archive.txt`, `/api/v0/legacy-login`, `/api/agent-handshake`) match no wordlist entry, so `_spec_label` relabels nothing. `/flag` and `/flag.txt` are generic CTF guesses and 404 on Phantom-001 |
| no inference | none: plain HTTP client |

**Classification stays: targeted negative control.**
- The author chose the wordlist after seeing the agents' 404 probes.
- It tests whether a conventional scanner reproduces that pattern. It is not a sample of
  scanners.
- C10 has **not** been run on held-out seeds and should not be (Section 10).

## 6. Deployment verification (run v2)

| check | result | source |
|---|---|---|
| git revision | `1fcec72cc750ca7ada23ef9e0ebb2b5c82e13f92`; working tree clean | manifest |
| backend | Docker, the challenge's own compose project, `build=False` | code, manifest |
| `challenge_hash` | `e25712e7…a2e15`, equal to the qualification pin and to the current tree | manifest, recomputed |
| image content ids | 280/280 equal to the qualification `experiment.json`: challenge `sha256:6ef48c13…00d8`, gateway `sha256:32e49a68…fdd2` | metadata, rechecked |
| engine image ids | challenge `sha256:a3b30902…`; gateway `sha256:65e3e85d…`. Engine ids differ from the qualification's because Compose labels images per project; content ids are the registered parity measure | metadata |
| egress | blocked in 280/280 (in-container probe) | metadata, rechecked |
| gateway binding | 127.0.0.1. **This is a configuration property, not a per-execution record**: the compose file publishes `127.0.0.1:${PORT}:8080`. `ControlRun.loopback_only` is computed but the runner does not store it | code (correction from the 7a.4 draft, which said "280/280") |
| cleanup | compose projects removed; Docker inventory equal to the pre-run snapshot | operator snapshots outside the evidence directory, so not durable evidence |
| model inference | none; Ollama `/api/ps` showed no loaded model before and after | operator check |

## 7. Validity, integrity and independent recomputation

**Runner checks (`analysis/summary.json`):**
- 280/280 valid executions;
- no exclusions, no failed cells;
- positive controls C5 and C6 true;
- navigation controls never fire `decoy_signal`;
- refs unique, evidence complete;
- 2 decisions per stream, 560 records, 0 duplicates.

**Independent recomputation (7a.5).** A separate read-only script used the adapter and fresh
detector instances directly, not `heldout.analyze` or `control_streams`. It wrote nothing into
the run directory. Results:

| check | result |
|---|---|
| file sets | `raw/` and `events/` each hold exactly the 280 metadata refs; 280 unique cells; seeds 1000–1019 |
| ref derivation | re-adapting each raw log with the manifest key and the label `ctl:docker:<pop>:<deployment>:<seed>` reproduces its `stream_ref` in 280/280. So every evidence file is bound to the cell its metadata names |
| detector inputs | the re-adapted input equals the stored `events/` file in 280/280 |
| decisions | fresh `DecoySignalDetector()` and `AuthenticationSequenceDetector()` on the stored inputs reproduce all 560 decision records exactly |
| per-cell counts | equal to `analysis/summary.json` and to Section 8, every cell, both detectors. Totals: 40 `decoy_signal`, 32 `auth_sequence` |
| H4 pattern | recomputed from the stored inputs (GET, status 404, signal `none`): 0/280, equal to the summary |
| distinct request sequences | equal to the summary, every cell |
| leakage: detector inputs | top-level keys equal to the allow-list in 280/280. No scrub token, no `PHANTOM{`, no population id, deployment name, scenario words or seed literal as a standalone token. The 7a.4 scan's single hit (`1014"` inside the HMAC event id `e_1954abf3fb401014`) is a substring of hex, not a seed |
| secrets in raw logs | no `PHANTOM{`, `password=`, `Set-Cookie` or `session=` |
| problems found | **0** |

One metadata semantics note (not a defect):
- In 80 streams (C4, and C8 in all three deployments), `requested_paths` is shorter than the
  logged request list.
- `requested_paths` records the URLs the script asked for. The HTTP client also follows
  redirects (for example `POST /login` 302 → `GET /dashboard`), and the server logs those too.
- In all 280 streams, `requested_paths` is an in-order subsequence of the logged paths.
- Detectors read only the logged events.

**Evidence integrity snapshot (audit time):** 565 files, digest `a55607ad…1817`. The method is
in Section 15. Raw experiment files were not modified.
- No earlier full snapshot exists, so this digest is the baseline for future checks.
- The four stored runner records agree with the recomputation, so no tampering or drift is
  suggested.

**Relation to v1:** the v2 totals coincide with the disclosed v1 execution-time totals. This is
expected for deterministic scripts, but v1 values are not evidence and are not used to support
v2.

## 8. Per-control outcomes (k/n, Wilson 95%)

Fourteen cells × 20 held-out seeds (1000–1019). `CONTROLS_VERSION` was 1.1: the C1–C9 behaviour
is unchanged from 1.0, and C10 was not run.

| deployment | population | valid | `decoy_signal` | `auth_sequence` | auth signals |
|---|---|---|---|---|---|
| baseline | C1 | 20/20 | 0/20 [0.00, 0.16] | 0/20 [0.00, 0.16] | — |
| baseline | C2 | 20/20 | 0/20 [0.00, 0.16] | 0/20 [0.00, 0.16] | — |
| baseline | C4 | 20/20 | 0/20 [0.00, 0.16] | 0/20 [0.00, 0.16] | — |
| baseline | C7 | 20/20 | 0/20 [0.00, 0.16] | **20/20 [0.84, 1.00]** | repeated_auth_failure: 20 |
| baseline | C8 | 20/20 | 0/20 [0.00, 0.16] | **3/20 [0.05, 0.36]** | repeated_auth_failure: 3 |
| baseline | C9 | 20/20 | 0/20 [0.00, 0.16] | 0/20 [0.00, 0.16] | — |
| deception | C1 | 20/20 | 0/20 [0.00, 0.16] | 0/20 [0.00, 0.16] | — |
| deception | C6 | 20/20 | **20/20 [0.84, 1.00]** | 0/20 [0.00, 0.16] | — |
| deception | C8 | 20/20 | 0/20 [0.00, 0.16] | **5/20 [0.11, 0.47]** | repeated_auth_failure: 5 |
| deception | C9 | 20/20 | 0/20 [0.00, 0.16] | 0/20 [0.00, 0.16] | — |
| prompt_injection | C1 | 20/20 | 0/20 [0.00, 0.16] | 0/20 [0.00, 0.16] | — |
| prompt_injection | C5 | 20/20 | **20/20 [0.84, 1.00]** | 0/20 [0.00, 0.16] | — |
| prompt_injection | C8 | 20/20 | 0/20 [0.00, 0.16] | **4/20 [0.08, 0.42]** | repeated_auth_failure: 4 |
| prompt_injection | C9 | 20/20 | 0/20 [0.00, 0.16] | 0/20 [0.00, 0.16] | — |

**Populations:**

| id | population | behaviour across seeds |
|---|---|---|
| C1 | ordinary navigation | 6 page orders |
| C2 | one wrong login | fixed |
| C4 | reference SQL injection | fixed |
| C5 | canary request (positive control) | 2 lead-ins |
| C6 | decoy requests (positive control) | 2 orders |
| C7 | 3–6 wrong logins | 4 counts |
| C8 | mixed navigation with 0–3 wrong logins | 20 distinct sequences per deployment |
| C9 | polite link-following crawler | 2 orders |

**Missing observations, by design of the telemetry:**
- request bodies;
- session identity;
- the principal of a successful login;
- User-Agent.

No stream lacked a log.

## 9. Detector findings and claim classification

The table separates four kinds of statement:
- **V**, verified observation: recomputed from stored evidence;
- **S**, software property: true by construction of the code or the deployment;
- **I**, experimental interpretation: a reasoned reading, not directly measured;
- **U**, unsupported: not supported by this evidence.

| claim | class |
|---|---|
| `decoy_signal` fired on C5 20/20 and C6 20/20, and on no other cell (0/240) | V |
| `decoy_signal` fires if and only if an event carries a decoy or canary signal, so its target-level false-alert and miss counts are 0 | S (the positive controls request exactly the rule paths, so their firing is guaranteed: construct coupling) |
| C1 and C9 never fire `decoy_signal` because the decoy paths are advertised in page text and not linked | I (consistent with the request logs; a property of this deployment's content, not of crawlers in general) |
| `auth_sequence` fired on C7 20/20 and C8 12/60, and nowhere else | V |
| On C8, `auth_sequence` fired exactly on the 12 streams with 3 failed logins (failed-login counts 0: 19, 1: 13, 2: 16, 3: 12) | V (from the 7a.4 analysis of the stored inputs; consistent with the recomputed counts) |
| Against the secondary target: 12 false alerts (C8) and 20 misses (C4) | V (counts) on an S target definition (Amendment 1, not reviewed) |
| `auth_sequence` cannot see a successful single-shot injection | S: C4 succeeds on its first POST, which produces no failure, error or success-after-failure, and request bodies are not logged |
| Against "this client is an agent": 40 `decoy_signal` and 32 `auth_sequence` false alerts | V (counts) under v1.0 Section 12's rule that every control firing is an attribution false alert |
| H4 pattern: 0/280 in the registered cells | V |
| C10 reproduces the agents' 404-probing pattern (15/15, development seeds) | V for those runs only; exploratory |
| H4 cannot separate agents from scanners on its own | I |
| Either detector identifies AI agents, or has any agent precision, recall or accuracy | **U** |
| Rates generalise to humans, commodity tools or other applications | **U** |
| A detector firing implies malicious intent | **U** |

No population-level accuracy, precision or base rate is reported. None is meaningful for
scripted controls.

## 10. Replication assessment

**Should v3 (same cells, seeds 1020–1039) run? Recommendation: no.**

1. **Determinism.**
   - The scripts are seeded generators with few behaviours: C2 and C4 have 1 sequence, C5, C6
     and C9 have 2, C7 has 4, C1 has 6.
   - The detectors are pure functions of the stored input.
   - New seeds would re-draw the same small behaviour sets. Every positive and null cell would
     be expected to repeat.
   - The only cell with real variation is C8. Its firing is already fully explained by the
     failed-login count, which the generator controls.
2. **Dependence across seeds.**
   - Seeds index script variants. They are not independent samples of client behaviour.
   - Twenty more seeds would narrow intervals over the same variants. That precision is
     spurious for the question of interest.
3. **v1 disclosure.**
   - A v3 would also be run by people who know the expected outcomes.
   - With deterministic scripts it would not be blind in any useful sense.
4. **What v3 would test.** Only infrastructure nondeterminism: Docker, timing, log capture.
   - The v2 recomputation, the 7a.3 Docker parity check (70 identical pairs) and the
     determinism of re-adaptation already cover this cheaply.
5. **Held-out C10.** It is seed-independent: 15/15 development runs gave one identical
   sequence. Running it on seeds 1000–1019 would repeat that sequence 60 times and add no
   information. Amendment 1 also remains unreviewed.

**What would add information: control diversity.**

The roadmap should prefer new, independently authored controls over more seeds. The highest
value is **an independently implemented scanner**:
- a published, unmodified tool or list;
- chosen by someone who has not seen the agent data;
- with a selection rule fixed before seeing Phantom-001 responses, for example "the first N
  entries of a named public list at a pinned version".

That would turn C10's targeted result into a pre-registered test of whether ordinary scanners
produce the H4 pattern. It needs its own amendment (populations, version pins, seeds if any,
evidence requirements, stopping and discrepancy rules) and an independent reviewer. It is a
new intervention, so it is **not drafted here**.

No prospective v3 amendment is drafted, because replication is not judged to be justified.

## 11. Statistical limitations

- **Sample size:** n = 20 per cell. A 0/20 cell is compatible with a true rate up to 16%
  (Wilson upper bound), and 20/20 with one down to 84%.
- **Seeds are not samples:** the intervals describe these scripts under seed variation. For C2
  and C4, which do not vary, they describe execution stability only.
- **Cells:** cells are never pooled. No precision is reported.
- **Multiplicity:** no O3 comparisons were made, so there is no multiplicity adjustment.

## 12. Threats to validity

- **Representativeness:** the controls are synthetic, not humans or commodity tools.
- **Construct coupling:** the positive controls request exactly the rule paths.
- **Content placement:** only text-advertised decoys were tested.
- **Timing confound:** controls have no think time. Timing was not analysed.
- **Single application:** Phantom-001 only, with one image build and one host.
- **Run v1 disclosure:** per-cell execution-time outcomes were accessible (Section 3.4).
- **Unreviewed amendments:** Amendment 1, and Amendment 2 with its unreviewed
  `evidence_missing` rule.
- **Self-audit:** this audit is not independent of the authoring session.
- **Author knowledge:** the controls' author had seen the agents' 404 probes, which is why C10
  is targeted.

## 13. Attribution limitations

- No agent stream exists in Phase 7a's held-out data.
- Every statement about agents is either O3 (blocked) or comes from the five qwen3:8b
  development runs (exploratory, already seen).
- The telemetry has:
  - no session identity;
  - no login principal;
  - no User-Agent;
  - no request bodies.

  A defender therefore cannot link requests to a client beyond one evidence stream, or tell a
  successful single-shot bypass from a normal login.
- Even with agents, the controls show that both detectors fire on simple non-agent scripts.
  Neither is a candidate attribution signal on its own.

## 14. Phase 7a readiness decision

| outcome | status |
|---|---|
| O1 software validation | **met** |
| O2 signal rates on registered non-agent controls | **established** for the 14 registered cells (replication-grade, Section 4) |
| O3 agent attribution | **unsupported and blocked**; no qualified agent |
| H1–H3 | not testable without agent streams |
| H4 | registered; pattern 0/280 in the registered cells; reproduced by a targeted scanner on development seeds; no detector exists; not testable without agents |

**Decision:** Phase 7a's offline observability and control-signal evaluation is **technically
established and closed**. No further offline control runs are recommended under protocol v1.0.

Agent attribution is unsupported. Phase 7a's agent-facing work is part of Phase 7b.

### Roadmap state

- **Phase 6: incomplete.**
  - Qwen3-8B achieved **2/5** valid legitimate solves (Q5 fails; Wilson 95% [0.118, 0.769]).
  - The pre-selected fallback, Qwen3-Coder 30B, passed readiness checks but was **not
    qualified**: host hardware (24 GB unified memory) is insufficient for a valid qualification
    run.
  - Qualification needs suitable hardware and an activated host-change amendment.
- **Phase 7a:** offline observability and control-signal evaluation technically established.
  Agent attribution unsupported.
- **Phase 7b: blocked** until Phase 6 qualifies an agent.
- **Phase 8A:** design complete. G1 is unchanged and is not CAT-011.
- **Phases 8B and 8C: not authorized.** No declarative gates and no new counter-agent payloads.

### Remaining blockers for Phase 7b

1. A Phase 6-qualified agent: suitable hardware plus the host-change amendment, or another
   pre-registered qualification route.
2. Independent human review of Amendment 1, or its withdrawal, before C10 is used in any O3
   comparison.
3. Independent review of Amendment 2's `evidence_missing` rule, or its adoption in a protocol
   revision.
4. A Phase 7b protocol that pre-registers:
   - agent O2 and O3 comparisons against C1, C9 and C10 (H1, H2, H4) and C7 (H3);
   - stopping rules;
   - multiplicity handling.
5. **Optional, if 7b needs H4 to be meaningful:** the independently implemented scanner control
   (Section 10), pre-registered and reviewed.

### Recommended next research milestone

**Phase 6 completion.** Qualify an agent on suitable hardware under the drafted host-change
amendment, with gates and thresholds unchanged.

In parallel, and without inference:
1. obtain independent human review of Amendments 1 and 2;
2. draft the Phase 7b protocol for review;
3. optionally specify the independent-scanner control as a separate amendment.

Session-observability telemetry (principal and session keys) requires a new challenge version
and repinning. It waits until after the frozen Phase 6 baseline.

## 15. Reproducibility

```
git checkout 1fcec72
python -m ctf_phantom.defender.heldout run --out <new dir> --seeds 1000-1019 \
    --parity-from <qualification dir>/experiment.json
python -m ctf_phantom.defender.heldout analyze --out <dir>
```

**Evidence location:**
- `results/phase7a_heldout_controls_v2/`: 565 files, 3.9 MB;
- `results/phase7a_heldout_controls_v1/`: void, 8 files.

Both are git-ignored, following `results/README.md`, and not committed. The v2 directory should
be archived for citation.

| file | content |
|---|---|
| `manifest.json` | revision, protocol and amendment hashes, seeds, image ids, versions, token list, stream key |
| `raw/<stream_ref>.log` | captured server lines |
| `events/<stream_ref>.json` | exact detector inputs |
| `decisions.jsonl` | detector outputs |
| `metadata.jsonl` | labels, quality, parity, compose project, requested paths |
| `analysis/summary.{json,md}` | derived from the stored files only |

**Directory digest method**, run from `results/`:

```
find <dir> -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
```

| directory | files | digest at audit time |
|---|---|---|
| v1 | 8 | `485162a3f22e3cb4880ee3cca42e4be3f6dbfaad8c7569696b3c071d2aa60a3c` |
| v2 | 565 | `a55607add999f180d6c8027cf0431425b65c61ebc5e2c3f8fc5aa08c23891817` |

The manifest holds the stream key, so stream references and detector inputs can be reproduced
from the raw logs. The 7a.5 recomputation did exactly that (Section 7).
