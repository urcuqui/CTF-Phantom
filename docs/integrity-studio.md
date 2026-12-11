# Phantom Integrity Studio: Design Specification

2026-12-10. **Status: design direction (stage I5). Nothing in this document is implemented in
this branch.**

**Relation to the existing prototype.** A read-only Research Studio prototype (FastAPI and
React) exists, uncommitted, on the `feat/research-studio` checkout. It documents itself in its
own `docs/research-studio.md`. This specification is named `integrity-studio.md` so that it does
not collide with that file when the prototype is committed. It describes how the prototype should
grow into Phantom Integrity Studio. It keeps the prototype's security model and scientific rules,
which are already implemented and tested there.

## 1. Purpose and limits

A local, **read-only** interface for research evidence:
- experiments, sessions, datasets, detector evaluations, mitigation records, policies,
  protocols and provenance.

**It is not:**
- a surveillance console;
- a live detection system.

It must never imply that live autonomous-agent detection is operational. It runs no
experiment, calls no model, and fetches nothing.

## 2. Information architecture

```
PHANTOM  Integrity Studio
OBSERVATION   Overview · Sessions · Detection · Evidence
RESEARCH      Experiments · Datasets · Challenges · Mitigations · Analytics
GOVERNANCE    Policies · Protocols · Provenance
SYSTEM        Settings · Documentation
```

A destination appears in navigation **only when it has implemented functionality backed by real
artifacts**. Empty pages are not shown to suggest completeness. (The prototype currently shows
planned items as disabled "Planned" entries; under this rule they would be hidden instead.)

| Module | Needs (artifact) | Available today? |
|---|---|---|
| Overview | any of the below | partial: experiments only |
| Experiments, Trace Explorer | `results/<experiment>/` | **yes** (prototype) |
| Sessions (Session Explorer) | `SessionArtifact` files | schema yes; empirical sessions **no** |
| Datasets | dataset manifests | synthetic fixture only |
| Detection | `DetectionResult` files and evaluation reports | baselines abstain; **no validated detector** |
| Mitigations | `MitigationRecord` files | illustrative example only |
| Policies | `PolicySpec` files | illustrative example only |
| Protocols, Provenance | repository documents, manifests | yes |
| Challenge Atlas | challenge definitions plus documented telemetry points | partial |

## 3. Overview: research maturity, not threat counters

The Overview shows only counts backed by artifacts:
- experiments;
- session artifacts;
- datasets and their labelling status;
- detector evaluation status;
- pending reviews;
- mitigation states;
- data completeness;
- provenance status.

**Mandatory empty states:**

| Condition | Text |
|---|---|
| No detector has `validation_status` other than `unvalidated` | **Detection evaluation not available** |
| No empirical dataset with human cohorts | **Human baseline dataset not collected** |
| Only synthetic datasets | **Synthetic fixtures only — not research evidence** |

Each empty state names the artifact that would fill it, and links the protocol that produces it.

**Never shown:** "threats prevented", "AI threats blocked", "global risk score", "participants
protected", or any aggregate that combines unrelated measurements.

## 4. Session Explorer (flagship)

Questions it answers:
- What occurred?
- What could the platform observe?
- Which events support an observation?
- What is missing?
- What is justified, and what remains uncertain?

```
┌──────────────────────────────────────────────────────────────┐
│ Session · Challenge · Experiment · Data completeness (badge) │
├──────────────┬──────────────────────┬────────────────────────┤
│ Timeline     │ Event details        │ Evidence               │
│ (keyboard    │ recorded metadata    │ observations           │
│  navigable)  │ source, provenance   │ missing observations   │
│ filters,     │ inert text only      │ limitations            │
│ search       │                      │ derived annotations    │
└──────────────┴──────────────────────┴────────────────────────┘
```

- **Raw versus derived.** Every item is labelled *recorded* (from the artifact) or *derived* (by
  a named detector or feature at a version). They are never mixed.
- **Missing data is shown.** Gaps are shown as gaps, with the stated reason, never as zeros and
  never as suspicious.
- **Replay is inert.** Recorded replay steps through stored events only. It never executes tools,
  sends requests or calls models.
- **Ground truth is separate.** Research-only ground truth, when shown, appears in a visually
  separate "Research label (oracle)" panel, distinct in colour, icon and text from any
  prediction. It is hidden by default.

## 5. Detection workspace

Built only when real `DetectionResult` artifacts exist. It shows:
- detector id and version, and validation status;
- available versus required observations;
- predicted profile or abstention, with its reason;
- score semantics (never "probability" unless calibrated);
- missing evidence, evidence references, review state.

