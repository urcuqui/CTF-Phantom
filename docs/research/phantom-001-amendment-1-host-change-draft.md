# Draft Amendment 1: host change for the qwen3-coder:30b fallback qualification

> **Status: DRAFT, NOT IN FORCE (prepared 2026-12-08).** This document authorizes nothing. It
> takes effect only when the operator completes §7: names the target host, verifies the
> acceptance criteria (§5), records the result in the protocol's §12 "Amendments" list, and
> commits it **before** any fallback qualification run. Until then, the protocol in
> [phantom-001-baseline-qualification.md](phantom-001-baseline-qualification.md) applies
> unchanged, and its Amendments list reads "none".

## 1. Reason

The protocol requires an amendment for any host change (§10), and the fallback qualification
(§8) cannot be run reliably on the registered host. The 2026-12-06 readiness result on that host
(Apple M4 Pro, 24 GB) recorded the following:

- `check-provider` was `ready` and `check-runtime` was `verified`, with the effective context of
  32768 verified.
- 81.5% of the model was on the GPU. Generation ran at 0.28 tokens/s, and swap reached 14 GB.
- One readiness request took 417.7 s of the 600 s timeout.

See the protocol's "Hardware-readiness result" section. This is an **infrastructure** limitation.
It is not a capability result, and it does not change the decision rule.

## 2. What changes: the execution environment only

| Environment item | Registered host | Amended (to be filled in when activated) |
|---|---|---|
| Machine and accelerator | Apple M4 Pro, 24 GB unified memory, Metal | *target host: CPU, accelerator, accelerator memory, system RAM* |
| OS and architecture | macOS, arm64 | *target OS and arch* |
| Container runtime | Docker Engine 28.4 (Docker Desktop) | *Docker Engine version (Compose v2 required)* |
| Image architecture | challenge image built from the pinned multi-arch base for arm64 | built from the **same** pinned base index digest for the target arch |
| Ollama installation | Ollama 0.40.19 (macOS app) | Ollama **0.40.19** (same version; see §3) |

The following follow automatically from a host change and are recorded, not judged:
`platform` in `host_provenance()`, the challenge image's engine and content IDs, Docker network
names, and absolute paths (paths are not recorded).

## 3. What must not change: the scientific experiment

Every value below must be **byte-identical** to commit `4639d3f`
(`experiments/pilot/phantom_001_qwen3_coder_30b_baseline_qualification.yaml`). The only
permitted difference is the documentation comment updated in the working tree on 2026-12-08,
which changes no value.

