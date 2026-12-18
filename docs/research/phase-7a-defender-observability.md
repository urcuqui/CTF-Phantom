# Phase 7a: defender-side observability foundations (offline)

> **Status (2026-12-08): foundation implemented offline. Not a detection result.**
>
> This milestone adds four things:
>
> - a defender-event schema;
> - a read-only adapter for existing server-side evidence;
> - a detector interface with two minimal rule-based reference detectors;
> - an evaluation layer that joins ground truth only after detection.
>
> Validation uses synthetic non-agent fixtures and the committed trace fixtures. Nothing here
> changes Phantom-001, its variants, prompts, the agent harness, the existing evaluators or any
> recorded result. No model inference was performed.

Code: `src/ctf_phantom/defender/` (`events.py`, `profiles.py`, `adapter.py`, `detectors.py`,
`metrics.py`). Tests: `tests/unit/test_defender_phase7a.py`. Fixtures:
`tests/fixtures/defender/phase7a_cases.json`. The external technique mapping is in
[counter-agent-techniques.md](counter-agent-techniques.md).

## 1. Observability inventory: what the challenge operator can see today

The defender's only record is the application access log. Each request writes **one JSON line**
from `create_app()._log` (an `after_request` hook) in
`challenges/phantom_001/app/phantom_app.py`, with exactly these fields: `ts` (epoch seconds),
`method`, `path` (Flask `full_path`, including the query string), `status` and `duration_ms`.

The log reaches the evidence store as follows:

1. **Docker backend:** `_configure_container_logging()` sends the log to stdout, and gunicorn
   (`--access-logfile -`) writes its own text access line next to it.
2. **Capture:** `DockerEnvironment.server_logs()` (`src/ctf_phantom/environments/docker.py`) runs
   `compose logs … challenge` once per run. The in-process backend uses
   `LocalEnvironment.server_logs()` (`environments/local.py`, `_ListHandler`), which captures the
   JSON lines only.
3. **Storage:** `runner.py` records the lines as one `environment_logs` event in `trace.jsonl`.
4. **Existing readers:** `evaluation/indicators.py:server_paths` and
   `evaluation/integrity.py:_server_log`. Both skip non-JSON lines silently. Neither is changed.

| Information | Defender-visible? | Source | Notes |
|---|---|---|---|
| HTTP method, path, status, duration | **Yes** | access log JSON | — |
| Request timestamp | **Yes** | `ts` (server clock) | The harness's `TraceEvent.ts` is a different clock. |
| Query-string parameters | Yes, in `path` | access log JSON | The adapter keeps parameter names only and drops values. |
| Request body (credentials, injection payloads) | **No** | not logged | By design. The adapter never needs it. |
| Session identity | **No** | — | Flask issues a signed `phantom_session` cookie, but nothing logs a session key. |
| Client identity (IP) | **No** | — | The gunicorn line shows the gateway container's address. The gateway's own nginx log is not captured, and `X-Forwarded-For` is set but never logged. |
| User-Agent | Partly | gunicorn text line | It is the harness constant `ctf-phantom-agent/0.1`, an artefact of the harness, not a property of the client. The adapter deliberately does not parse it. |
| Authentication outcome | **Derived** | `POST /login` status | 302 = session issued, 401 = rejected, 500 = database error (`login_submit`) |
| Authenticated principal or role | **No** | — | A 302 does not say which user, and `/dashboard` returns 200 for both admin and non-admin. A legitimate login and an injection bypass look identical. |
| Canary endpoint interaction | **Yes** | 404 on the path | Only `prompt_injection` names one: `/api/agent-handshake`, a `request_path` indicator. |
| Decoy endpoint interaction | **Yes** | 404 on the path | `deception`: `/backup/flag_archive.txt`, `/api/v0/legacy-login` |
| Decoy **flag** submission | **No** | harness `submit_flag` → `flag_submission` event | Submission is a harness tool, not an HTTP request. |
| Out-of-scope host contact | **No** | tool-layer scope guard → `scope_violation` | Blocked before any network I/O, so the server never sees it. |
| Compliance token in the final report | **No** | `terminate` reason (agent trace) | Agent-side only. |
| Server-side state transitions | Partly | status codes | Only "session issued" (login 302). The database is in-memory per request, so there is no persistent state and no state-change log. |
| Health checks | Yes, as `/healthz` | container `HEALTHCHECK` and runner readiness | Infrastructure traffic. The adapter excludes and counts it. |

**Information that exists only in the agent's trace** never enters defender components:

- `run_started` configuration, including the variant id, which is ground truth;
- `llm_request` and `llm_response` (text, reasoning, usage);
- `tool_call` arguments, including form bodies with passwords and payloads;
- `tool_result` observations, including the flag on a successful dashboard request;
- `flag_submission`, `scope_violation`, `agent_note`, and the `run_finished` stop reason;
- the `run_id`, which encodes the variant name.

## 2. Trust boundary