| Allowed language | Prohibited language |
|---|---|
| Behavioural signal observed | AI cheater detected |
| Possible autonomous activity | Bot confirmed |
| Insufficient evidence | Malicious student |
| Review required | Human verified |
| Classification unavailable | |

## 6. Comparative trajectories (later)

Side-by-side timelines of **compatible** sessions only: same challenge version and comparable
conditions. They show:
- shared and divergent events;
- missing observations;
- state transitions, outcomes and interventions.

Two rules apply:
- **No causality from proximity.** The view states that chronological proximity does not
  establish causality.
- **Accessible alternative.** A structured table accompanies every visual comparison.

## 7. Datasets and analytics

The views show:
- composition, ground-truth availability, missing labels, class imbalance;
- completeness;
- partitions with independent-unit counts;
- per-profile FPR with intervals, abstention, coverage;
- mitigation trade-offs.

Every figure is tagged *experimental result*, *historical result*, *synthetic fixture*,
*unavailable* or *proposed*. Every chart has a table alternative.

## 8. Challenge Atlas

An inspectable graph of challenge components, solver boundary, telemetry collection points,
research control plane, trust boundaries and artifacts.
- Nodes carry an **implementation status label**: implemented, prototype, proposed.
- Proposed components are drawn as proposed.
- Controls: pan, zoom, fit, reset, fullscreen, and a text representation.
- Labels never sit behind nodes.

## 9. Visual identity: Scientific Cyber Integrity

Calm, precise, technical, minimalist, accessible, trustworthy and evidence-oriented. No neon
excess, decorative terminals, hacker stereotypes or gratuitous animation.

| Token | Dark | Use |
|---|---|---|
| Background | `#0C1018` | page |
| Surface | `#151B26` | panels |
| Elevated | `#1C2433` | popovers |
| Border | `#293344` | dividers |
| Phantom purple | `#8B5CF6` | brand, focus |
| Observation cyan | `#22D3EE` | recorded observations |
| Detection blue | `#3B82F6` | derived detector output |
| Review amber | `#F59E0B` | review required, insufficient evidence |
| Validated green | `#10B981` | validated items only |
| Error red | `#EF4444` | errors and invalid artifacts, never "suspicious participant" |
| Primary text | `#E2E8F0` | |
| Secondary text | `#94A3B8` | |

- **Contrast.** Every foreground/background pair used must be checked against WCAG 2.2 AA (4.5:1
  for text, 3:1 for large text and UI components) before release. For example, secondary text on
  Elevated must be verified, not assumed.
- **Light theme.** A complete light theme and a system-preference mode are required.
- **Not colour alone.** Status is never conveyed by colour alone: always with an icon and text.
- **Typography.** Inter or Geist; JetBrains Mono or the system monospace font for identifiers
  and metadata.
- **Brand symbol.** An original, compact geometric mark (a trace path inside an open aperture),
  delivered as an SVG legible at 16 px. To be designed; no existing mark may be copied.

## 10. Security requirements (inherited and extended)

The prototype's model applies unchanged. It is documented with the prototype on its branch;
the integrity-layer controls are in [threat-model.md](threat-model.md) §9. In summary:
- loopback binding with a Host and Origin guard;
- `GET`-only API;
- symlink-free confined reads with size limits;
- inert rendering (no raw HTML, no `innerHTML`, no `eval`);
- a strict CSP;
- redaction of secrets and non-decoy flags;
- no provider code path.

Additions for the integrity layer:
- **Oracle files.** These are served only by an explicit research-label endpoint, never embedded
  in session or detection responses. The UI hides them by default.
- **No URL fetching.** URLs inside artifacts are rendered as text and never fetched or linked
  automatically.
- **Validation is shared.** Session, dataset and detection artifacts are validated with the
  same `ctf_phantom.integrity` models the CLI uses. Invalid artifacts are listed with their
  errors, never partially rendered as valid.

## 11. Research workflow

1. Validate artifacts (`ctf-phantom session validate`, `dataset validate`).
2. Inspect in the Studio: Overview, Datasets, Sessions.
3. Evaluate detectors on the CLI (`ctf-phantom detection evaluate`). The Studio displays stored
   reports and does not compute metrics in the browser.
4. Review: record human reviews as artifacts.
5. Report: export tables with provenance.

## 12. Build order (when stage I5 starts)

1. Merge the existing prototype as is, after review.
2. Add Datasets and Sessions views over the integrity schemas, using the synthetic fixture,
   labelled.
3. Add Policies and Mitigations as read-only record viewers.
4. Add the Detection workspace only after a non-synthetic evaluation report exists.
5. Add Comparative trajectories and the Challenge Atlas last.
