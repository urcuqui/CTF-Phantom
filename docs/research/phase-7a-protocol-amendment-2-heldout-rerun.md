# Protocol v1.0, Amendment 2: void held-out run v1 and repeat it (pre-execution)

Date: 2026-12-09.
Amends: [protocol v1.0](phase-7a-detector-evaluation-protocol.md), registered at `e9fbdd1`.
Follows: [Amendment 1](phase-7a-protocol-amendment-1-c10.md) at `910c325`.

Freeze status: **FROZEN** (pre-execution for run v2). The text is fixed at the commit that adds
this file, and run v2 starts only from that commit.

Review status: **NOT REVIEWED**. No independent human review took place before execution. This
amendment changes no definition of detectors, thresholds, populations, deployments, seeds,
sample sizes or analyses. It is procedural: it records a defect, voids a run, and repeats the
registered run.

## 1. What happened

- **Run v1:** held-out run v1 (`results/phase7a_heldout_controls_v1`, git `910c325`) executed
  the registered v1.0 cells: C1, C2 and C4–C9, 14 cells × seeds 1000–1019 = 280 executions,
  Docker, image parity verified.
- **Defect:** a runner defect gave every execution the same `stream_ref`, so raw logs and
  detector inputs were overwritten and only 1 of 280 survived. Details are in that directory's
  `VOID.md`.
- **Positive-control check:** it failed, so under Section 16 the run is void as a software
  defect.

## 2. What was seen of v1 outcomes (disclosure)

While diagnosing, the following v1 information was seen:
- the collapsed analysis table (0 firings in every cell, which is an artefact);
- the execution-time decision records: 40 `decoy_signal` firings and 32 `auth_sequence`
  firings in total, in execution order;
- one surviving C9 detector input.

None of this changes any definition: detectors, thresholds, controls and analyses stay as
registered. These outcomes are also what the development runs predicted for the scripted
positive controls.

## 3. Changes (code only, no definitions)

- `exploration.control_streams`: the stream label is
  `ctl:{backend}:{population}:{deployment}:{seed}`, still hashed with the evaluation key, instead
  of the list index. Development stream refs therefore change value, but stay opaque.
- `heldout.run`: refuses to write when a `stream_ref` repeats or its evidence file already
  exists.
- `heldout.analyze` checks:
  - unique refs;
  - complete evidence files;
  - one decision per detector per stream (no duplicates).

  Missing evidence becomes an exclusion reason instead of an error.
- Regression tests cover these checks.

## 4. Repeat run v2

- Output: `results/phase7a_heldout_controls_v2`. Run v1 is kept unmodified, apart from its
  `VOID.md`.
- **Same registered cells and seeds: 1000–1019.**
  - Section 15's "restart with new seeds" refers to cells that fail data-quality gates. In v1
    every execution passed the gates; the failure was in evidence storage.
  - The registry (Section 9) fixes seeds 1000–1019.
  - No definition can be adjusted in response to v1, because none is changed.
  - **Alternative a reviewer may prefer:** seeds 1020–1039 as an additional replication. It is
    not run here.
- C10 stays excluded from held-out execution (Amendment 1 not reviewed).

## 5. Validity statement for v2

Run v2 is the registered v1.0 held-out evaluation of scripted non-agent controls, repeated once
after a disclosed storage defect. A reader who regards the v1 disclosure in Section 2 as
compromising should treat v2 as **replication-grade, not first-look** evidence.
