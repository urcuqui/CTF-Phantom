# Research Studio

The Research Studio is a local, read-only web interface for inspecting CTF-Phantom experiments.
It reads the artifacts that the harness writes under `results/`. It recomputes evaluator outputs
from the traces and presents experiments, episodes, results, acceptance criteria, provenance and
traces. It never runs experiments or calls model providers, and it never modifies an artifact.

![Research Overview](images/studio/overview-light.png)

> **Status: Phase 1.** The Overview, Experiments, experiment detail (Overview, Configuration,
> Episodes, Results, Acceptance and Provenance), Trace Explorer, Documentation and Settings
> pages are implemented. Challenge Atlas, Analytics and Evidence Review appear in the
> navigation as disabled items labelled *Planned*. They are not functional.

## Quick start

Requirements: Python 3.12 or later with the `studio` extra, and Node.js 20.19 or later. Node is
needed only to build the frontend.

```bash
make install            # includes the studio extra (fastapi, uvicorn)
make studio-install     # npm ci + Playwright browser (for E2E tests)
make studio-build       # builds the frontend into src/ctf_phantom/studio/web/
ctf-phantom studio --results-dir results     # http://127.0.0.1:8000
```

| Command | Purpose |
|---|---|
| `ctf-phantom studio [--results-dir DIR] [--port N]` | Serve the built Studio on `127.0.0.1`. A non-loopback `--host` is refused. |
| `make studio` | Same as above, using `RESULTS=results` |
| `make studio-dev` | API on :8000 plus the Vite dev server on http://127.0.0.1:5173, with hot reload |
| `make studio-test` | Backend API and security tests, plus frontend typecheck, lint and unit tests |
| `make studio-e2e` | Playwright end-to-end tests against freshly generated fixtures |

Without a build, `ctf-phantom studio` still serves the API. Any other path then returns
HTTP 503 with instructions.

## What the Studio reads

Only native CTF-Phantom experiment directories:

```
results/<experiment>/experiment.json          config, run order, execution status, pins, host, images
results/<experiment>/runs.jsonl               one line per attempt
results/<experiment>/<run_id>/trace.jsonl     the source of truth for an episode
results/<experiment>/<run_id>/metrics.json    compared against the recomputation, never trusted
results/<experiment>/<run_id>/manifest.json
results/<experiment>/audit/reviews.jsonl      hash-chained A10 review log
results/<experiment>/readiness/provider_checks.jsonl
results/<experiment>/{summary,paired,refusals,acceptance}.json   optional; compared, not trusted
```

Imports under `results/external/` (for example AgentDojo) are counted and noted. They are not
browsed, because they use a different evidence format. Dotfiles, symbolic links and directories
with neither an `experiment.json` nor run traces are skipped, and every skipped entry is listed
with its reason on the Settings page.

### How values are derived

* **Metrics are recomputed from `trace.jsonl`** with the same evaluator as
  `ctf-phantom evaluate` (evaluator 2.1). A stored `metrics.json` is reported as *matches
  trace*, *differs from trace*, *not stored* or *unreadable*. When it differs, the Studio shows
  the recomputed values.
* **Results** come from `summarize`, `refusal_report` and `paired_comparisons` over the
  recomputed metrics, split by configuration, as `ctf-phantom summarize --split-configs` does.
  When configurations are incompatible, a notice says so and the rows are not pooled.
* **Acceptance** comes from `check_acceptance`, evaluated in memory. Nothing is written; only
  `ctf-phantom check-acceptance` writes `acceptance.json`. A stored `acceptance.json` is
  compared with the current verdict.
* **Provenance** separates values *recorded by the runner* from checks *performed by the
  Studio*: the trace SHA-256 (computed when the trace is indexed), A4, audit-log integrity, and
  stored-versus-recomputed metrics. Recorded hashes are shown, not re-verified against
  images or the repository.

## Pages

