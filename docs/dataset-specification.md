# Dataset Specification

**Manifest schema 1.0**, 2026-12-10. Code: `ctf_phantom.integrity.datasets`. JSON Schema:
[`datasets/schemas/dataset-manifest.v1.schema.json`](../datasets/schemas/dataset-manifest.v1.schema.json).
Directory guide: [`datasets/README.md`](../datasets/README.md).

## 1. Layout

```
<dataset>/
├── manifest.json            dataset manifest (this specification)
├── sessions/*.json          platform-observable SessionArtifacts
└── oracle/*.json            research-only ResearchRecordFiles (ground truth)
```

- **Paths are confined.** Every path in a manifest is relative to the manifest's directory, may
  not traverse upwards, and may not be or pass through a symbolic link.
- **Files are pinned.** Every file is pinned by SHA-256.
- **Oracle files stay separate.** They are kept apart from sessions so that detector pipelines
  can be given the `sessions/` directory alone.

## 2. Manifest fields

| Field | Meaning |
|---|---|
| `dataset_id`, `dataset_version` | identity (semantic version) |
| `data_kind` | `synthetic_fixture`, `empirical` or `historical` |
| `evidence_category` | `synthetic_fixture`, `scripted_automation`, `exploratory_agent`, `qualified_agent`, `human_participant`, `ai_assisted_human` or `mixed` ([cohort definitions](research/cohort-definitions.md)). Validation checks it against data kind and research records; exploratory and qualified agent records never share a single-cohort manifest |
| `evidence_label` | must be "SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE" for synthetic data, and may not be used otherwise |
| `taxonomy_version`, `collection_protocol` | which taxonomy and which protocol produced the data |
| `challenge_versions` | challenge ids, hashes, variants |
| `cohorts` | planned cohorts by profile |
| `consent` | whether consent is required; consent procedure and ethics approval references |
| `label_sources` | label sources used (see [solver-taxonomy.md](solver-taxonomy.md) §4) |
| `grouping_keys` | dependence units: `participant`, `agent_configuration`, `seed`, `trajectory`, `challenge_instance` |
| `evaluation_scope` | `within_challenge`, `unseen_challenge` or `not_applicable` |
| `missing_data_rules` | how missing or partial telemetry is handled |
| `session_counts` | per partition; must equal the listed sessions |
| `sessions` | id, path, SHA-256, partition (`train`, `validation`, `test`, `unassigned`), group ids |
| `research_records` | oracle files with SHA-256 |
| `retention` | raw-data days, derived-data days, deletion procedure |
| `known_limitations`, `license`, `publication_restrictions` | |

## 3. Validation (`ctf-phantom dataset validate`)

The validator only reads and parses: it never executes or renders artifact content. It checks:
1. **Schema.** The manifest matches the schema, and its counts match the listed sessions.
2. **Files.** Each file is confined, not a symbolic link, within the size limit, and matches its
   SHA-256.
3. **Sessions.** Each session is a valid `SessionArtifact` with:
   - a matching id;
   - a declared challenge;
   - a `synthetic` flag consistent with `data_kind`.
4. **Records.** Each research record is valid, refers to a listed session, uses a declared label
   source, and is the only record for its session.
5. **Partition integrity.** No value of any grouping key appears in two partitions (unassigned
   sessions are exempt). Events of one session are never split, because the session is the unit
   of assignment.
6. **Human data.** Empirical data with human cohorts must declare:
   - required consent;
   - a consent procedure;
   - an ethics approval reference;
   - a finite raw-data retention period.

Exit code 9 means the manifest is invalid.

## 4. Dependence

**Repeated sessions are not independent samples.**
- Two sessions from one participant are not independent.
- Neither are two runs of one deterministic agent configuration, or twenty seeds of one script.

`dataset inspect` reports sessions *next to* independent units, and evaluation flags intervals
that assume independence when units are fewer than sessions. Studies should choose grouping keys
that match their claim:

| Claim | Group by |
|---|---|
| generalises to new participants | `participant` |
| generalises to new agent configurations | `agent_configuration` |
| generalises to new challenges | `challenge_instance`, with `evaluation_scope: unseen_challenge` |

## 5. Data kinds

| Kind | Use | Evidence? |
|---|---|---|
| `synthetic_fixture` | schema validation, interface and regression tests | **never** |
| `historical` | re-packaged earlier runs (for example Phase 7a scripted controls) | only as their original protocol allows |
| `empirical` | data collected under a registered protocol | yes, within its stated scope |

Raw human participant data is never committed to this repository. Raw experiment outputs stay
under git-ignored `results/`.

## 6. Commands

```bash
ctf-phantom dataset validate datasets/fixtures/synthetic-v1/manifest.json
ctf-phantom dataset inspect datasets/fixtures/synthetic-v1/manifest.json
ctf-phantom session validate datasets/fixtures/synthetic-v1/sessions/session-05.json
```
