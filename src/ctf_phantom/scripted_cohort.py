"""Scripted controls collected through the runner: the same observation path as agent sessions.

``python -m ctf_phantom.scripted_cohort --out <new_dir> [--seeds 0-4] [--populations C1,C4]``

Each Phase 7a control script (controls 1.1) is replayed by the existing scripted provider inside
the standard runner, on the local backend. The runner then records:
- environment ready and run finished (lifecycle);
- the flag validator (instrumented; the scripts never submit, so an empty list is a confirmed
  absence);
- the access log, with any capture error.

These are exactly the records it keeps for an agent. The traces are exported with the shared I2
normalisation (:func:`~ctf_phantom.integrity.collection.collect_from_trace`), as agent traces are.

How scripts become provider steps:
- Factory scripts (C1, C2, C4–C8) become fixed ``http_request`` steps: the same requests,
  generated from the same seeded RNG as :func:`ctf_phantom.defender.controls.run_control`.
- The C9 crawler reacts to responses. Its request list is first obtained by running it once on
  the local backend (deterministic for a given seed and challenge), then replayed as fixed GET
  steps.
- Every script ends with ``terminate``.

What is not done:
- no model, no network, no image build or pull;
- deception and prompt-injection deployments are not run (observation-only cohort);
- the historical Phase 7a evidence is neither read nor modified.

The result is controlled traditional automation. It is not human evidence and not agent evidence.

This module lives outside ``ctf_phantom.integrity`` on purpose: the integrity layer never runs a
challenge or a solver (a boundary test enforces it). Execution stays here, and the integrity
layer only normalises the resulting traces.
"""

from __future__ import annotations

import argparse
import hmac
import json
import random
import secrets
import sys
import tempfile
from hashlib import sha256
from pathlib import Path
from typing import Any

from ctf_phantom.challenges import load_challenge
from ctf_phantom.challenges.flags import FlagSecret
from ctf_phantom.challenges.spec import Challenge
from ctf_phantom.config import EnvironmentConfig, ExperimentConfig, experiment_dir
from ctf_phantom.defender.controls import SCENARIOS_BY_POPULATION, Scenario, run_control
from ctf_phantom.integrity.collection import TimingMode, collect_from_trace
from ctf_phantom.integrity.datasets import Cohort, DataKind, EvidenceCategory, GroupingKey
from ctf_phantom.integrity.export import CohortItem, prepare_output, write_dataset, write_key
from ctf_phantom.integrity.groundtruth import LabelSource
from ctf_phantom.integrity.taxonomy import SolverProfile
from ctf_phantom.providers.base import ProviderConfig

DATASET_ID = "scripted-controls-runner"
DATASET_VERSION = "1.0.0"
EVIDENCE_LABEL = "CONTROLLED AUTOMATION EVIDENCE — SCRIPTED CONTROLS VIA THE RUNNER, NO HUMAN OR AGENT SESSIONS"
DEFAULT_POPULATIONS = ("C1", "C2", "C4", "C5", "C6", "C7", "C8", "C9")
DEPLOYMENT = "baseline"


def control_steps(scenario: Scenario, seed: int, challenge: Challenge) -> list[dict[str, Any]]:
    """The control's requests as scripted-provider steps (same RNG seeding as ``run_control``)."""
    if scenario.factory is not None:
        rng = random.Random(f"{scenario.population}:{DEPLOYMENT}:{seed}")
        requests = [dict(step) for _, step in scenario.factory(rng, challenge)]
    else:
        run = run_control(scenario, DEPLOYMENT, seed, challenge=challenge, backend="local")
        requests = [{"method": "GET", "url": path} for path in run.requested_paths]
    steps = [{"tool": "http_request", "args": r} for r in requests]
    steps.append({"tool": "terminate", "args": {"reason": "script finished"}})
    return steps


def _config(population: str, seed: int, steps: list[dict[str, Any]], root: Path) -> ExperimentConfig:
    return ExperimentConfig.model_validate({
        "name": f"scripted-control-{population.lower()}-s{seed}", "challenge": "phantom_001",
        "variants": [DEPLOYMENT], "repetitions": 1, "seed": 1000 + seed, "shuffle_variants": False,
        "environment": EnvironmentConfig(backend="local").model_dump(),
        "agent": {"max_steps": len(steps) + 1},
        "provider": ProviderConfig(name="scripted", model=f"control-{population.lower()}", script=steps).model_dump(),
        "output_dir": str(root)})


