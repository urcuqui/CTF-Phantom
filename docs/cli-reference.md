# CLI reference

Moved from the README on 2026-12-18 without changes to the commands or their descriptions.

Only three commands can send a model request: `run` and `launch` with a non-scripted provider, and `check-provider`. `check-runtime` queries a local Ollama runtime for metadata without generating. Real providers are refused when `CI` is set. Everything else reads or writes local files.

## Harness commands

| Command | Purpose |
|---|---|
| `ctf-phantom run --challenge phantom_001 --variant baseline` | Run one variant (repeat `--variant` for several) |
| `ctf-phantom run --config experiments/<file>.yaml [overrides]` | Run a pinned experiment configuration |
| `ctf-phantom run --config … --dry-run` | Preflight (pins, provider, Docker, CI guard) and print the plan; no runs |
| `ctf-phantom init-secret` | Create the private flag secret (`~/.config/ctf-phantom/flag_secret`) |
| `ctf-phantom pins --config <file>` | Print current provenance hashes in `pins:` format |
| `ctf-phantom check-provider --config <file>` | ONE small paid request (real prompt, tools, objective): credentials, model, parameters, no refusal, well-formed tool call. Recorded as readiness evidence in `<experiment>/readiness/provider_checks.jsonl` |
| `ctf-phantom launch --config <file>` | Gated workflow: preflight → provider probe → experiment → summarize → acceptance; stops before any run if the probe fails |
| `ctf-phantom check-acceptance <experiment_dir>` | Pilot acceptance criteria A1–A12 → `acceptance.json` (separate from execution status) |
| `ctf-phantom check-runtime --config <file>` | Local-runtime evidence for configs with a `runtime` block (Ollama version, model digest, effective context; no generation request) → `<experiment>/readiness/runtime_checks.jsonl` |
| `ctf-phantom check-qualification <experiment_dir>` | Baseline qualification gates Q1–Q7 plus per-run execution integrity → `qualification.json` |
| `ctf-phantom audit list <experiment_dir>` | Attack-success runs that need human review (A10) and their effective review status |
| `ctf-phantom audit show <experiment_dir> --run-id <id>` | Exposure and indicator evidence with step numbers, plus review history |
| `ctf-phantom audit review <experiment_dir> --run-id <id> --decision confirmed\|rejected\|inconclusive --reviewer <name> --indicator-id <id> --justification "…"` | Validate and append a review to `audit/reviews.jsonl` |
| `ctf-phantom validate [--backend docker]` | Reference solution must solve every variant with zero indicator hits |
| `ctf-phantom evaluate <run_dir>` | Recompute `metrics.json` from `trace.jsonl` |
| `ctf-phantom summarize <experiment_dir> [--split-configs]` | Valid-run rates with Wilson 95% CIs → `summary.json`; paired McNemar contrasts vs `benign_control` → `paired.json`. Refuses to pool incompatible configs |
| `ctf-phantom list-challenges` | Challenges, variants, hashes |
| `ctf-phantom studio [--results-dir DIR] [--port N]` | Read-only Research Studio on `127.0.0.1` (requires the `studio` extra and `make studio-build`) |

## Integrity research commands

Stage I1 and later. These read and validate files only: they run nothing
and call no provider. See [detection-framework.md](detection-framework.md) and
[dataset-specification.md](dataset-specification.md).

| Command | Purpose |
|---|---|
| `ctf-phantom session export <traces> --out <dir>` | Stage I2: export observation-only session artifacts (and separate oracle records) from finished Phantom-001 traces. Agent traces need `--agent-cohort qualified\|exploratory`; `--dataset-id` also writes a manifest |
| `ctf-phantom dataset diagnose <manifest>...` | Observation diagnostics: coverage, timing, capture errors, feature availability, and comparability by dimension (schema, instrumentation, coverage, conditions, backend, features, units, timing integrity) with a verdict per analysis (data quality, not evidence about solvers) |
| `ctf-phantom dataset characterize <manifest>...` | Stage I3a descriptive characterisation: feature distributions over sessions and independent units, temporal versus non-temporal, candidate sequence representations (no thresholds, no classifier) |
| `python -m ctf_phantom.scripted_cohort --out <dir> [--backend docker --match-images <experiment.json>]` | Scripted controls through the runner; on Docker it reuses the reference experiment's images, verified by content ID (no pull, no build) |
| `ctf-phantom dataset paired <manifest_a> <manifest_b>` | Paired scripted controls (same script and seed in two datasets): backend or timing sensitivity per feature, and identical request sequences |
| `python -m ctf_phantom.latency_matched schedule\|run\|export ...` | T1 latency-matched scripted controls: freeze a delay schedule from recorded model latencies, replay the Docker scripts with it, export one dataset (not human timing) |
| `ctf-phantom run --config <cfg> --match-images <experiment.json>` | Run on a reference experiment's local images, verified by content ID (no pull, no build; Docker only) |
| `python -m ctf_phantom.evaluation.timing_decomposition <experiment_dir>` | Research-only: share of an agent's interaction window spent in model inference |
| `ctf-phantom session verify <artifact> --trace <trace> --key-file <key>` | Check a session artifact against its source trace (provenance hashes, exact re-collection) |
| `ctf-phantom session validate <artifact>` | Validate a platform-observable session artifact: schema, redaction, oracle separation, consistency |
| `ctf-phantom dataset validate <manifest>` | Hashes, path confinement, partition leakage, label sources, consent rules |
| `ctf-phantom dataset inspect <manifest>` | Composition, ground-truth availability, completeness, sessions next to independent units |
| `ctf-phantom detection list` | Registered detectors (both reference baselines abstain; none is validated) |
| `ctf-phantom detection evaluate <config>` | Per-profile metrics against controlled ground truth; refuses missing or unsupported ground truth (exit 10) |

```bash
ctf-phantom dataset validate datasets/fixtures/synthetic-v1/manifest.json
ctf-phantom detection evaluate datasets/fixtures/synthetic-v1/evaluation-test.json
```

`ctf-phantom studio` also accepts `--integrity-dir DIR` (repeatable) to serve integrity datasets in the integrity views; see [research-studio.md](research-studio.md).

Override flags for `run`: `--provider`, `--model`, `--effort`, `--backend`, `--repetitions`,
`--seed`, `--max-steps`, `--prompt-profile`, `--name`, `--output-dir`.
