# Branch integration report

Prepared on 2026-12-10, at the start of stage I2. This report describes; it does not act. No
branch was merged, reset, rebased or pushed, and no worktree was modified to produce it. The
conflict results come from `git merge-tree --write-tree` (git 2.50.1). That command computes a
merge in the object store without touching any working tree or ref.

## 1. Lines of work

| Line | Location | Branch / ref | Head | State |
|---|---|---|---|---|
| main | GitHub `origin` (local clone `~/Documents/GitHub/CTF-Phantom`) | `main` | `565bd2d` (merge of PR #7, AgentDojo) | clean |
| Studio prototype | worktree `~/Developer/CTF-Phantom` | `feat/research-studio` | `2776489` + **uncommitted prototype** | see §3 |
| Phase 6 | worktree `~/Developer/CTF-Phantom-phase6` | Phase 6 qualification branch | `f8e9920` | clean; results are git-ignored and read-only |
| Phase 7a | worktree `~/Developer/CTF-Phantom-phase7a` | `feat/phase7a-defender-observability` | `10ce3fe` | clean; v2 evidence is git-ignored |
| Integrity | worktree `~/Developer/CTF-Phantom-integrity` | `feat/integrity-foundation` | `d80ade7` (I1) + uncommitted I2 | this work |

In the `~/Developer` clone, the local refs `main` (`636f00a`) and `origin/main` (`5b44507`) are
**stale**: they predate PR #7. Run `git fetch` before integrating. Every figure below uses
`565bd2d`.

## 2. Ancestry

```
565bd2d main (merge PR #7) ──┐  tree change from the merge itself: none relative to its parents' union
                             │
2776489 ── feat/research-studio (1 ahead / 1 behind main; behind = the merge commit only)
   │
   └─ … 4639d3f ──┬── 17d2cfd ── f8e9920                     Phase 6        (8 ahead / 1 behind)
                  └── ef0c80e ── … ── 10ce3fe                Phase 7a       (14 ahead / 1 behind)
                                          └── d80ade7        Integrity I1   (15 ahead / 1 behind)
```

- Phase 6 and Phase 7a diverge after `4639d3f`.
- `ef0c80e` (Phase 7a line) and `17d2cfd` (Phase 6 line) are **patch-identical** (same patch-id
  `b51c02d84c58`). Git recognises this during a merge, and it causes no conflict.
- `f8e9920` exists **only** on Phase 6. It changes four files:
  - `docs/research/phantom-001-amendment-1-host-change-draft.md` (new);
  - `docs/research/phantom-001-baseline-qualification.md`;
  - `docs/research/research-program.md`;
  - `experiments/pilot/phantom_001_qwen3_coder_30b_baseline_qualification.yaml`.

  The integrity line does not contain it. The integrity documents cite the host-change draft as
  "on the Phase 6 branch" and do not link to the file.
- The integrity line contains every Phase 7a commit (it was created from `10ce3fe`).

## 3. Uncommitted work

**Studio prototype (`feat/research-studio`).** It is not committed and was not touched. The
integration analysis read its files and built an unreferenced snapshot commit from a temporary
index. That index was stored outside the repository and passed in through `GIT_INDEX_FILE`. The
worktree's `git status` was verified unchanged afterwards. The prototype contains:

- **Modified files:**
  - `.github/workflows/ci.yml`, `.gitignore`, `Makefile`, `README.md`;
  - `docs/threat-model.md`, `pyproject.toml`, `src/ctf_phantom/cli.py`.
- **New files:**
  - `docs/images/`, `docs/research-studio.md`;
  - `src/ctf_phantom/studio/` (FastAPI, read-only, `/api/v1`, GET-only, loopback-only, CSP, symlink-free repository);
  - `studio/` (React, Vite, Tailwind, Recharts, TanStack);
  - `tests/studio/`.
- **Dependency:** a `studio` optional extra (`fastapi>=0.115`, `uvicorn>=0.30`).

**Integrity (`feat/integrity-foundation`).** I1 is committed as `d80ade7`. The I2 work described
in [integrity-i2-controlled-observation.md](integrity-i2-controlled-observation.md) is not
committed; it waits for the owner's review.

## 4. Simulated merges

| Merge | Result | Notes |
|---|---|---|
| integrity + Phase 6 (`f8e9920`) | **clean** | `research-program.md` auto-merges; the duplicate commit is recognised |
| integrity + main (`565bd2d`) | **clean** | |
| Phase 6 + main | **clean** | |
| integrity + Studio snapshot | **2 conflicts** | `README.md`, `docs/threat-model.md` (§5) |

`pyproject.toml` and `src/ctf_phantom/cli.py` merge automatically. Studio adds the `studio`
extra and a `studio` command. Integrity adds the `session`, `dataset` and `detection` groups.

## 5. Conflicts and their resolution

1. **`docs/threat-model.md`**: both branches appended a "## 9." section. Integrity's was
   "Integrity research components", Studio's is "Research Studio (web interface)".

   **Resolved in advance on the integrity line:** the integrity section is now **§10**, and every
   integrity reference to it was updated (`research-proposal-v2.md`, `integrity-studio.md`,
   `roadmap.md`, `historical-research-index.md`). §9 is left to the Studio. The merge is still
   textual: both sections append at the end of the same file, so git reports a conflict. The
   resolution is to keep both, Studio §9 first and integrity §10 second.
2. **`README.md`**: the layout block. Integrity adds `defender/` and `integrity/` lines and the
   `datasets/` tree. Studio adds `studio/`. Resolve by taking the union of the lines.

There are no semantic conflicts in code:

- The Studio reads `results/<experiment>/…` traces.
- The integrity layer reads `datasets/` manifests and its own `results/integrity_datasets/`.
- Neither writes the other's files.

## 6. Documentation overlaps

| Topic | Integrity line | Studio prototype | Resolution |
|---|---|---|---|
| Studio design | `docs/integrity-studio.md` (integrity views, identity, build order) | `docs/research-studio.md` (the implemented experiment explorer) | Different names on purpose: the integrity doc extends the prototype and does not replace it (§7 of that doc) |
| Threat model | §10 integrity components | §9 web interface | both kept (see §5) |
| README | positioning, integrity CLI, datasets | Studio quick start | union |
| Research program | update banner pointing at the v2 proposal and roadmap | — | auto-merges with Phase 6's host-change edits |

## 7. Schema compatibility

- **Traces**: trace schema 1.0 is unchanged on every line. The I2 trace bridge reads it
  read-only. The Studio repository reads the same schema.
- **Defender streams**: schema 0.2 (Phase 7a) is unchanged. I2 converts it into integrity
  sessions and does not alter it ([phase7a-scripted-control-dataset.md](phase7a-scripted-control-dataset.md)).
- **Integrity**: session and manifest schemas are 1.0; taxonomy 1.1 is a strict superset of 1.0;
  the detector view is 1.1. These are new files with no older consumers.
- **Challenge pins**: Phantom-001 is untouched on every line. `challenge_hash` stays
  `e25712e7…2a15`, as pinned by the Phase 6 and Phase 7a records. A test asserts it.

## 8. Recommended order

Each step needs the owner's explicit approval. Nothing here has been done.

1. **Commit the Studio prototype** on `feat/research-studio` (owner review; it is the only
   uncommitted work outside this line).
2. `git fetch` in the `~/Developer` clone to refresh the stale `main` and `origin/main` refs.
3. **Phase 6 → main** (`f8e9920`). It merges cleanly and carries the host-change draft that the
   agent-qualification plan depends on.
4. **Phase 7a → main** (`10ce3fe`). The duplicate commit is patch-identical.
5. **Integrity → main** (I1 `d80ade7`, then I2 once committed). It merges cleanly with Phase 6
   and main.
6. **Studio → main** last. Resolve README and threat-model as in §5, then expose the integrity
   evidence service through the Studio API ([integrity-studio.md](../integrity-studio.md) §13).

Alternative: open each as a separate pull request in the same order and let review decide.
Squash-merging Phase 6 or Phase 7a would turn the patch-identical commit into a real duplicate.
Prefer merge commits.