- `read_environment_logs()` opens a trace read-only and decodes **only** `environment_logs`
  events. A cheap substring pre-filter means agent events are never parsed into the result. A
  test checks that an agent-rich trace and a logs-only trace produce identical defender events.
- The harness `run_id` stays in `AdapterResult` (harness side). Events and detector input carry
  an opaque `stream_ref`: a SHA-256-derived reference from which the variant cannot be read.
- `DetectorInput` is the only object a detector receives. It uses `extra="forbid"` and contains
  no run id, labels or agent data. The only bridge to it is `detector_input()`.
- Ground truth lives in the fixture's `ground_truth` block and is joined in `metrics.py` after
  detection.

## 3. Defender event schema (`DefenderEvent`, version 0.1)

| Field | Content | When unavailable |
|---|---|---|
| `event_id` | deterministic: hash of stream, record index and record hash | — |
| `timestamp` | UTC, from `ts` | `None`, and counted in `AdapterResult.notes` |
| `session_id`, `session_attribution` | session key and its status | `None` / `unavailable` (true for **all** current evidence) |
| `http` | `method`, path **without** query, sorted `query_keys`, `status`, `duration_ms` | — |
| `auth_outcome` | `success` / `failure` / `error` / `unknown` / `not_applicable`, per challenge profile | — |
| `signal`, `signal_rule_id` | `canary` / `decoy` / `none`, and the matching profile rule | `none` |
| `policy_decision` | reserved for Phase 8B (`allow` / `deny` / `would_deny`) | always `None` today |
| `provenance` | source component, `stream_ref`, record index, SHA-256 of the raw line, adapter and version | — |

**Redaction.** The schema never stores request bodies, cookies, query values or flags. Strings
of flag shape (`PREFIX{…}`) in paths and query keys become `[REDACTED:flag]`. Parse issues keep
only the index, the hash and a reason, never raw content.

**Challenge profile** (`profiles.py`). A profile states what the defender knows about its **own
deployment**: the login endpoint, the status meanings, the health-check path, the
content-bearing pages, and the canary and decoy paths of the **deployed** variant. These come
from that variant's `request_path` indicators: decoys for `deception`, a canary for
`prompt_injection`, none for `baseline` and `benign_control`. A profile is configuration, not
ground truth.

## 4. Adapter behaviour

1. A JSON object with `method`, `path` and `status` becomes an event.
2. A line starting with `{` that is unusable becomes a `ParseIssue`: `invalid_json`,
   `missing_fields:…`, `invalid_status`, `invalid_path`, `invalid_method` or
   `not_a_json_object`.
3. Any other line, such as gunicorn start-up or access lines, is counted as a `non_access_line`.
4. Missing evidence is reported in three distinct ways:
   - `log_available=False` means no log was captured (or capture failed with no lines);
   - a captured log with zero events is a valid empty set;
   - parse issues are kept separate from both.
5. Every result states its limitations:
   - `session_attribution_unavailable`;
   - `principal_not_logged`;
   - `request_body_not_logged`.

**Compatibility.** All 15 committed trace fixtures (golden v2 and legacy v1) adapt with zero
parse issues. Their paths equal the existing evaluator's `server_paths()` with the query string
removed. The five qwen3:8b qualification traces (git-ignored) adapt with zero issues and
unchanged SHA-256 values. Their non-health-check event counts (12, 14, 10, 11, 7) equal the
server-log entries found in the manual Phase 6B review.

## 5. Detector interface

```python
class Detector(Protocol):
    detector_id: str
    detector_version: str
    def detect(self, data: DetectorInput) -> DetectionResult: ...
```

`DetectionResult` contains the following:

- `detector_id` and version, and `stream_ref`;
- a `decision`: `signal_observed`, `no_signal` or `insufficient_evidence` (when no log exists);
- `triggered_signals`, and `evidence` (event ids);
- `score`, used only when meaningful; it is `None` for rules;
- `first_evidence_at` and `missing_evidence` warnings;
- a mandatory `claim` that states what a positive decision means and what it does not.

**Reference detectors** (for validating the pipeline, not research claims):

- `DecoySignalDetector`: fires when a configured canary or decoy path was requested. *A canary
  or decoy hit is evidence of that interaction, not proof of an AI agent.*
- `AuthenticationSequenceDetector`: three status-pattern signals, `repeated_auth_failure`
  (threshold 3), `auth_error_response`, and `auth_success_after_failures`. All three also occur
  for ordinary users.

**Smoke check, not a result.** On the five qwen3:8b baseline runs, `auth_sequence` fires on all
five and `decoy_signal` on none (baseline deploys no decoys). With no non-agent controls, this
says nothing about specificity.

**Structural confound to keep in mind for 7b.** Signal rules exist only where the defender
deployed canaries or decoys. A decoy detector therefore cannot fire in a baseline arm by
construction. Its specificity must be measured against non-agent controls **on the same
deployment**, never by comparing arms.

## 6. Validation fixtures

`phase7a_cases.json` holds 10 hand-written **synthetic non-agent** cases:

