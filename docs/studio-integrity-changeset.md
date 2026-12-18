# Development changeset: integrity evidence views in Research Studio

**Status update (2026-12-18):** this changeset is integrated into `main` with the repository
consolidation. The original status line below is kept as recorded.

Status: **committed development branch**, local only. Not pushed, not merged, not reviewed. It
exists so that the integrity views can be built and tested inside the real Studio without touching
the Studio prototype's own checkout.

## Layers

The branch `feat/studio-integrity-evidence` (worktree `CTF-Phantom-studio-integrity`) sits on
`feat/integrity-foundation` (I3a `c066947`, protocol freeze `3384fd7`). Each layer is its own commit,
so each can be reviewed, rebased or dropped separately:

| Layer | Content | Source | State in the worktree |
|---|---|---|---|
| A. I3 work | Docker-matched scripted controls, diagnostics 2.0, I3a characterisation, timing decomposition, evidence service 1.2, protocol 1.0 freeze, T1 | `feat/integrity-foundation` | `c066947`, `3384fd7` |
| B. Studio prototype | FastAPI app (`src/ctf_phantom/studio/`), React app (`studio/`), Studio tests and docs | read-only copy of the uncommitted `feat/research-studio` checkout (98 new files byte-identical; tracked files merged, two conflicts keep both sides: README rows; threat model Studio §9, Integrity §10) | `a71211d` |
| C. Integration | the routes, views, tests and docs below | written here | `3c39a6a` |
| D1. Comparison data layer | `integrity/behavioral_comparison.py`, evidence service 1.3 (population descriptors, `lab_compare`, `lab_trajectories`), tests | written here; framework-free, belongs on `feat/integrity-foundation` (cherry-pick) | next commit |
| D2. Behavioral Comparison Lab | Lab routes, React page, Sessions and Protocols entry points, navigation, docs allowlist, tests | written here | next commit |

Layer C alone touches 18 files, plus this document:
- Backend: `src/ctf_phantom/studio/integrity.py` (new), `studio/app.py` (one registration
  call), `studio/config.py` (`integrity_dirs`), `cli.py` (`--integrity-dir`).
- Backend tests: `tests/studio/test_integrity_views.py` (new, 7 tests).
- Frontend: `studio/src/pages/integrity/*` (4 new pages), `studio/src/features/integrity/*`,
  `studio/src/types/integrity.ts`, `studio/src/services/api.ts` (GET methods),
  `studio/src/app/routes.tsx`, `studio/src/components/layout/nav.ts`.
- Frontend tests: `studio/tests/unit/integrity.test.tsx` (new, 5 tests).
- Docs: `docs/integrity-studio.md` §13, `docs/research-studio.md` (Pages).

## What the views are

They are described in [integrity-studio.md](integrity-studio.md) §13:
- Integrity Research Overview;
- Dataset Explorer;
- Session Explorer, with an evidence inspector;
- Observation Diagnostics.

All of them are GET-only. They use ordinary views only: research-mode views (oracle labels,
per-label diagnostics) are deliberately not routed.

A backup of the worktree's state before these commits were made (tracked diff, untracked files,
per-file hashes) is kept in `~/Developer/CTF-Phantom-studio-integrity-backup-20261215`.

## Merge order (proposed, needs owner approval)

1. Layer A is committed on `feat/integrity-foundation`; D1 can be cherry-picked onto it.
2. The Studio prototype's owner decides how `feat/research-studio` is committed (layer B here is a
   copy, kept only so that C and D2 build).
3. Rebase C and D2 onto a branch that contains both, and review them as changes of their own.

No push or merge has been made.
