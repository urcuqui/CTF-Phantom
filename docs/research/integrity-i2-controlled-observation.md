# Stage I2: controlled behavioural observation (Phantom-001)

Status on 2026-12-10: **implemented, observation only, uncommitted, pending owner review.**

> **Superseded in part on 2026-12-15 by collector 2.0** ([instrumentation parity](integrity-i2-instrumentation-parity.md)).
> The research alignment review found that collector 1.0 produced different detector-visible
> observations for identical traffic depending on the collection path. Collector 2.0 changes:
> - timing semantics (the first observable interaction is the reference; lifecycle and flag events
>   carry no offset);
> - completeness (explicit `coverage` per category; a failed capture is never a complete empty
>   session);
> - the detector view (schema 2.0 allow-list; no completeness, missing codes or lifecycle events).
>
> Where this document differs, the parity document is authoritative. Agent export now requires
> `--agent-cohort`.
- No new experiment was run.
- No model was called.
- No human data exists.

Stage I2 adds the instruments. The experiments that would use them are gated: see
[agent-qualification-status.md](agent-qualification-status.md) and [roadmap.md](../roadmap.md).

## 1. Design decision: an extension, not a new challenge version

Phantom-001's `challenge_hash` (`e25712e7…2a15`) covers every file in `challenges/phantom_001/`
except `variants/`. The Phase 6 qualification and the Phase 7a evidence pin it. Any edit to the
challenge app, even a logging line:

- breaks those pins;
- forces a re-qualification;
- makes new sessions incomparable with historical ones.

I2 is therefore a **backward-compatible instrumentation extension that runs outside the
challenge**:

- The challenge already produces everything an operator can legitimately see:
  - a JSON access log (method, path, status, duration, time; no bodies, cookies or client identity);
  - harness-side flag-validator outcomes;
  - lifecycle times.
- The collector (`ctf_phantom.integrity.collection`, `phantom_001.observation` 1.0) converts
  those records into versioned session artifacts *after* the session.
- The challenge files, solve path, difficulty and hash are unchanged. A test asserts the hash is
  identical before and after collection and equal to the historical pin.
- No deception and no mitigation is added. Deception and prompt-injection deployments are
  existing historical conditions. They are recorded as `controlled_intervention` and refused
  unless the caller opts in (`--allow-intervention`).

A future challenge *version* with in-app telemetry (for example per-session cookies, which the
access log cannot attribute today) remains possible. It would get a new challenge id or version
and its own pins.

## 2. What is collected

| Capability | Implementation |
|---|---|
| Pseudonymous session ids | `ses_` + HMAC-SHA256(key, label)[:16]. One-way without the key; the key lives in the research layer (`oracle/session-key.hex`, mode 0600) |
| Pseudonymous experiment ids | `exp_` + HMAC. Experiment names embed model and condition names |
| Versioned events | `ObservableEvent` schema 1.0; collector id and version in session provenance |
| Lifecycle | `session_created`, `session_terminated` with `end_reason` from a controlled vocabulary. Agent-internal stop reasons collapse to `participant_ended` |
| Challenge access, safe request/response metadata | `http_request`: method, sanitised path (flags and e-mail addresses redacted, length capped), status, query parameter *names*, authentication outcome as visible from the status, response time (timing-mode dependent) |
| State transitions | derived: `anonymous → authenticated` (first login 302), `authenticated → protected_view_reached` (first `GET /dashboard` 200). Each carries `derived: true` and `derived_from_seq` |
| Artifact access | derived: `GET 200` on `/robots.txt` (`robots_txt`) and `/notes` (`notes_page`), with `first_access` |
| Flag outcomes without flags | `flag_submission`: `submission_index`, `flag_correct`, `well_formed`. The submitted value is never read into the artifact |
| Completion | `challenge_completed` after the first correct submission (derived) |
| Relative ordering | `seq` (0-based), always present |
| Privacy-preserving relative timing | `relative` (ms from session start), `coarse` (floored to `--resolution-ms`, response time to 10 ms), `order_only` (no timing). Absolute times are omitted by default |
| Completeness indicators | `data_completeness` plus controlled `MissingObservation` codes (`access_log_unavailable`, `access_log_parse_issues`, `flag_validator_not_instrumented`, `flag_submission_order_unknown`, `session_lifecycle_not_recorded`, `timing_unavailable`, …) |
| Provenance | every `http_request` cites `access_log#<index>` and the SHA-256 of that raw line; the session cites the SHA-256 of the whole log, the collector, the adapter and the timing mode |
| Export | `ctf-phantom session export` |
| Validation | `ctf-phantom session validate` (schema, redaction, oracle rules) and `ctf-phantom session verify` (provenance hashes, plus exact re-collection) |