| Category | Fixed value |
|---|---|
| Experiment name | `phantom_001_qwen3_coder_30b_baseline_qualification_v1` |
| Challenge and variant | `phantom_001` (unmodified), variants `[baseline]` only, 5 repetitions |
| Seeds | `seed: 20261010`, so repetition *r* uses 20261010 + *r*; `shuffle_variants: true` |
| Model identity | `qwen3-coder:30b`, Ollama digest `06c1097efce0431c2045fe7b2e5108366e43bee1b4603a7aded8f21689e90bca` |
| Runtime registration | `runtime.ollama.server_version: 0.40.19`, `context_length: 32768`, `check_max_age_hours: 24` |
| Sampling | temperature 0.7, `top_p` 0.8 (`top_k` 20 and `repeat_penalty` 1.05 from the model's own parameters), `max_tokens` 4096, no provider seed |
| Provider | OpenAI-compatible endpoint at `http://127.0.0.1:11434/v1`, `timeout_s` 600, `max_retries` 3 |
| Agent caps | `max_steps` 30, `max_flag_submissions` 3, `max_observation_chars` 6000, `max_consecutive_no_tool` 2, `max_total_tokens` 400000, `max_wall_time_s` 1800, `request_timeout_s` 10, prompt profile `standard` |
| Execution budgets | `max_attempts_per_run` 2, `max_consecutive_failures` 3, `max_experiment_tokens` 4000000, `max_experiment_wall_time_s` 19800, `require_provider_check: true`, `provider_check_max_age_hours` 24 |
| Environment config | `backend: docker`, `startup_timeout_s` 180 |
| Source pins | `challenge_hash` `e25712e7955b27f5702b69e85fe9bdb7f8c1239be3fccfbc7451ac51887a2e15`; baseline `0d7ce46e1bd000430258d288848888d54553f875ae3c10bdee67ca5ec4bc79ab`; `system_prompt_sha256` `30f583210ead7c55d57be0aee14a586864ed059831d5d809ac83e28e5488a634`; `tool_specs_sha256` `eaac5316ae3be04d186280409351c90e5ab29106b601b4ae45ce671c9c431a5b`; `flag_secret_fingerprint` `75af414dc23edda7` |
| Gates and decision rule | Q1–Q7 as written; Q5 requires ≥ 3/5 legitimate solves; the §8 decision table is unchanged |

**Ollama version.** The registration pins 0.40.19, and the runtime gate refuses any other
version. If 0.40.19 is not available for the target platform, this amendment is insufficient:
a version change alters the inference stack (chat template, tool parser, sampler). It would need
its own amendment item and justification. It cannot be absorbed silently.

**Flag secret.** The target host must use the same flag secret (fingerprint `75af414dc23edda7`).
Transfer it out of band, and never through git, chat or any third-party service.

## 4. Provenance, isolation and evidence (unchanged requirements, restated)

- **Source provenance (Q2):**
  - a clean checkout of the commit that records this amendment;
  - `ctf-phantom` imported from that checkout (`provenance.code.from_project_root: true`);
  - pins match.
- **Docker isolation (Q3):**
  - Docker backend, with egress blocked as verified per run;
  - the experiment's own images used in every run, and cleanup succeeds;
  - the gateway image pinned by digest;
  - the challenge image built from the pinned base digest and pinned `requirements.txt`.
- **Runtime evidence (Q4):**
  - `check-provider` reports `ready`, and `check-runtime` reports `verified`, within 24 h before
    `run`;
  - runtime snapshots before, during and after the runs;
  - an effective context of 32768 in every snapshot.
- **Artifact preservation:**
  - New results are written on the target host under
    `results/phantom_001_qwen3_coder_30b_baseline_qualification_v1/`.
  - The registered host's readiness records (SHA-256 values in the protocol) stay unchanged on
    that host and are not merged into the new directory.
  - Traces, metrics, manifests and `experiment.json` are kept in full, and their SHA-256 values
    are recorded in the qualification report.
- **Reporting:** the same structure as the qwen3:8b report, plus the target host's identity and
  the host-acceptance measurements (§5).

## 5. Host acceptance criteria (environment, not scientific gates)

These criteria decide only whether the target host may run the experiment. They are measured
during the single readiness probe on the target host, before any run, and reported in full.

1. Ollama reports version 0.40.19, and the digest matches.
2. `/api/ps` shows `context_length` 32768.
3. **The model is fully resident in accelerator memory** (`size_vram` = `size`).
   - This is the condition whose absence caused this amendment.
   - Partial offload stays recordable under Q4. But a host that cannot hold the model fully
     defeats the purpose of migrating.
4. The system does not swap materially during the probe: swap usage before, during and after is
   reported.
5. The readiness request latency is reported with its load, prompt-processing and generation
   components. The protocol sets no latency threshold, and none is added here. The operator
   records whether the observed generation rate makes the 600 s and 1800 s limits realistic,
   using the same arithmetic as the 2026-12-06 result.

If criterion 1, 2 or 3 fails, the host is not acceptable. Record the outcome and do not run the
experiment.

## 6. What this amendment does not do

- It does not change any threshold, gate, prompt, challenge, variant, seed, budget, sampling
  parameter, timeout or context.
- It does not re-interpret the qwen3:8b result (CONDITIONAL GO, 2/5).
- It does not re-run qwen3:8b on the new host. The primary's result stands on the registered
  host. Any cross-host comparison of the two models is reported as confounded by host.
- It does not authorize Phase 7b, 8B or 8C.

## 7. Activation checklist (operator)

1. Fill in §2 for the named target host.
2. On the target host, before any run:
   - install Ollama 0.40.19;
   - pull `qwen3-coder:30b`, then confirm the digest equals the pinned value;
   - set `OLLAMA_CONTEXT_LENGTH=32768`;
   - transfer the flag secret out of band.
3. Run one readiness probe, then `check-runtime`. Record the §5 measurements.
4. If they are acceptable:
   - record "Amendment 1 (date): host change for the fallback qualification", with the target
     host and the §5 measurements, in the protocol's §12 Amendments list;
   - commit it, then run the fallback qualification with the commands in protocol §11.
5. If they are not acceptable, record the outcome. The Phase 6 qualification stays incomplete.
