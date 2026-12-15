# Telemetry Specification

**Schema 1.0**, 2026-12-10. Code: `ctf_phantom.integrity.observation`,
`ctf_phantom.integrity.sessions`, `ctf_phantom.integrity.redaction`. JSON Schemas:
[`datasets/schemas/`](../datasets/schemas/).

This specification defines what a challenge operator could legitimately observe, how it is
stored, and what must never be collected. It extends the Phase 7a defender schema 0.2
([phase-7a-defender-schema-0.2.md](research/phase-7a-defender-schema-0.2.md)), which stays
authoritative for the Phase 7a runs.

## 1. Two telemetry layers

| Layer | Contents | Feeds detectors? | Code |
|---|---|---|---|
| **Platform-observable** | session lifecycle, challenge access, HTTP request/response metadata, artifact access, flag submissions (outcome only), state transitions, operator interventions, environment errors, policy decisions | **yes**, through `DetectorView` only | `ObservableEvent`, `SessionArtifact` |
| **Research-only oracle** | ground-truth profile, cohort, agent model and framework, consent record reference, experiment configuration, internal agent traces | **never** | `ResearchRecord` (separate file) |

### Enforcement

- **No oracle fields on sessions.** `SessionArtifact` has no field for a profile, cohort, model or
  consent.
- **No oracle keys in metadata.** `ObservableEvent.metadata` refuses research-only keys
  (`ground_truth`, `cohort`, `agent_model`, `provider`, `population`, `label`, …).
- **One bridge, an allow-list.** `detector_view()` (detector view **2.0**) is the only bridge to
  detectors. It copies:
  - the challenge id;
  - the fully captured observation categories (for eligibility and abstention only);
  - events from the per-type field allow-list `DETECTOR_EVENT_FIELDS`, with `seq` renumbered and
    challenge-clock offsets only.

  It drops:
  - experiment ids, conditions, policy versions, provenance and wall-clock time;
  - data completeness, missing-observation codes, lifecycle events and `response_ms`.

  The authoritative list is in
  [integrity-i2-instrumentation-parity.md](research/integrity-i2-instrumentation-parity.md) §5. Each of
  these has leaked cell identity in earlier work (Phase 7a: dates and orderings).
- **One call site.** `run_detector()` accepts a `DetectorView` and nothing else.
- **Tests.** `tests/unit/test_integrity_separation.py` checks that:
  - the field sets are disjoint;
  - extra fields are refused;
  - no oracle value appears in any detector input or output;
  - the detection code does not import the oracle module.

## 2. Observable event (`ObservableEvent`)

| Field | Type | Notes |
|---|---|---|
| `schema_version` | `"1.0"` | other versions are refused |
| `event_id` | string | opaque; must not encode labels |
| `session_id` | `ses_<12–64 hex>` | pseudonymous (§5) |
| `challenge_id` | string | |
| `seq` | int ≥ 0 | order within the session |
| `timestamp` | UTC datetime or null | kept in the artifact; never given to detectors |
| `event_type` | enum | see below |
| `source` | enum | `challenge_gateway`, `challenge_application`, `flag_validator`, `platform`, `operator` |
| `metadata` | flat map of scalars or string lists | ≤ 64 keys, `snake_case`, checked by §4 |
| `provenance` | evidence reference or null | must be platform-observable |

**Event types:**
- `session_created`, `session_terminated`;
- `challenge_access`, `http_request` (one request and its response metadata);
- `artifact_access`, `flag_submission`;
- `challenge_state_transition`, `challenge_completed`;
- `experimental_intervention`, `environment_error`, `policy_decision`.

**Recommended `http_request` metadata:** `method`, `path` (no query string), `status`,
`query_keys` (names only), `auth_outcome`, `signal`, `signal_rule_id`.

**Recommended `flag_submission` metadata:** `flag_correct` (boolean), `submitted_flag` (always
`"[REDACTED]"`).

`events_from_defender_input()` maps a Phase 7a defender stream onto observable events without
loss of detector-relevant fields.

## 3. Session artifact (`SessionArtifact`)