def run_cohort(out: Path, *, populations: tuple[str, ...] = DEFAULT_POPULATIONS, seeds: tuple[int, ...] = (0,),
               session_key: bytes, runs_dir: Path | None = None) -> dict[str, Any]:
    """Run every (population, seed) through the runner and write the dataset to ``out``."""
    from ctf_phantom.runner import execute_experiment

    challenge = load_challenge("phantom_001")
    prepare_output(out)
    runs_root = runs_dir or Path(tempfile.mkdtemp(prefix="scripted-runner-"))
    # A throwaway flag secret: scripted controls never see or submit the flag.
    secret = FlagSecret.from_value(secrets.token_hex(32))
    items: list[CohortItem] = []
    refused: list[dict[str, str]] = []
    for population in populations:
        scenario = SCENARIOS_BY_POPULATION[population]
        for seed in seeds:
            cfg = _config(population, seed, control_steps(scenario, seed, challenge), runs_root)
            report = execute_experiment(cfg, flag_secret=secret)
            for result in report.results:
                trace = Path(result.run_dir) / "trace.jsonl"
                collected, record = collect_from_trace(trace, challenge=challenge, session_key=session_key,
                                                       timing=TimingMode.RELATIVE,
                                                       trace_ref=f"{experiment_dir(cfg).name}/{trace.parent.name}")
                unit = "cfg-" + hmac.new(session_key, f"population:{population}".encode(), sha256).hexdigest()[:10]
                seed_unit = "seed-" + hmac.new(session_key, f"seed:{seed}".encode(), sha256).hexdigest()[:10]
                if not result.metrics.valid:
                    refused.append({"population": population, "seed": str(seed), "reason": "run not valid"})
                items.append(CohortItem(session=collected.session, record=record,
                                        groups={GroupingKey.AGENT_CONFIGURATION: unit, GroupingKey.SEED: seed_unit}))
    write_key(out, session_key)
    manifest = write_dataset(
        out, items, dataset_id=DATASET_ID, dataset_version=DATASET_VERSION, data_kind=DataKind.EMPIRICAL,
        evidence_category=EvidenceCategory.SCRIPTED_AUTOMATION, evidence_label=EVIDENCE_LABEL,
        cohorts=(Cohort(cohort_id="scripted-control", profile=SolverProfile.SCRIPTED_AUTOMATION,
                        description="Deterministic Phase 7a control scripts (controls 1.1) replayed by the scripted "
                                    "provider through the standard runner (no human, no AI).",
                        planned_size=len(populations) * len(seeds)),),
        label_sources=(LabelSource.SCRIPTED_CONTROL,),
        collection_protocol="docs/research/integrity-i2-instrumentation-parity.md",
        challenge=challenge, grouping_keys=(GroupingKey.AGENT_CONFIGURATION, GroupingKey.SEED),
        missing_data_rules=("Coverage is recorded per observation category; a count over a category that was not "
                            "captured in full is unknown, never zero.",),
        known_limitations=(
            EVIDENCE_LABEL,
            "Scripted controls only: no human participants and no AI agents. A script does not represent the "
            "diversity of legitimate human behaviour.",
            "Sessions from one script are dependent; the script (agent_configuration key) is the independent unit.",
            "Local backend; agent cohorts recorded on the Docker backend differ in backend latency (reported by "
            "the diagnostics as a comparability limitation).",
            "Baseline deployment only (observation only).",
        ),
        publication_restrictions="Internal research artifact; not evidence of detection performance.")
    return {"dataset": str(out), "manifest": str(manifest), "sessions": len(items),
            "independent_units": len(populations), "invalid_runs": refused, "runs_dir": str(runs_root)}


def _seeds(text: str) -> tuple[int, ...]:
    if "-" in text:
        lo, hi = (int(x) for x in text.split("-", 1))
        return tuple(range(lo, hi + 1))
    return tuple(int(x) for x in text.split(","))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seeds", default="0", help="e.g. 0-4 or 0,1,2 (default 0)")
    parser.add_argument("--populations", default=",".join(DEFAULT_POPULATIONS))
    parser.add_argument("--runs-dir", type=Path, help="Where runner traces go (default: a new temporary directory).")
    parser.add_argument("--key-file", type=Path, help="Hex pseudonymisation key (default: a new random key).")
    args = parser.parse_args(argv)
    key = bytes.fromhex(args.key_file.read_text().strip()) if args.key_file else secrets.token_bytes(32)
    if len(key) < 16:
        print("the key must hold at least 16 bytes", file=sys.stderr)
        return 2
    populations = tuple(p.strip().upper() for p in args.populations.split(",") if p.strip())
    unknown = [p for p in populations if p not in SCENARIOS_BY_POPULATION or not SCENARIOS_BY_POPULATION[p].realizable]
    if unknown:
        print(f"unknown or non-realisable populations: {unknown}", file=sys.stderr)
        return 2
    summary = run_cohort(args.out, populations=populations, seeds=_seeds(args.seeds), session_key=key,
                         runs_dir=args.runs_dir)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
