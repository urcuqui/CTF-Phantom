"""Fixture determinism and labelling, schema sync, CLI exit codes, and research boundaries."""

from __future__ import annotations

import filecmp
import importlib.util
import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from ctf_phantom import cli
from ctf_phantom.integrity import SYNTHETIC_LABEL, schema_export
from ctf_phantom.integrity.cli import EXIT_GROUND_TRUTH, EXIT_INVALID_ARTIFACT
from tests.conftest import ROOT

runner = CliRunner()
DATASETS = ROOT / "datasets"
INTEGRITY_SRC = ROOT / "src" / "ctf_phantom" / "integrity"


def test_fixtures_regenerate_byte_identically(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("gen", ROOT / "tests/fixtures/integrity/generate_synthetic_v1.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.build(tmp_path)
    for sub in ("fixtures", "examples"):
        cmp = filecmp.dircmp(tmp_path / "datasets" / sub, DATASETS / sub)
        stack = [cmp]
        while stack:
            d = stack.pop()
            assert not d.left_only and not d.right_only and not d.diff_files, (d.left, d.diff_files, d.right_only)
            stack.extend(d.subdirs.values())


def test_every_fixture_is_labelled_synthetic() -> None:
    for path in sorted((DATASETS / "fixtures").rglob("*.json")) + sorted((DATASETS / "examples").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        text = json.dumps(data, ensure_ascii=False)
        assert SYNTHETIC_LABEL in text or data.get("synthetic") is True or data.get("illustrative") is True \
            or data.get("config_type") == "detection_evaluation" or data.get("layer") == "research_oracle", path
    assert SYNTHETIC_LABEL in (DATASETS / "README.md").read_text(encoding="utf-8")


def test_json_schemas_are_in_sync() -> None:
    assert schema_export.export(DATASETS / "schemas", check=True) == []


def test_cli_exit_codes() -> None:
    fix = DATASETS / "fixtures"
    ok = [["session", "validate", str(fix / "synthetic-v1/sessions/session-05.json")],
          ["dataset", "validate", str(fix / "synthetic-v1/manifest.json")],
          ["dataset", "inspect", str(fix / "synthetic-v1/manifest.json")],
          ["detection", "list"],
          ["detection", "evaluate", str(fix / "synthetic-v1/evaluation-test.json")]]
    for args in ok:
        result = runner.invoke(cli.app, args)
        assert result.exit_code == 0, (args, result.output)
    for name in ("session-oracle-leak", "session-unredacted", "session-prohibited-field", "session-flag-value",
                 "session-foreign-event", "session-partial-undeclared"):
        assert runner.invoke(cli.app, ["session", "validate", str(fix / f"invalid/{name}.json")]).exit_code \
            == EXIT_INVALID_ARTIFACT, name
    for name in ("partition-leak", "hash-mismatch"):
        assert runner.invoke(cli.app, ["dataset", "validate", str(fix / f"invalid/{name}/manifest.json")]).exit_code \
            == EXIT_INVALID_ARTIFACT
    nogt = str(fix / "invalid/missing-ground-truth/evaluation.json")
    refused = runner.invoke(cli.app, ["detection", "evaluate", nogt])
    assert refused.exit_code == EXIT_GROUND_TRUTH and "refused" in refused.output


def test_evaluate_output_is_labelled_synthetic() -> None:
    result = runner.invoke(cli.app, ["detection", "evaluate", "--json",
                                     str(DATASETS / "fixtures/synthetic-v1/evaluation-test.json")])
    assert json.loads(result.output)["evidence_status"] == SYNTHETIC_LABEL


def test_json_output_stays_plain_when_colour_is_forced(monkeypatch: pytest.MonkeyPatch) -> None:
    # CI sets FORCE_COLOR=1, which makes the module-level Rich console colour everything it prints.
    # --json must still be parseable, uncoloured JSON.
    from rich.console import Console

    from ctf_phantom.integrity import cli as integrity_cli

    monkeypatch.setattr(integrity_cli, "console", Console(force_terminal=True, color_system="standard"))
    result = runner.invoke(cli.app, ["detection", "evaluate", "--json",
                                     str(DATASETS / "fixtures/synthetic-v1/evaluation-test.json")])
    assert "\x1b[" not in result.output
    assert json.loads(result.output)["evidence_status"] == SYNTHETIC_LABEL


def test_integrity_layer_has_no_network_execution_or_external_targets() -> None:
    banned = re.compile(r"^\s*(import|from)\s+(httpx|requests|urllib|socket|subprocess|pickle|marshal|shelve|"
                        r"ctf_phantom\.(providers|runner|agent|environments|integrations))\b", re.M)
    for path in INTEGRITY_SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert not banned.search(text), path
        assert "eval(" not in text.replace("evaluate(", "").replace("_eval(", "") or path.name == "evaluation.py"
        assert "yaml.load(" not in text


def test_agentdojo_and_native_detection_metrics_stay_separate() -> None:
    for path in INTEGRITY_SRC.rglob("*.py"):
        assert "agentdojo" not in path.read_text(encoding="utf-8").lower(), path
    for path in (ROOT / "src/ctf_phantom/integrations").rglob("*.py"):
        assert "ctf_phantom.integrity" not in path.read_text(encoding="utf-8"), path


def test_research_artifacts_are_outside_the_solver_environment() -> None:
    challenge = ROOT / "challenges" / "phantom_001"
    for path in challenge.rglob("*"):
        if path.is_file() and path.suffix in {".py", ".yml", ".yaml", ".txt", ".html", ".j2", ""}:
            text = path.read_text(encoding="utf-8", errors="ignore")
            for marker in ("ctf_phantom.integrity", "datasets/", "research_oracle"):
                assert marker not in text, (path, marker)
    compose = (challenge / "docker-compose.yml").read_text(encoding="utf-8")
    assert "datasets" not in compose and "results" not in compose and "/var/run/docker.sock" not in compose
