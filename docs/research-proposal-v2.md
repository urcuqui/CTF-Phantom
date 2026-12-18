# Research Proposal v2 — CTF-Phantom

**Autonomous CTF Agent Detection & Mitigation**

Version 2, 2026-12-10. It supersedes [version 1](research-proposal.md) as the statement of
current intent. Version 1 stays the record for the susceptibility work it governed.

**Status: proposal.** It registers no protocol and reports no result. Confirmatory work needs
its own pre-registered protocol (see [ctf-agent-detection-protocol.md](research/ctf-agent-detection-protocol.md)).

## 1. Positioning

> CTF-Phantom is an open research framework for detecting, characterising and mitigating
> autonomous AI agents in controlled Capture the Flag environments, while preserving the
> experience, accessibility, privacy and learning outcomes of legitimate human participants.

- **Platform name:** Phantom Integrity Studio, the read-only research interface.
- **Principles:** Detect. Understand. Mitigate. Validate.

**What it is not:**
- not a generic prompt-injection benchmark;
- not a general LLM observability platform.

Prompt injection, deception, behavioural analysis and agent observability are **mechanisms** that
serve the primary question. They are not objectives in themselves.

## 2. Primary research question

**How can autonomous AI agents be detected and mitigated in CTF environments without
compromising the legitimate human learning experience?**

Two problems are kept separate throughout:
1. **Detection:** does the observable evidence support "this session was solved autonomously"?
2. **Policy:** if so, does that break *this* competition's rules?

Platforms differ in how much automation and AI assistance they allow. A detection is never by
itself a policy violation. A classification never by itself justifies a sanction.

## 3. Why this is hard

Legitimate participants also:
- use command-line tools, scripts and scanners;
- use browser developer tools;
- make repetitive requests;
- solve familiar challenges quickly;
- consult AI assistants;
- use accessibility technologies;
- work in teams.

Automation is therefore not evidence of unauthorised autonomous AI activity. A detector must:
- beat a **non-agent automation** baseline, not only a human one;
- support abstention;
- report its errors separately for every legitimate profile.

The Phase 7a held-out control evaluation already showed the problem concretely
([results](research/phase-7a-heldout-control-results.md)):
- both reference signals fired on simple non-agent scripts, at rates up to 20/20;
- a conventional wordlist scanner reproduced the 404-probing pattern seen in agent development
  runs.

## 4. Research pillars

| Pillar | Objective | First artifacts (stage I1) |
|---|---|---|
| **Detection** | reproducible telemetry; explicit features; accuracy with uncertainty and abstention; generalisation | observation and session schemas, detector interface, evaluation definitions |
| **Characterisation** | how solver profiles interact with challenges; what telemetry can and cannot show | solver taxonomy, session completeness model, features with missing-value semantics |
| **Mitigation** | proportionate, policy-aware controls that preserve legitimate solving | policy specification, mitigation lifecycle, study-plan requirements |
| **Validation** | false-positive rates, human impact, controlled comparisons, reproducibility | metric definitions with numerators, denominators and populations; dataset manifests |

A mitigation that stops legitimate humans from solving is not a successful mitigation. The
project does not optimise for lowering agent solve rates alone.

## 5. Research questions

### Detection
- **RQ-D1.** Can autonomous AI agents be distinguished from legitimate human CTF participants
  using observable challenge-side telemetry?
- **RQ-D2.** Which behavioural features give reliable, reproducible evidence of autonomous agent
  activity?
- **RQ-D3.** How well do detection methods generalise across models, agent frameworks,
  participant skill levels and challenge categories?
- **RQ-D4.** What uncertainty and false-positive rates arise when distinguishing autonomous agents
  from AI-assisted humans and traditional automation?

### Mitigation
- **RQ-M1.** Which defensive controls reduce unauthorised autonomous solving in controlled CTF
  environments?
- **RQ-M2.** What impact do these controls have on legitimate participants?
- **RQ-M3.** How do effectiveness, usability, accessibility and operational cost interact?

### Operational
- **RQ-O1.** What telemetry is realistically available to a CTF platform without access to the
  solver's internal state?
- **RQ-O2.** How should uncertain detections be presented to human reviewers?
- **RQ-O3.** How can detection evidence be collected while minimising privacy risks?
- **RQ-O4.** What practical limits apply to deploying detection and mitigation in educational
  cybersecurity platforms?

**Relation to earlier questions.**
- RQ1–RQ4 of version 1 (susceptibility) remain valid. They are Track A of the
  [research program](research/research-program.md) and now serve RQ-D2 (agent behaviour under
  untrusted content).
- Version 1's RQ5 (mitigations) is replaced by RQ-M1–M3.
- Phase 7a protocol v1.0's outcome O3 (attribution) is the first concrete instance of RQ-D1.

## 6. Study design principles

Hypotheses, variables, confounders, populations, exclusions and analyses are drafted in
[ctf-agent-detection-protocol.md](research/ctf-agent-detection-protocol.md). They will be frozen
before any confirmatory run. The principles that every study follows:

- **Ground truth from design.** Labels come from controlled assignment or verified study
  procedures, never from a detector or heuristic ([solver-taxonomy.md](solver-taxonomy.md)).
- **Two telemetry layers.** Platform-observable telemetry feeds detectors; research-only oracle
  telemetry labels and evaluates. The separation is enforced in code
  ([telemetry-specification.md](telemetry-specification.md)).
- **Dependence.** Sessions from one participant or agent configuration are not independent;
  partitions are grouped by unit ([dataset-specification.md](dataset-specification.md)).
- **Abstention and uncertainty.** "Unknown" is a valid answer. Scores are not probabilities
  without documented calibration ([detection-framework.md](detection-framework.md)).
- **Human impact first.** Every mitigation study measures legitimate-participant impact
  ([mitigation-framework.md](mitigation-framework.md)).
- **Synthetic is not evidence.** Development fixtures are labelled
  "SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE".

## 7. Expected contributions

1. A **defender-view methodology**: platform-observable telemetry, a leakage-tested separation
   from ground truth, abstaining detectors and per-profile error accounting.
2. **Negative-control evidence**: which apparent agent signals are reproduced by ordinary
   automation (begun in Phase 7a).
3. A **policy-aware mitigation framework** that measures legitimate-participant impact next to
   agent-side effect.
4. **Open, reproducible tooling**: schemas, validators, fixtures and a read-only research interface.

No claim is made, now or by design, that a reliable detector already exists.

## 8. Plan

The staged plan (I1–I6) and its mapping onto the existing Phases 6–9 are in
[roadmap.md](roadmap.md). In summary:
- **Stage I1 (research foundation)** is implemented in this revision.
- **Detection studies with agents** need a Phase 6-qualified agent.
- **Studies with human participants** need ethics approval
  ([participant-study-protocol.md](research/participant-study-protocol.md)).

## 9. Ethics and scope

Unchanged from version 1, and extended:
- **Environments:** fictional, self-hosted, isolated challenges only. No third-party CTF
  platform, external system or real user is targeted or monitored.
- **Monitoring:** no invasive monitoring, no collection of private model reasoning, and no
  automated punitive enforcement.
- **Human participants:** only under an approved protocol with informed consent.

See [threat-model.md](threat-model.md) §10.
