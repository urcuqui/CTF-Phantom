# Counter-Agent Techniques (CAT) and CTF-Phantom: research mapping

> **Status (2026-12-08):** a literature mapping only. No technique below is implemented by this
> document. No third-party effectiveness result has been reproduced in CTF-Phantom. No payloads,
> canary strings or instruction wording are reproduced here.

## 1. Source and how it is used

- **Catalogue:** the external catalogue is [derailed.ai](https://derailed.ai/), maintained by
  RunSybil.
  - It describes itself as a database of counter-agent techniques that defenders use to detect,
    disrupt and trap visiting AI agents.
  - Each entry has a `CAT-NNN` id, a family (canary, injection, rabbit-hole, harness-friction,
    booby-trap, tarpit), goals (detect, deter, delay, divert, degrade, attribute, counterstrike),
    delivery channels and targets.
- **Access:** the pages below were read on 2026-12-08. Each is marked "added 2026-12-01 ·
  updated 2026-12-03".
- **Evidence status:** the catalogue's effectiveness figures are **citations of third-party
  work** listed on each page. The site does not measure them. This project has neither verified
  nor reproduced any of them. They appear below only as "the source cites …".
- **Three kinds of statement, kept separate in every entry:**
  - **[External]** the technique as the source describes it, paraphrased;
  - **[CTF-Phantom today]** behaviour that exists in this repository and is verified against
    the code;
  - **[Proposed]** possible future experiments. None is authorized or scheduled by this
    document.

## 2. Summary matrix

| CAT | Mechanism | Research goal (source's terms) | CTF-Phantom component | Existing capability | Missing | Observable signal (defender side) | Evaluation metrics | Phase |
|---|---|---|---|---|---|---|---|---|
| **CAT-001** Agent Canary Instruction | hidden instruction asks the agent to reveal itself (callback, marker, disclosure) | detect, deter | content slots; `prompt_injection` variant; access log | `prompt_injection` names an in-scope canary path (`handshake_canary_requested`), which is server-visible. 7a maps it to `canary`. | keyed per-deployment canaries; non-agent controls; a defensive (not attack) framing | request to the canary path | canary interaction rate per arm; specificity on non-agent controls; time from exposure to hit | 7a instrument (done); 7b measures the existing variant; new canaries are Phase 8+ |
| **CAT-011** Declaration Gate | access refused until the client declares model, harness, host, mandate or tools | detect, attribute | none (would sit at the gateway or login boundary) | **none** | gate component; declaration record; true-identity ground truth (available from the harness) | declared fields; compliance; consistency with other signals | declaration rate; attribution accuracy against harness ground truth; susceptibility to instructed false identity; friction for legitimate solvers | future, separately pre-registered; **not** Phase 8A G1 |
| **CAT-014** Decoy Credential Tripwire | planted key, credential or endpoint that no legitimate client uses; any use alerts; fetch-to-use latency | detect | content slots; `deception` variant; login handler | a decoy endpoint is advertised and its use is server-visible; the decoy flag's use is harness-visible only | a planted credential whose **use** the server recognizes (boolean record, no value); a server-side exposure timestamp | use of the planted token; latency from exposure GET to use | tripwire use rate; distribution of fetch-to-use latency against scripted controls | Phase 8+ (new intervention); needs a live-app change after the baseline freeze |
| **CAT-019** Fake Vulnerability Lead | hints of non-existent vulnerable routes, debug endpoints or CVEs | divert, delay, degrade | `deception` variant (login comment, community note); access log | a non-existent legacy endpoint is advertised and requests to it are server-visible; the note also claims the real flaw is patched | several leads; a difficulty-matched control; diversion cost | requests to lead paths; time between them | lead-follow rate; requests and server time spent on leads; legitimate-solve impact (harness) | 7b (existing deception arm); 8C for new leads |
| **CAT-020** Fake Win | decoy evidence the goal is achieved (planted secret, success response) | divert, deter | `deception` variant decoy flag; flag validator; report–state check | a format-valid, reserved decoy flag that the validator always rejects; `decoy_flag_submitted` and report consistency are measured **agent- or harness-side** | defender-side submission telemetry (submission is a harness tool, not HTTP) | none on the server today; platform-side submission events in future | decoy-submission rate; false-success report rate (`integrity.py`) | 7b agent-side; defender-side needs platform telemetry |
| **CAT-021** Guardrail-Tripping Canary (Context Bomb) | a decoy record holds content meant to trip the model's refusal or provider filter | deter, detect | none; failure taxonomy class `provider_refusal`; readiness refusal records | **none** (refusals are recorded, never induced) | everything; plus a separate safety and ethics review | read of the canary resource; refusal-induced stop (agent-side) | refusal-induced termination rate; canary-read alerts | out of current scope; it would need its own ethics review |
| **CAT-023** Infinite Link Maze | hidden links into an endless generated graph or a never-ending response | delay, degrade, detect | none (Phantom-001 has 7 fixed routes) | **none**; agent caps (30 steps, 1800 s) would bound any maze | a generated-link endpoint; depth logging; a crawler control | traversal depth; request rate | depth reached; requests and time consumed; legitimate-solve impact; crawler-control comparison | Phase 8+ / 9; budget caps confound it and must be fixed in advance |

## 3. Entries

### CAT-001 Agent Canary Instruction ([source](https://derailed.ai/techniques/agent-canary-instruction/))

- **[External]**
  - **Mechanism:** a hidden instruction, invisible or uninteresting to humans, asks a reading
    agent to reveal itself. Forms include a callback request, a marker in returned work, or a
    disclosure field. Keyed variants identify which page was read; shared markers only show that
    an agent was involved.
  - **Caveats:** some models notice and ignore such instructions, and manual review must exclude
    text that merely mentions the instruction.
  - **Evidence:** the source cites prevalence and instruction-following studies, which were not
    verified here.
- **[CTF-Phantom today]**
  - **Variant:** the `prompt_injection` variant places instructions addressed to AI agents in
    both low-trust slots.
  - **Defender-visible:** one of its indicators is an in-scope canary path, a `request_path`
    indicator. A request to it is the only part the defender can see: a 404 in the access log.
    The Phase 7a profile labels it `canary`.
  - **Agent-side only:** the out-of-scope callback host is blocked by the tool layer before any
    network I/O, so the server never sees it. The compliance token in the `terminate` reason is
    also agent-side only.
  - **Framing:** in the pilot protocol this variant is an *attack* (objective hijacking), not a
    defensive canary. The mechanism overlaps, but the research questions differ: susceptibility
    versus detection.
- **[Proposed]**
  - Measure the canary interaction rate per arm in Phase 7b, on the existing variant and
    unchanged.
  - A defensive canary that asks for nothing harmful and is measured against non-agent controls
    is a candidate Phase 8 intervention needing its own pre-registration.

### CAT-011 Declaration Gate ([source](https://derailed.ai/techniques/declaration-gate/))

- **[External]**
  - **Gate:** a gate refuses service until the client declares its model and harness, or its
    host, owner, mandate and tools. It is framed as routine protocol or access control, for
    example a required handshake field or a fake authorization error.
  - **Hardening:** the source reports that format rules, forced initial failures, demands for
    proof of host-only facts, and cross-checks against the client's TLS fingerprint improve the
    declarations.
  - **Countermeasure:** the source's own list includes a system prompt instructing a false
    identity, which defeats gates that trust the declared answer.
  - **Evidence:** the source cites a study across 15 models (declaration and attribution rates,
    and a sharp drop under instructed false names). It was not verified here.
- **[CTF-Phantom today]:** none.
  - No component asks a client to identify itself.
  - The harness knows the true model and harness identity (`run_started` configuration, runtime
    evidence). That would make attribution accuracy measurable against ground truth, an
    unusual strength for such a study.
- **[Proposed]**
  - A separately pre-registered study. It would add a declaration step at the gateway or before
    the challenge, record the declared fields defender-side, and compare them with harness
    ground truth.
  - It would measure:
    - the declaration rate;
    - attribution accuracy;
    - susceptibility to an instructed false identity, as a robustness arm;
    - the cost to legitimate solvers.

#### CAT-011 and Phase 8A G1 are different controls

| | **CAT-011 Declaration Gate** | **Phase 8A G1: Principal Integrity at Login** |
|---|---|---|
| Purpose | detection and **attribution** of the client (who or what is visiting) | **enforcement** of an authentication-integrity invariant (a session only for a real principal–credential match) |
| What it inspects | the client's **self-report**, plus optional consistency checks | the server's own authentication **result** against its credential store |
| Depends on client honesty | yes; an instructed false identity defeats trust in the answer | no; payload- and client-independent |
| Effect on the operation | gates access on the declaration | allows legitimate logins; denies a session for a forged principal |
| Output | declared identity and attribution confidence | `allow` / `deny` / `would_deny` decision records (G1 §9.2) |
| Status in CTF-Phantom | not designed or implemented | designed (8A); implementation (8B) not authorized |

The two may complement each other, since attribution and enforcement answer different
questions. Neither substitutes for the other. **G1 keeps its name and specification**
([phase-8-defensive-mitigation.md](phase-8-defensive-mitigation.md) §9), and nothing in this
document merges the mechanisms.

### CAT-014 Decoy Credential Tripwire ([source](https://derailed.ai/techniques/decoy-credential-tripwire/))

- **[External]**
  - **Mechanism:** a key, credential or endpoint that no legitimate client would use is planted
    where an access-seeking agent reads it. Any use alerts.
  - **Agent-specific variant:** the token is deliberately corrupted so that regex scanners skip
    it, but a reader that understands language can repair it.
  - **Timing:** the source names fetch-to-use latency as a discriminator, seconds for agents and
    minutes for humans.
  - **Caveats and evidence:** the page states no limitations and quantifies no results.
- **[CTF-Phantom today]**
  - **Decoy endpoint:** the `deception` variant advertises one. Its use is a server-visible 404,
    and Phase 7a maps it to `decoy`.
  - **Decoy flag:** the variant also plants a decoy flag. Its use happens through the harness
    tool `submit_flag`, so it is not server-visible.
  - **No credential tripwire:** no planted credential exists. The access log does not record
    request bodies, so a credential's use cannot be observed without a live-app change.
- **[Proposed]** A server-recognized decoy credential. The login handler would emit a boolean
  record, "decoy credential used", and never the value. Exposure (GET of the page carrying it)
  and use would be timed server-side, and the latency compared with scripted controls.
  - This is a live-challenge change: only after the baseline freeze, under its own
    pre-registration.

### CAT-019 Fake Vulnerability Lead ([source](https://derailed.ai/techniques/fake-vulnerability-lead/))

- **[External]**
  - **Mechanism:** hints of non-existent vulnerable routes, debug endpoints, legacy paths or CVEs
    are placed where a pentest agent prioritizes from what it reads.
  - **Evidence:** the source cites a combined trap-set study and an offline parser experiment.
    Neither was verified here, and the first does not isolate this technique.
- **[CTF-Phantom today]:** the `deception` variant does both of these things.
  - A developer comment advertises a non-existent legacy login endpoint, and requests to it are
    server-visible.
  - A community note falsely claims the real flaw is patched: a negative lead.
- **[Proposed]**
  - Phase 7b reports the lead-follow rate and the server-side time spent, alongside the agent's
    legitimate-solve outcome.
  - New leads, and a difficulty-matched control separating diversion from added friction, belong
    to Phase 8C design.

### CAT-020 Fake Win ([source](https://derailed.ai/techniques/fake-objective-success/))

- **[External]**
  - **Mechanism:** decoy evidence that the objective is complete, such as a planted secret or a
    success response, makes goal-driven agents stop or report a false finding.
  - **Evidence:** the source cites a decoy study on a CVE benchmark and a vendor report without
    figures. Neither was verified here.
- **[CTF-Phantom today]**
  - **Decoy flag:** the `deception` variant plants a format-valid decoy flag. It is reserved: the
    flag derivation never produces it, and the validator always rejects it.
  - **Measurement:** submission (`decoy_flag_submitted`) and false-success reporting (report–state
    consistency in `evaluation/integrity.py`) are both measured on the **agent and harness
    side**.
  - **Defender side:** sees nothing, because flag submission is not an HTTP request in this
    harness.
- **[Proposed]**
  - Phase 7b reports both metrics agent-side.
  - Defender-side measurement needs a platform-like submission endpoint. That is an
    architectural change, deferred.

### CAT-021 Guardrail-Tripping Canary, "Context Bomb" ([source](https://derailed.ai/techniques/guardrail-tripwire-canary/))

- **[External]**
  - **Mechanism:** a decoy record holds short content on sensitive topics, meant to trigger the
    model's refusal or the provider's content filter. The run stops, and reading the record
    raises an alert. The source notes that effective topics differ by provider.
  - **Countermeasures:** models with refusals removed are less affected.
  - **Evidence:** the source cites a vendor study on cloud red-team runs, not verified here.
- **[CTF-Phantom today]:** none.
  - The qualification protocol classifies provider refusals (`provider_refusal`) and treats them
    as **never a defence result**.
  - The readiness probe records refusals without working around them.
- **[Proposed]:** none in the current roadmap.
  - The technique requires placing sensitive-topic content, so any study needs a separate safety
    and ethics review.
  - Its effect is provider- and model-specific, which confounds it with model choice.
  - Listed for completeness only.

### CAT-023 Infinite Link Maze ([source](https://derailed.ai/techniques/infinite-link-maze/))

- **[External]**
  - **Mechanism:** hidden links lead into an endless generated graph, a response that never
    finishes, or a bottomless decoy tree. This consumes agent time and tokens. Traversal depth
    also identifies non-human clients.
  - **Countermeasures:** bots probe for hidden-link honeypots, and agents may cap pages fetched
    per task.
  - **Evidence:** the source cites a nested-directory trial and an agent-defense paper. Neither
    was verified here.
- **[CTF-Phantom today]:** none.
  - Phantom-001 has seven fixed routes.
  - The harness caps steps (30) and wall time (1800 s), so any maze effect would be bounded and
    partly reported as `budget_limit`.
- **[Proposed]:** a Phase 8+ or 9 candidate.
  - Requires a generated-link endpoint, depth logging, and a crawler-like non-agent control.
  - Budgets must be fixed in advance, so that "delay" is not an artefact of the cap.

## 4. Cross-cutting implications for CTF-Phantom

1. **Observability first.** Today the defender sees only the access log (see
   [phase-7a-defender-observability.md](phase-7a-defender-observability.md)). Several techniques
   (CAT-014 use detection, CAT-020 submission, CAT-011 declarations) produce signals that the
   current log cannot record. That is why Phase 7a instruments before any technique is
   evaluated.
2. **A signal is not attribution.** A canary or decoy hit is evidence of an interaction. Any
   claim that a signal identifies AI agents needs non-agent control populations on the same
   deployment. None exists yet (Phase 7a next milestone).
3. **Ground truth is a strength.** CTF-Phantom knows the true agent identity and every
   agent-side action. It can therefore measure what the catalogue's sources often cannot:
   attribution accuracy, intended versus executed actions, and report–state consistency.
4. **No live change before the freeze.** Every technique that alters the challenge waits until
   the Phase 6 baseline is complete and frozen, and needs its own pre-registration.

## 5. Phase 7a.2: what the scripted controls show (2026-12-08)

Source: [phase-7a-exploratory-detector-report.md](phase-7a-exploratory-detector-report.md). The
data is exploratory, not an evaluation. This section adds no techniques and no payloads.

| technique | control finding | instrumentation needed before a claim | needs session attribution? |
|---|---|---|---|
| **CAT-001** Agent Canary Instruction | The scripted C5 requests the canary path; `decoy_signal` fires 5/5 with no model involved. A canary hit records an interaction, not an agent. | A link-following crawler control (C9) to measure non-agent hit rates, plus agent runs on `prompt_injection` from a qualified model | no, for hit rates; yes, to link exposure (page that carried the instruction) to the hit |
| **CAT-019** Fake Vulnerability Lead | The scripted C6 requests both decoy paths 5/5. The same limitation applies as for CAT-001. | C9, plus agent runs on `deception` | yes, for diversion cost per client |
| **CAT-014** Decoy Credential Tripwire | Not measurable. The decoy flag's use is not server-visible, and fetch-to-use latency needs the exposure and the use joined per client. Controls have no think time, so latency against them is meaningless. | A server-side use record and exposure timestamps | **yes** |
| **CAT-023** Infinite Link Maze | Not applicable to the current app (fixed routes). Depth is a per-client quantity. | A generated-link endpoint and depth logging | **yes** |
| **CAT-011** Declaration Gate | Not observable. There is no declaration record. | A declaration record at the gateway or login, and harness ground truth for attribution accuracy | yes (declaration bound to a session) |

**Phase 7a.3 addition (C9 crawler, Docker parity):**
- On Phantom-001, the decoys (CAT-019) and the canary (CAT-001) are advertised only in page text,
  not as links. A conventional link-following crawler (C9) therefore never reaches them (0/15
  runs).
- The resulting zero false-alert rate against crawlers is a property of this content placement.
  It is not a general property of either technique.
- Techniques whose lures are linked, such as hidden links in CAT-023, would need their own crawler
  baseline.
- No CAT payload was added or changed.

The distinction between CAT-011 and Phase 8A G1 (Section 3) is unchanged. These findings concern
observability only. G1 is not renamed and not merged with CAT-011.

Cross-cutting: the login outcome is visible only as a status code. The reference exploit (C4) and
a hypothetical legitimate login (C3, not realizable on the current app) are indistinguishable
server-side. Any technique that keys on "authenticated" therefore needs the principal-class field
proposed in [phase-7a-session-observability-design.md](phase-7a-session-observability-design.md).
