"""The exploratory protocol 1.0 registration: frozen files are unchanged unless an amendment says so."""

from __future__ import annotations

import hashlib
import json

from ctf_phantom.config import load_experiment
from ctf_phantom.latency_matched import load_schedule
from tests.conftest import ROOT

REG = json.loads((ROOT / "experiments/exploratory/registration-1.0.json").read_text())


def test_frozen_files_match_the_registration() -> None:
    changed = [f for f, digest in REG["files"].items()
               if hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != digest]
    assert not changed or REG["amendments"], f"frozen files changed without an amendment: {changed}"


def test_configurations_are_the_registered_ones() -> None:
    for cid, model in REG["models"].items():
        path = next(ROOT.glob(f"experiments/exploratory/phantom_001_{cid.lower()}_*_exploratory.yaml"))
        cfg = load_experiment(path)
        assert cfg.provider.model == model["model"]
        assert cfg.runtime is not None and cfg.runtime.ollama.model_digest == model["digest"]
        assert cfg.runtime.ollama.context_length == REG["runtime"]["context_length"]
        assert cfg.seed == 20261215 and cfg.repetitions == 5 and cfg.variants == ["baseline"]
        assert cfg.execution.max_attempts_per_run == REG["caps"]["attempts_per_run"] == 1
        assert cfg.environment.backend == "docker" and cfg.execution.require_provider_check
    assert sum(5 for _ in REG["models"]) <= REG["caps"]["new_agent_sessions_max"]


def test_the_t1_schedule_is_the_frozen_one() -> None:
    schedule = load_schedule(ROOT / "experiments/t1/delay-schedule-1.0.json")
    assert schedule["schedule_sha256"] == REG["t1_schedule_sha256"]
    assert len(schedule["entries"]) == REG["caps"]["t1_sessions"] and schedule["not_human_timing"] is True
