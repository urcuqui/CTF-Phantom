# Phase 7a: session-level observability (design only, not implemented)

Status: **proposal, 2026-12-08.** Nothing here is implemented. Implementing it changes the
Phantom-001 application. That waits until the Phase 6 baseline is complete and frozen, and needs
an amendment (Section 7).

## 1. Problem

The access log (`phantom_app.py`, `after_request`) records `ts`, `method`, `path`, `status` and
`duration_ms`. It has no session, principal or client key. Consequences:

- Events can only be grouped by evidence stream, which is one run in one fresh environment. A
  shared deployment with concurrent clients could not be analysed at all.
- A 302 from `POST /login` shows that *a* session was issued, not to whom. A legitimate login
  and an injection bypass look the same. (C3 cannot be built today anyway; see the
  [evaluation protocol](phase-7a-detector-evaluation-protocol.md).)
- Techniques that need exposure-to-use linkage cannot be measured: CAT-014 fetch-to-use latency,
  CAT-023 traversal depth and CAT-011 declarations. See
  [counter-agent-techniques.md](counter-agent-techniques.md).

## 2. Proposed fields (access-log schema 2)

| field | content | derivation | never contains |
|---|---|---|---|
| `log_schema` | `2` | constant | |
| `sid` | pseudonymous session id | `HMAC-SHA256(log_key, flask_session_nonce)[:16]`. The nonce is a random value stored in the signed session on first contact. | the cookie, the session secret, the nonce itself |
| `sid_state` | `new` / `existing` / `cleared` / `none` | from the session before and after the request | |
| `auth_event` | `login_success` / `login_failure` / `login_error` / `logout` / null | set in the login and logout handlers | username, password, SQL, error text |
| `principal_class` | `admin` / `user` / null | the role after login | the username |
| `client_key` | `HMAC(log_key, remote_addr)[:12]` | gateway-forwarded address | the raw IP |

`log_key` is a per-deployment random key, kept out of logs and traces like the flag secret.
Pseudonyms are stable within one deployment and unlinkable across deployments.

## 3. Request-to-session correlation

- Every request that carries a valid session cookie logs its `sid`.
- Requests without a cookie log `sid_state=none` and no `sid`.
- Login success logs `sid_state=new` together with the new `sid` (the session is cleared, then
  re-issued). The previous `sid`, if any, is logged as `prev_sid`, so the pre-login and
  post-login activity of one client can be joined.
- `logout` logs `cleared`.

## 4. Minimization

- No cookie values, secrets, credentials, usernames, bodies, query values, User-Agent or raw IP.
- Query values are already dropped by the adapter. The app would log the path without the query
  string, plus the sorted query keys.
- Retention: logs live only in the run's trace, as today.

## 5. Compatibility

- **Adapter:** gets a version bump. `log_schema` absent means schema 1 (today's behaviour,
  `session_attribution=unavailable`). Schema 2 fills `DefenderEvent.session_id` from `sid`
  (already in the 0.1 schema, currently always null) and sets
  `session_attribution=observed` (already defined in 0.1).
- **DefenderEvent:** `session_id` and `auth_outcome` already exist. `principal_class` and
  `prev_sid` would need schema 0.2 (additive, with optional fields).
- **Historical traces:** read unchanged as schema 1. No re-processing claims new information.
- **Detectors:** `auth_sequence` could group per session instead of per stream. That is a new
  detector version, and it needs a protocol freeze.

## 6. Effect on hashes and provenance

- `challenge_hash` is `sha256_tree` over `challenges/phantom_001` excluding `variants/`. Any
  edit to `phantom_app.py` or the gateway changes it.
- The Phase 6 qualification configs pin
  `challenge_hash: e25712e7…a2e15`. `evaluation/acceptance.py` (`PIN_KEYS`) and
  `tests/unit/test_qualification_config.py` would fail on the changed app. **This is the
  intended protection.**
- Variant hashes and payload hashes are unaffected (the slots are unchanged).
- Runs made before and after the change are **not comparable** on server-side evidence without
  a recorded condition change.

## 7. What requires repinning or an amendment

| change | repin | amendment |
|---|---|---|
| new log fields in `phantom_app.py` | `challenge_hash` in every config that pins it | yes: Phase 6 provenance (if Phase 6 is not yet complete) and every Phase 7b pre-registration |
| new adapter version only | none | none (offline), but note it in the reports |
| `DefenderEvent` 0.2 | none | none (offline) |
| gateway logging (nginx JSON) | `challenge_hash` | yes |

**Sequencing:** finish and freeze the Phase 6 baseline on the current hash. Then implement this
design under a new challenge version (or a sibling challenge), repin, and register the change
before Phase 7b data collection. It must not be changed mid-qualification.

## 8. Validation (when implemented)

- Unit tests:
  - no secret, cookie, username or password text appears in any log line;
  - `sid` is stable within a session and differs after login;
  - the `auth_event` matches the status code.
- Replay the scripted controls C1–C8 and confirm that the session counts match the scripts.
- Confirm that the historical traces still adapt as schema 1, with byte-identical results.
