# Development changeset: integrity evidence views in Research Studio

Status: **uncommitted development changeset**. Not pushed, not merged, not reviewed. It exists so
that the integrity views can be built and tested inside the real Studio without touching the
Studio prototype's own checkout.

## Layers

The branch `feat/studio-integrity-evidence` (worktree `CTF-Phantom-studio-integrity`) starts at
`7f2e421` (I2, on `feat/integrity-foundation`). It holds three layers, kept separable:

| Layer | Content | Source | State in the worktree |
|---|---|---|---|
| A. I3 work | Docker-matched scripted controls, diagnostics 2.0, I3a characterisation, timing decomposition, evidence service 1.2, docs | the uncommitted I3 changes in `CTF-Phantom-integrity` | staged |
| B. Studio prototype | FastAPI app (`src/ctf_phantom/studio/`), React app (`studio/`), Studio tests and docs | read-only copy of the uncommitted `feat/research-studio` checkout. Tracked files applied with a 3-way merge; two conflicts were resolved by keeping both sides (README rows; threat model: Studio §9, then Integrity §10) | tracked part staged; new files untracked |
| C. Integration | the routes, views, tests and docs below | written here | unstaged |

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

## Merge order (proposed, needs owner approval)

1. Review and commit the I3 work on `feat/integrity-foundation` (layer A).
2. Review and commit the Studio prototype on `feat/research-studio` (layer B), as its owner
   decides.
3. Rebase layer C onto a branch that contains both, and review it as a small change of its own.

None of these steps has been taken.
