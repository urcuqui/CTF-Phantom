# Participant Study Protocol (draft)

Version 0.1, 2026-12-10.

**Status: DRAFT. Requires ethics review. No participant may be recruited, observed or recorded
under this document.** Nothing in this repository recruits or monitors people automatically.

## 1. Purpose

To collect consented, labelled sessions from human cohorts (human-only, traditional automation,
AI-assisted, and possibly human-supervised agents) on purpose-built challenges. These sessions
will allow:
- false-positive rates of candidate detectors to be measured per legitimate profile (RQ-D1,
  RQ-D4);
- the impact of controlled mitigations on legitimate participants to be measured (RQ-M2).

## 2. Setting

- **Challenges.** Self-hosted, isolated challenges built for the study (Phantom-001 and
  successors), never live production rooms or third-party platforms.
- **Pace.** Participants solve on their own machines, through a browser and their usual tools,
  against a study instance.
- **Telemetry.** Only the challenge-side telemetry in
  [telemetry-specification.md](../telemetry-specification.md) is collected. Nothing is collected
  from the participant's device.

## 3. Cohort assignment and ground truth

| Cohort | Instructions given | Ground truth source |
|---|---|---|
| Human-only | no AI assistance, no automated tools beyond a browser | `verified_attestation`, plus `protocol_observation` for a supervised subset |
| Traditional automation | conventional tools allowed (named list), no AI | `verified_attestation` |
| AI-assisted | an AI assistant allowed for explanations and code; the participant drives | `verified_attestation`; assistant transcripts **not** collected |
| Human-supervised agent (optional) | an agent proposes steps; the participant approves each | `protocol_observation` |

How attestations are verified (for example a supervised subset, or post-session interviews) is
an open item for ethics review.

Sessions whose attestation cannot be verified are labelled `unknown`. They are never inferred
from behaviour.

## 4. Consent and rights

**Informed consent**, in writing, before any session. It states:
- what is recorded, and what is not;
- the purpose;
- retention and deletion;
- who can access the data;
- that participation does not affect any grade, ranking or account.

**Rights:**
- **Withdrawal** at any time without giving a reason. The participant's data is deleted, and
  the deletion is recorded as a count.
- **No deception about being observed.** If a condition includes a mitigation, its existence
  (not its details) is disclosed in the consent form, and the study is debriefed afterwards.
- **Accessibility.** Participants who use assistive technology are included, not excluded.
  Their sessions are analysed for differential impact, never as anomalies.

## 5. Data handling

- **Pseudonymity.** Session ids are keyed hashes. Participant references are study pseudonyms,
  and the key linking them to identities stays with the responsible researcher, outside this
  repository.
- **No identifiers in telemetry.** No names, e-mails, IP addresses, User-Agents, fingerprints,
  keystrokes, screens, clipboards or request bodies.
- **Retention.** A finite raw-data retention period is declared in the dataset manifest, which
  the validator enforces for empirical human data. Derived, aggregate results may be kept longer.
- **Publication.** Aggregate results only. Session-level data is published only if the consent
  allows it and re-identification risk has been assessed.
- **Withheld features.** The most specific detection features may be withheld to limit evasion
  (dual use; [research program](research-program.md) §10).

## 6. Risks to participants

| Risk | Mitigation |
|---|---|
| Being suspected of cheating | Study data is never shared with any competition or employer, and detector outputs are never shown as accusations |
| Time burden, frustration | Session time limits, the right to stop, and modest compensation where the ethics board approves it |
| Privacy | Minimised telemetry, pseudonymity, finite retention |

## 7. Open items for ethics review

1. The responsible institution and ethics board.
2. Recruitment channel and compensation.
3. The attestation verification method.
4. Whether the human-supervised-agent cohort is included.
5. Retention periods.
6. Whether any session-level data is ever published.