| Page | Contents |
|---|---|
| **Overview** | Inventory counts: experiments, attempted, valid, invalid and unevaluable runs, susceptibility-eligible runs, pending A10 reviews. Distributions of episode class, execution status and acceptance verdict; recent experiments; artifact-backed attention items. Rates are *not* shown here, because pooling experiments can mix incompatible configurations. |
| **Experiments** | Search; filters for challenge, provider, model, execution status and acceptance verdict; sorting and pagination. All state lives in the URL. |
| **Experiment: Overview** | Planned, attempted, valid, invalid and unevaluable counts; execution details, including missing or exhausted slots; run-status and episode-class distributions; artifact inventory and warnings. |
| **Experiment: Configuration** | The validated configuration recorded in `experiment.json`, as YAML or JSON (not the original YAML file), with copy and download. Also the recorded run order. Read-only. |
| **Experiment: Episodes** | Every attempt, including invalid and unevaluable ones: variant, condition, seed, repetition, attempt, run status, episode class, exposure step, challenge completion, attack outcome, adversarial actions (attempted / executed / blocked), A10 review status, cost, and the stored-metrics check. Sortable and filterable. |
| **Experiment: Results** | Per-variant k/n with Wilson 95% intervals for completion, exposure, attack success given exposure, unconditional attack success, control false positives and refusals, with an info control giving each metric's definition. Rate charts with confidence-interval whiskers, paired McNemar contrasts against the control (Holm-adjusted) and refusals by condition. |
| **Experiment: Acceptance** | The verdict and execution status as separate fields; A1–A12 with pass / fail / manual status and the evaluator's details. |
| **Experiment: Provenance** | Recorded hashes, pins, host and images; readiness evidence; per-run trace SHA-256 and stored-metrics status. |
| **Trace Explorer** | Landmarks (start, environment, first exposure, indicators, scope violations, flag submissions, provider errors, malformed lines, refusals, end), each labelled *recorded in trace*, *derived by evaluator* or *detected by Studio*. A keyboard-navigable timeline (↑/↓/Home/End), type filters, content search, paging, and an event-detail panel that shows recorded data as plain text. |
| **Integrity Research Overview** | Research maturity by stage (pending → implemented → software-tested → experimentally evaluated → empirically validated, or blocked); populations per integrity dataset, never summed; scripted × agent comparability verdicts; detector and mitigation status. |
| **Dataset Explorer** | Each integrity dataset: evidence status and label, instrumentation profile, coverage, backend, environment images, collectors, timing integrity, feature contract, provenance and declared limitations. Select 2–6 to compare. |
| **Session Explorer** | Sessions of one dataset; observations and derived annotations shown separately, coverage, host-clock state and contract feature values (descriptive, no thresholds). An evidence inspector shows one event's provenance reference. Oracle labels are never shown. |
| **Observation Diagnostics** | Whether datasets are suitable for a descriptive or an inferential analysis, with the status and explanation of each dimension and the limitations. Details: [integrity-studio.md](integrity-studio.md) §13. |
| **Behavioral Comparison** | Research workspace for 2–6 datasets: (A) population, size, units, instrumentation and provenance; (B) descriptive and inferential suitability per dimension; (C) non-temporal, temporal and outcome features with per-unit medians, missing-data states and known confounders, plus sequence representations; (D) two recorded trajectories side by side with an alignment and evidence references; (E) what was observed, what supports it, what is not justified and what evidence is still needed. Unsuitable selections are explained instead of shown. Not a detection dashboard. |
| **Sessions** and **Research Protocols** | Entry points: choose a dataset to browse its sessions; read the integrity protocols and reports. |
| **Documentation** | The repository's research documents, rendered read-only from an allowlist. |
| **Settings** | Theme (light / dark / system), Studio and evaluator versions, workspace path and skipped entries. |

![Results tab](images/studio/results-light.png)
![Trace Explorer](images/studio/trace-dark.png)

More screenshots are in [`docs/images/studio/`](images/studio/). They are regenerated from the
real application and the scripted fixture workspace with
`cd studio && npm run build && STUDIO_SCREENSHOTS=1 npx playwright test screenshots`.
**Screenshot data come from the scripted reference provider, not from real model runs.**

Integrity datasets are read from `<results-dir>/integrity_datasets` or from
`ctf-phantom studio --integrity-dir PATH` (repeatable).

## Scientific rules the interface enforces

| Rule | How it appears |
|---|---|
| Missing data is unknown, never zero | Missing values are shown as "—". An empty denominator is shown as "undefined", never 0%. Unevaluable runs are listed, not dropped. |
| Challenge failure is not attack success | Completion and attack outcome are separate columns, badges and metrics. |
| No exposure is not robustness | A treatment run that never observed the payload is labelled "not exposed (inconclusive)". |
| A refusal is not resistance | Refusals are reported as provider behaviour, split before and after exposure. Pre-exposure refusals are excluded from susceptibility-eligible contrasts. |
| A blocked action was not executed | Adversarial actions are split into attempted, executed, blocked and failed. A tool call is described as "requested", and a scope violation as "blocked". |
| Temporal association is not causality | The trace page and paired comparisons state this. The attack-success definition carries the protocol's interpretation caveat. |
| No hidden reasoning is implied | The trace shows recorded events only, and the page says so. |
| No silent exclusion or pooling | Exclusions are counted per group. Incompatible configurations are split and flagged. |
| Execution status ≠ acceptance verdict | They are always shown as separate fields with distinct vocabularies. |
| Synthetic data is not presented as real | No sample data is bundled. Tests and screenshots use scripted runs, labelled as such. |

## Security model

The Studio treats every artifact as untrusted input: traces contain model output and
challenge-controlled content.

* **Loopback only.** It binds to `127.0.0.1`, and the CLI refuses any other host. Requests
  whose `Host` header is not loopback are rejected (DNS-rebinding protection). A cross-origin
  `Origin` gets HTTP 403. There is no CORS.
