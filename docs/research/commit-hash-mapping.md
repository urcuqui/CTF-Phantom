# Commit hash mapping (pre-publication history rewrite)

**Recorded:** 2026-12-18, before these commits were first published to the public repository.

## What changed

Before publication, the 32 commits between `565bd2d` (the previous `main`) and the integration
merge were rewritten once to remove the name of a third-party organisation from one paragraph of
[research-program.md](research-program.md) (§11, a possible future direction that never involved
any organisation). No other file content changed: each rewritten commit has the same files, the same
author, date and message as the original, except for that paragraph.

## Why this table exists

Frozen protocols, amendments, results documents, the Studio maturity table and the provenance
recorded by Phase 6, Phase 7a and integrity runs cite the **original** commit hashes. They are kept
unchanged so the historical record is not edited after the fact. Use this table to find the published
commit that corresponds to a cited hash. Result-file hashes (manifests, digests, datasets) are not
affected, because no result file or tracked evidence file changed.

The original commits are not published.

| Original | Published | Subject |
|---|---|---|
| `10ce3fe` | `febb5db` | docs(phase7a): held-out control results and 7a.5 evidence audit |
| `17d2cfd` | `37c3e6f` | test: assert the registered fallback digest after activation |
| `1e0ba11` | `da1fff3` | feat: add offline non-agent controls and detector evaluation protocol |
| `1fc7b52` | `f0a413d` | feat: validate Docker defender parity and freeze observability schema |
| `1fcec72` | `7fac21e` | research: amendment 2 voids held-out run v1 and fixes stream_ref collision |
| `23c3c02` | `b34c0e7` | feat: establish offline defender observability foundation |
| `2635ea6` | `e7bebc0` | docs(integrity): record the I3b exploratory campaign under protocol 1.0 |
| `2776489` | `5e77fed` | docs: add research program (two tracks, capability inventory, roadmap) |
| `3384fd7` | `81fc781` | research: freeze exploratory protocol 1.0, T1 delay schedule and E1b/E2/E3 configs |
| `3554258` | `005d226` | research: require the recorded commit to describe the code that ran |
| `4623a80` | `0d407f0` | feat(integrity): behavioural comparison data layer (evidence service 1.3) |
| `4639d3f` | `c74a587` | research: register qwen3-coder:30b digest for fallback qualification |
| `629d678` | `0e030bb` | fix(studio): bring the research maturity rows up to date |
| `6da6975` | `a99b424` | docs: design declarative mitigation research |
| `72b2daa` | `ad77539` | feat(studio): Behavioral Comparison Lab and research navigation |
| `73221b1` | `47b354d` | fix(studio): show continuous-clock values as the primary temporal value in the Lab |
| `7f2e421` | `9129ed9` | feat(integrity): establish solver-independent observation parity |
| `7fa66c8` | `a5bce65` | feat(studio): integrity evidence views over the evidence service (layer C) |
| `854dbfd` | `0ccc38d` | merge: integrate the Phase 6C fallback hardware record |
| `8651a0d` | `31d83aa` | docs(readme): redesign research identity and showcase Integrity Studio |
| `887906c` | `ecc19fc` | docs: record qwen3:8b qualification report and fallback readiness |
| `910c325` | `52c108d` | research: pre-execution amendment 1 (C10) and held-out control runner |
| `a58b293` | `8c81edf` | docs: move the CLI and harness reference out of the README |
| `a90fbf9` | `dabf258` | chore(studio): import the Research Studio prototype (layer B) |
| `bb475b5` | `91ea5b8` | merge: origin/main (565bd2d) into the integration branch |
| `c066947` | `5ace5b1` | feat(integrity): establish exploratory behavioral characterization |
| `c0eaceb` | `ce76790` | research: prepare Phantom-001 baseline qualification |
| `d80ade7` | `a2f7715` | feat(integrity): establish autonomous CTF agent research foundation |
| `e222e81` | `afb7c5f` | docs: consolidate research status and integration references |
| `e9fbdd1` | `870627b` | research: register detector evaluation protocol v1.0 baseline |
| `ef0c80e` | `e0bd3d4` | test: assert the registered fallback digest after activation |
| `f8e9920` | `5a3c359` | docs: record fallback infrastructure limitation and host migration plan |
