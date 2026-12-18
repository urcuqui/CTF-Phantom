# Defender event schema 0.2 (Phase 7a.3)

Status: implemented offline, 2026-12-08 (`src/ctf_phantom/defender/`). Nothing here changes the
Phantom-001 application or what it logs.

Schema 0.1 ([phase-7a-defender-observability.md](phase-7a-defender-observability.md), Section 3)
put collection metadata inside every event. Phase 7a.2 found that two of those fields let a
detector tell populations apart without looking at behaviour:

- `provenance.record_index` counted gunicorn and healthcheck lines before each record, so it
  encoded the backend and how long the server had been running;
- absolute `timestamp`s encoded the collection date, and the populations were collected on
  different days.

Schema 0.2 removes both from detector input and moves all research metadata to a separate,
harness-side object.

## 1. Two models

| | `DefenderEvent` (detector-visible) | `EvaluationMetadata` (harness-side only) |
|---|---|---|
| Purpose | What a real challenge defender could observe about a request | What the research harness needs to analyse and audit |
| Content | `event_id` (keyed hash), `seq`, `t_offset_ms`, `http` (method, path, query keys, status, duration), `auth_outcome`, `signal`, `signal_rule_id`, `session_id` / `session_attribution`, `policy_decision` | Ground truth (source type, population, scenario, deployed variant, seed, interaction label); identity (run id, backend, challenge hash, image content ids); provenance (source reference, adapter id/version, per-event raw record index, record hash, absolute time, collection start, non-access line count, healthcheck count, parse issues, redactions) |
| Reaches detectors | yes, inside `DetectorInput` | **never** |
| Joined | n/a | after detection, by `stream_ref` |

`DetectorInput` has exactly these fields:
- `schema_version`;
- `stream_ref`;
- `log_available`;
- `events`;
- `limitations`;
- `parse_issue_count`.

`detector_input()` copies these from the adapter result by name, so any harness-side field
added to `AdapterResult` later is excluded by construction. Every model uses
`extra="forbid"`, so a smuggled field is a validation error, not a silent addition.

## 2. Ordering and timing normalization policy

| Quantity | 0.1 | 0.2 | Why |
|---|---|---|---|
| Order | raw line index | `seq`: position among **client access events** (after healthcheck exclusion) | backend noise cannot shift it |
| Time | absolute UTC | `t_offset_ms`: milliseconds since the stream's first timed client event, rounded to 1 µs | keeps sequence and latency analysis; removes the collection date |
| Server idle time before the first request | implicit in the timestamps | not represented | it depends on the harness (model load, Docker start-up), not on the client |
| `duration_ms` (server processing time) | kept | kept | observable by a real defender. Backend-dependent (gunicorn vs Werkzeug), so comparisons need backend parity |
| Absolute time | in the event | `RecordProvenance.timestamp` and `EvaluationMetadata.collected_at` | audit only |

Timing is **kept, not discarded**. It is still confounded between populations:
- scripted controls have no think time;
- agent pauses reflect model latency on the host.

The protocol therefore bans timing features from agent-vs-control comparisons unless a matched
pacing control exists ([protocol](phase-7a-detector-evaluation-protocol.md), Section 12).

## 3. Identifier and content hygiene

- **`stream_ref` and `event_id` are keyed hashes** (HMAC-SHA256, 64-bit prefix). The default
  key is random per process; an analysis may pass a fixed key for reproducible references.
  Under 0.1, `stream_ref = sha256("defender-stream:" + run_id)`, so anyone could confirm a
  guessed run id, and run ids encode the variant. The key prevents that.
- **Scrubbing:** harness identifiers are redacted from paths and query keys as
  `[REDACTED:id]`. They are the variant ids, scenario ids, source-type names and the stream's
  own run id; tokens shorter than 6 characters are excluded. **One token list is used for every
  stream**, so redaction cannot itself differ by population. The count is kept in
  `EvaluationMetadata.redactions`.
- **Flags and query values:** flag-shaped strings are redacted as `[REDACTED:flag]` and query
  values are dropped (unchanged from 0.1).
- **Unknown record keys** (for example a log line that also carries `variant` or `run_id`) are
  ignored.
- **Trace file names and directories** never enter the stream reference. The fallback label is
  a hash of the captured content.
- **Rule ids** are neutral indicator ids (since 7a.2), and the limitation strings are identical
  for every deployment.

What 0.2 does **not** hide, because a real defender also sees it:
- **Request paths and statuses.**
- **The number of requests**, so run length in requests stays visible.
- **The signal rule id**, which reveals the deployment when it fires, as it would to the
  defender who deployed it.

## 4. Compatibility with 0.1

- Historical traces are not rewritten. The adapter (version 0.2) reads the same raw
  `environment_logs` lines and produces 0.2 events.
- Serialized 0.1 events remain readable as `DefenderEventV01`. `migrate_stream_v01()` produces
  0.2 events plus `RecordProvenance` without modifying its input. 0.1 and 0.2 payloads are
  rejected by each other's model, so they cannot be mixed silently.
- **Detector equivalence.** The reference detectors moved to version 0.2 because their input
  type changed. Their decision logic and thresholds are unchanged. On the 75 streams of the
  Phase 7a.2 analysis (55 local controls, 5 historical qwen3:8b traces, 15 fixtures), 0.1
  (commit `1e0ba11`) and 0.2 produce **identical decisions and identical triggered signals**.
- `DetectionResult.first_evidence_at` (absolute time) became `first_evidence_offset_ms`.
  Detection latency is computed from an onset offset; the onset is a harness-side label,
  converted with `AdapterResult.stream_start`.

## 5. Tests

- `tests/unit/test_defender_leakage.py` (22 tests): the field allow-list, plus models that
  reject smuggled fields. Its invariance checks, each requiring byte-identical detector input:
  - local vs Docker-wrapped lines (different record indices and noise);
  - 300 idle healthchecks before the first request;
  - collection dates shifted by days or a year;
  - the same trace stored under differently named directories and files;
  - poisoned records carrying labels;
  - deployments without rules.

  It also covers:
  - redaction of identifiers in paths and query keys;
  - secret-bearing query parameters;
  - keyed stream references;
  - 0.1 migration;
  - historical evidence read-only.
- `tests/unit/test_defender_phase7a.py` and `tests/unit/test_defender_controls.py`, updated to
  0.2.
- `tests/integration/test_defender_docker_controls.py`: detector input and decisions match
  across backends for the same control cell. The only differences allowed are timing and
  `duration_ms`, which are measured, not normalized.