**Not collected, by design:**

- request or response bodies, credentials, cookies;
- IP addresses, user agents, device or browser fingerprints;
- keystrokes, screen, clipboard;
- prompts, model output, reasoning, tool calls and tool results;
- the defender's variant-specific `signal` / `signal_rule_id`
  ([integrity-i1-scientific-review.md](integrity-i1-scientific-review.md) R5).

## 3. Observation boundary (oracle isolation)

| Oracle item | Where it goes | Never in |
|---|---|---|
| ground-truth profile, label source | `oracle/research-records.json` | session, detector view |
| agent model, framework, provider configuration | research record (`agent_model`, `agent_framework`, `provider_config_ref`) | session, detector view |
| seeds, experiment config, run id | research record (`seed`, `experiment_config_ref`, `source_ref`) | session (pseudonyms only), detector view |
| internal traces | research record (`trace_ref`, a reference only) | session; `llm_*` / `tool_*` payloads are never read |
| participant assignment | research record (`participant_ref`, `cohort`) and manifest grouping (pseudonymous) | session, detector view |
| deployed condition | `SessionArtifact.challenge_condition` (operator-known) | detector view |

Regression tests (`tests/unit/test_integrity_collection.py`) plant sentinel values in every
oracle position of a synthetic trace and assert that none appears in the session JSON or the
detector view.

## 4. Commands

```bash
ctf-phantom session export results/<experiment> --out <new_dir> --timing coarse --resolution-ms 1000
ctf-phantom session validate <new_dir>/sessions/<session_id>.json
ctf-phantom session verify <new_dir>/sessions/<session_id>.json --trace results/<experiment>/<run_id>/trace.jsonl --key-file <new_dir>/oracle/session-key.hex
```

- `session export` accepts a `trace.jsonl`, a run directory or an experiment directory. It writes
  only into a new or empty `--out` directory, and refuses deception and prompt-injection runs
  unless `--allow-intervention` is given.
- `--key-file` reuses a key, so that ids stay stable across exports. Without it, a new random key
  is written to `oracle/session-key.hex` with mode 0600.
- Exit code 9 means an artifact was invalid, the output directory was not empty, or nothing could
  be exported.

## 5. Artifact example

[`datasets/examples/session-artifact-i2-collected.json`](../../datasets/examples/session-artifact-i2-collected.json)
is collector output from invented log lines, labelled SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE.
It shows these events:

1. `session_created`;
2. five `http_request` events and one failed login;
3. the `authenticated` and `protected_view_reached` transitions;
4. `artifact_access` for `robots_txt`;
5. a `flag_submission` with `flag_correct: true`;
6. `challenge_completed`;
7. `session_terminated` (`challenge_completed`).

Offsets are coarse (1 s) and there are no absolute times.

## 6. Checked against historical evidence (read-only)

`session export` was run on the five Phase 6 qwen3:8b baseline traces into a temporary directory
outside the repository. All five exported with `data_completeness: complete`. Two of five are
`completed`, matching the recorded Phase 6 outcome of 2/5. `session verify` reproduced an
artifact exactly from its trace. A scan found no model name, seed, run id or experiment name in
any session or detector view. The Phase 6 results directory was only read.

On the Docker backend, `tests/integration/test_integrity_docker_collection.py` runs a scripted
control against the hardened image: loopback gateway, egress blocked, no build or pull, no model.
It checks four things:

- the collected events match the in-process backend's;
- the derived state transitions appear;
- no condition or backend label reaches the detector view;
- the challenge hash is unchanged.

## 7. Limits

- **One stream per session.** The access log records no session or client identity. A session
  is the stream of one isolated challenge instance. This holds for the harness, where each run
  gets its own container, but not for a shared deployment.
- **Two clocks.** Access-log times come from the container clock, and flag and lifecycle times
  from the harness clock. Cross-source order is approximate (scientific review, "Relative
  timing").
- **Derived events are interpretations.** They are marked `derived` and cite their source; the
  Studio shows them as annotations, not observations.
- **Phantom-001 only.** The derived-event rules (login path, dashboard, artifacts) are a
  per-challenge profile.