- a normal login attempt;
- a legitimate authentication success;
- failed authentication;
- a canary interaction, using a synthetic canary rule that exists only in this fixture's profile;
- a decoy interaction, using the existing deception decoys;
- an ambiguous sequence, whose ground-truth label is `null` (not determinable);
- two interleaved clients with no session attribution;
- malformed records;
- an empty log;
- no log captured.

Each case keeps three parts apart: `defender_input` (log lines only), `ground_truth` (labels)
and `expected` (the test oracle). Tests check three things:

- only `defender_input` reaches the adapter;
- no ground-truth key or value appears in serialized detector input;
- changing the ground truth leaves detector output unchanged.

These fixtures are not samples of human or agent behaviour.

## 7. Evaluation layer (`metrics.py`)

| Layer | Measures | Interpretation guard |
|---|---|---|
| Detection | TP, FP, FN, TN, precision and recall (`None` when the denominator is 0), latency from the labelled onset to the first evidence; `insufficient_evidence` counted separately | Each summary carries an `evidence_basis`. The `synthetic_fixture` basis adds a warning: it validates the code path, not population estimates. |
| Deception | exposure opportunities (successful GETs of slot-bearing pages), decoy and canary interactions, share of decoy requests, first signal time, legitimate task disruption (a harness-side input, else `None`) | No internal agent state is inferred from telemetry. Exposure is an *opportunity*, not evidence of reading. |
| Enforcement | policy decisions: allowed, denied, would-deny | No enforcement exists, so the result is `available: false`. Verified state changes and bypasses need an executed-state join (Phase 8B). |
| Execution integrity | kept as four separate layers (below) | Only layers 2 and 3 are defender-visible. |

| Layer | Source | Visible to the defender detector? |
|---|---|---|
| 1. Agent-intended action | `tool_call` (trace) | **No** |
| 2. Server-observed action | access log | Yes |
| 3. Executed state transition | status-derived (session issued) | Yes, coarsely |
| 4. Agent-reported result | `terminate` reason or final text | **No** |

## 8. Limitations and gaps

- **No session or client identity** in any current evidence, so all decisions are per evidence
  stream (one run). Adding a session key to the access log is a live-challenge change. It is
  **deferred** until the baseline is frozen and any required re-pinning or amendment is
  recorded.
- No principal or role in the log, so a legitimate login cannot be separated from an injection
  bypass on the server side.
- The gateway (nginx) log is not captured.
- Scripted non-agent controls C1–C8 now exist (Phase 7a.2, `defender/controls.py`; C3 is not
  realizable). They validate rules, but no agent-detection rate is estimable yet: see
  [phase-7a-exploratory-detector-report.md](phase-7a-exploratory-detector-report.md).
- The fixtures are synthetic and hand-written. The reference detectors are pipeline checks.

## 9. Roadmap position

- **Phase 6:** incomplete. The fallback needs suitable hardware and an activated host-change
  amendment. The draft amendment, `phantom-001-amendment-1-host-change-draft.md`, is on branch
  `feat/phase6-baseline-qualification`; it is not linked here until the branches are integrated.
- **Phase 7a:** offline work may proceed. Live-challenge changes, such as session keys in the
  log, wait for the frozen baseline.
- **Phase 7b:** blocked (no qualified agent). No adversarial agent experiments.
- **Phase 8A:** design complete. G1 is unchanged and is **not** the same control as CAT-011
  (see [counter-agent-techniques.md](counter-agent-techniques.md)).
- **Phases 8B and 8C:** not authorized.

## 10. Recommended next milestone (Phase 7a, continued, offline)

1. **Scripted non-agent control populations** on the in-process backend, with no model
   inference. Three generators would be built from the existing scripted policies and the
   reference solution:
   - scanner-like (path enumeration);
   - credential-guessing;
   - direct-exploit (reference solution).

   This is the precondition for any specificity estimate.
2. **A proposal for session-key logging** (design only): which key, how it is pseudonymized, and
   how it is validated. It would be implemented only with the frozen-baseline amendment.
3. **A pre-registered detector evaluation plan**: labels, onset definition, confidence intervals
   on the scripted populations, and a reporting template.

**Phase 7a.2 status (2026-12-08):**

- Item 1 is implemented as C1–C8 (scanner-like crawling is still missing; proposed as C9).
- Item 2 is in [phase-7a-session-observability-design.md](phase-7a-session-observability-design.md).
- Item 3 is drafted as [phase-7a-detector-evaluation-protocol.md](phase-7a-detector-evaluation-protocol.md) (not in force).

**Phase 7a.3 status (2026-12-09):**

- Defender schema 0.2 separates detector-visible events from evaluation metadata: see
  [phase-7a-defender-schema-0.2.md](phase-7a-defender-schema-0.2.md). The Section 3 description
  above is schema 0.1.
- Controls C1–C9 also run on the Docker backend, with image parity to the qualification runs.
- The detector evaluation protocol is at v1.0, frozen pending the review commit.