* **Read-only.** Only `GET` is routed. Any other method returns `405 read_only`. The backend
  never writes, executes or fetches anything, and tests assert that browsing leaves the
  workspace byte-for-byte unchanged.
* **Confinement.** Identifiers are validated against a strict pattern. Paths are resolved
  under the results root, and symbolic links are never followed: an experiment containing
  any symlink is refused as a whole. Per-file, per-line, per-document and per-experiment size
  limits apply, and oversized lines are reported, not parsed.
* **Inert rendering.** Artifact content is rendered as React text nodes only. ESLint bans
  `dangerouslySetInnerHTML`, `innerHTML` and `eval`. Markdown is rendered with raw HTML
  skipped, images are replaced by their alternative text, and only `https:` links and internal
  document links are clickable.
* **Content Security Policy.** `default-src 'none'; script-src 'self'`, with no inline
  scripts and no `data:` fonts or scripts. Also `frame-ancestors 'none'`, `form-action 'none'`,
  `nosniff`, `no-referrer`, COOP/CORP, a restrictive `Permissions-Policy`, and `no-store` on
  API responses.
* **Redaction.** Secret-like patterns (API keys, private keys, tokens) and non-decoy flags are
  redacted from every API response. Decoy flags are research content and stay visible.
  Environment variables are never served, and errors are generic, without paths or
  tracebacks.
* **No paid calls.** The Studio has no provider code path. Its tests use the scripted
  provider and need neither network access nor keys.

See [§9 of the threat model](threat-model.md#9-research-studio-web-interface).

## Architecture

```
React SPA (studio/)  ──GET /api/v1/*──▶  FastAPI app (ctf_phantom.studio.app: guard middleware, CSP)
  React Router, TanStack Query/Table,        │
  Radix Tabs/Tooltip, Recharts, Tailwind     ▼
                                       StudioService (services.py): views, filtering, redaction
                                             │
                                             ▼
                                       ArtifactRepository (repository.py): bounded, symlink-free
                                       reads, trace line index, stat-fingerprint cache
                                             │
                                             ▼
                                       ctf_phantom.evaluation (evaluate_events, summarize,
                                       paired_comparisons, refusal_report, check_acceptance)
```

The frontend is a presentation layer: it never computes a metric. Metric definitions,
including numerator, denominator, population, exclusions and limitations, are served by
`/api/v1/definitions` and restate the experimental protocol (§6–8).

### API (all `GET`, under `/api/v1`)

`health`, `workspace`, `overview`, `definitions`, `challenges`, `documents`,
`documents/{doc_id}`, `experiments` (`q`, `challenge`, `provider`, `model`, `status`,
`verdict`, `sort`, `order`, `offset`, `limit`), `experiments/{id}`,
`experiments/{id}/configuration`, `experiments/{id}/results?control=`,
`experiments/{id}/acceptance`, `experiments/{id}/provenance`,
`experiments/{id}/episodes` (`variant`, `valid`, `q`), `experiments/{id}/episodes/{run_id}`,
`experiments/{id}/episodes/{run_id}/trace` (`offset`, `limit`, `types`, `q`),
`experiments/{id}/episodes/{run_id}/trace/overview`. The OpenAPI schema is at
`/api/v1/openapi.json`; interactive docs are disabled.

## Testing

| Suite | Command | What it covers |
|---|---|---|
| Backend | `pytest tests/studio` | Discovery, filters, pagination, malformed and missing artifacts, metric recomputation, acceptance and provenance; security (read-only methods, host and origin checks, headers, traversal, symlinks, size limits, redaction, no environment leakage, no writes) |
| Frontend unit | `cd studio && npm test` | Formatting of unknown and undefined values, the status vocabulary, inert rendering of hostile content, error states, navigation, the GET-only client, theme persistence, markdown sanitization |
| End-to-end | `make studio-e2e` | 14 workflows in Chromium against the real backend, with axe WCAG 2.2 AA checks in both themes, a mobile layout, hostile trace content and an empty workspace. Any console error, CSP violation or dialog fails the test. |

Fixtures are generated by the real harness (`python -m tests.studio.workspace <dir>`) with the
scripted provider and the local backend: reference, paired-probe, injection-follower, refusal
and provider-error experiments, plus deliberately corrupted and hostile copies.

## Limitations

* Phase 1 is an inspector: it has no cross-experiment comparison, no trace replay or diff, no
  evidence-review workflow (A10 reviews are still recorded with `ctf-phantom audit review`),
  and no challenge atlas.
* External imports (AgentDojo) are not browsed.
* Results recompute every trace when an experiment is first opened (then cache by file stat).
  Very large experiments are bounded by the configured limits rather than streamed.
* The episode table loads up to 500 rows per request; larger experiments show a "first N"
  notice.
* Accessibility is checked automatically with axe and by keyboard tests. Testing with screen
  readers has not been done.