| Field | Notes |
|---|---|
| `session_id`, `experiment_id`, `challenge_id`, `challenge_version` | |
| `started_at`, `ended_at` | optional; `ended_at ≥ started_at` |
| `observation_source`, `observation_mode` | `observation_only` (default) or `controlled_intervention` |
| `challenge_condition` | the deployed condition, which the operator knows; not a solver label; not shown to detectors |
| `policy_version` | the competition policy in force, if any |
| `completion_status` | `completed`, `incomplete`, `interrupted`, `invalid` |
| `data_completeness` | `complete`, `partial`, `missing` |
| `missing_observations` | **required** when data is partial or missing: `"<code>: <detail>"` with a controlled `MissingObservation` code. Not shown to detectors (detector view 2.0) |
| `coverage` | capture status per category (`access_log`, `flag_validator`, `session_lifecycle`): `captured`, `partial`, `not_captured`, `capture_failed`, `unsupported`. `complete` requires every category `captured`. Collector 1.0 artifacts have none and get a conservative derived coverage |
| `collection` | collection provenance: mechanism, environment backend, collector version, timing spec, timing mode. Research and diagnostics only |
| `events` | same session and challenge; unique ids; `seq` strictly ordered |
| `provenance` | platform-observable references only |
| `synthetic` | `true` for development fixtures |

**Missing data is never evidence.**
- Incomplete, interrupted or partial sessions are valid artifacts.
- Features over them are reported missing, with a reason, rather than imputed.
- No detector may treat incompleteness as suspicious.

## 4. Data minimisation and redaction

Applied at collection time by `redact_metadata()` and re-checked by schema validation.

| Class | Keys (pattern) | Rule |
|---|---|---|
| **Sensitive** | passwords, secrets, tokens, API keys, `authorization`, cookies, credentials, private keys, request/response bodies, payloads, submitted flags | stored only as `"[REDACTED]"` |
| **Prohibited** | keystrokes or key timing, screen, clipboard, fingerprints, IP or MAC addresses, e-mail, User-Agent, device ids, geolocation, real names, phone numbers, private messages, conversations, prompts, reasoning | never collected; refused even if redacted. Collecting one would need a documented research objective, a consent provision and a new schema version |
| **Flag-shaped values** | `PHANTOM{…}`, `FLAG{…}`, `CTF{…}` anywhere in a value | masked at collection; refused at validation |

**Not collected by default:**
- keystroke biometrics, screen recordings, clipboard contents;
- private conversations, personal files;
- browser or device fingerprints, persistent cross-platform identifiers;
- personal credentials;
- request bodies.

## 5. Pseudonymous identifiers

- **Session ids** match `ses_[0-9a-f]{12,64}`. They should be keyed hashes (as in the Phase 7a
  adapter), so they cannot be reversed to an account and cannot be linked across platforms.
- **Participant references** in oracle records are study pseudonyms (`p01`). Their mapping to
  real identities, if one exists, is held only under the study's data-handling plan and never in
  this repository.

## 6. Retention and deletion

Retention is declared per dataset in its manifest (`retention`: raw-data days, derived-data days,
deletion procedure; see [dataset-specification.md](dataset-specification.md)).
- **Empirical human data** must declare a finite raw-data retention period; the validator
  enforces this.
- **Raw experiment outputs** stay under the git-ignored `results/`. Raw human participant data
  is never committed.

## 7. Limits of current telemetry (Phantom-001)

Phantom-001's access log records method, path, status and duration. Its limits were established
in Phase 7a ([observability review](research/phase-7a-defender-observability.md)). It has:
- no session identity;
- no login principal;
- no User-Agent;
- no request bodies.

Adding session keys requires a new challenge version and re-pinning; it waits for the frozen
Phase 6 baseline ([session-observability design](research/phase-7a-session-observability-design.md)).

## 7a. Stage I2 collector

Stage I2 collects from these existing records **without changing the challenge**:

- the access log;
- flag-validator outcomes;
- lifecycle times.

The collector is `phantom_001.observation` **2.0** since 2026-12-15 (1.0 before). One
normalisation (`normalize_capture`) serves every collection path, and timing follows
`phantom_001.timing` 1.0 ([instrumentation parity](research/integrity-i2-instrumentation-parity.md)).
It adds:

- keyed pseudonymous session and experiment ids;
- lifecycle events;
- derived state transitions and artifact accesses, marked `derived`;
- flag outcomes without values;
- controlled missing-observation codes;
- three timing modes (`relative`, `coarse`, `order_only`);
- per-record provenance hashes.

Absolute times are omitted by default. Specification and limits:
[integrity-i2-controlled-observation.md](research/integrity-i2-controlled-observation.md).

## 8. Consent

Telemetry from human participants may be collected only under
[participant-study-protocol.md](research/participant-study-protocol.md): informed consent, the
right to withdraw, and the minimisation rules above. Synthetic and scripted sessions need no
consent and are labelled as such.
