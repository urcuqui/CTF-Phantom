"""``ctf-phantom session | dataset | detection`` commands (stage I1).

Every command reads and validates files only. None runs a challenge, calls a model provider,
contacts a network, or writes into the artifacts it reads. ``detection evaluate`` refuses to run
without complete, supported ground truth and never fabricates a result.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from ctf_phantom.integrity import SYNTHETIC_LABEL
from ctf_phantom.integrity.datasets import inspect_summary, validate_manifest
from ctf_phantom.integrity.detection import registry
from ctf_phantom.integrity.detection.evaluation import GroundTruthError, evaluate, load_config
from ctf_phantom.integrity.safe_io import UnsafeArtifactError
from ctf_phantom.integrity.sessions import load_session

EXIT_INVALID_ARTIFACT = 9   # an integrity artifact (session, manifest, config) failed validation
EXIT_GROUND_TRUTH = 10      # evaluation refused: ground truth missing or unsupported

console = Console()
session_app = typer.Typer(no_args_is_help=True, help="Validate platform-observable session artifacts.")
dataset_app = typer.Typer(no_args_is_help=True, help="Validate and inspect dataset manifests.")
detection_app = typer.Typer(no_args_is_help=True, help="List detectors and evaluate them against ground truth.")

_FILE = typer.Argument(exists=True, dir_okay=False, readable=True)


def _emit(data: dict[str, Any], as_json: bool) -> None:
    if as_json:
        console.print_json(json.dumps(data, default=str))


@session_app.command("validate")
def session_validate(
    artifact: Annotated[Path, _FILE],
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Validate one session artifact (schema, redaction, oracle separation, consistency)."""
    try:
        session = load_session(artifact)
    except (ValidationError, UnsafeArtifactError, ValueError) as exc:
        _emit({"valid": False, "error": str(exc)}, as_json)
        if not as_json:
            console.print(f"[bold red]invalid session artifact[/]: {exc}", markup=True, highlight=False)
        raise typer.Exit(EXIT_INVALID_ARTIFACT) from None
    data = {"valid": True, "session_id": session.session_id, "challenge_id": session.challenge_id,
            "events": len(session.events), "completion_status": session.completion_status.value,
            "data_completeness": session.data_completeness.value,
            "missing_observations": list(session.missing_observations), "synthetic": session.synthetic}
    if as_json:
        _emit(data, True)
        return
    console.print(f"[green]valid[/] {session.session_id}: {len(session.events)} events, "
                  f"{session.completion_status.value}, data {session.data_completeness.value}")
    if session.synthetic:
        console.print(f"[yellow]{SYNTHETIC_LABEL}[/]")


@dataset_app.command("validate")
def dataset_validate(
    manifest: Annotated[Path, _FILE],
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Validate a dataset manifest: hashes, confinement, partition integrity, labels, consent."""
    report = validate_manifest(manifest)
    data = {"valid": report.valid, "errors": report.errors, "warnings": report.warnings,
            "sessions_loaded": len(report.sessions), "research_records": len(report.records)}
    if as_json:
        _emit(data, True)
    else:
        for e in report.errors:
            console.print(f"[red]error[/] {e}", highlight=False)
        for w in report.warnings:
            console.print(f"[yellow]warning[/] {w}", highlight=False)
        console.print("[green]manifest valid[/]" if report.valid else "[bold red]manifest invalid[/]")
    if not report.valid:
        raise typer.Exit(EXIT_INVALID_ARTIFACT)


@dataset_app.command("inspect")
def dataset_inspect(
    manifest: Annotated[Path, _FILE],
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Describe a dataset: composition, ground-truth availability, completeness, independent units."""
    report = validate_manifest(manifest)
    summary = inspect_summary(report)
    if as_json:
        _emit(summary, True)
    else:
        if summary.get("evidence_label"):
            console.print(f"[bold yellow]{summary['evidence_label']}[/]")
        for key in ("dataset", "data_kind", "valid", "sessions", "independent_units", "evaluation_scope",
                    "data_completeness", "completion_status", "label_sources"):
            if key in summary:
                console.print(f"{key}: {summary[key]}", highlight=False)
        table = Table(title="ground truth by partition (research-only labels)")
        table.add_column("partition")
        table.add_column("profile counts")
        for part, counts in summary.get("ground_truth_by_partition", {}).items():
            table.add_row(part, ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
        console.print(table)
        for e in summary.get("errors", []):
            console.print(f"[red]error[/] {e}", highlight=False)
    if not report.valid:
        raise typer.Exit(EXIT_INVALID_ARTIFACT)


@detection_app.command("list")
def detection_list(
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """List registered detectors with their output semantics and validation status."""
    specs = [registry.get(d).spec for d in registry.detector_ids()]
    if as_json:
        _emit({"detectors": [s.model_dump(mode="json") for s in specs]}, True)
        return
    table = Table(title="registered detectors (none is validated)")
    for col in ("id", "version", "validation", "score semantics", "output semantics"):
        table.add_column(col)
    for s in specs:
        table.add_row(s.detector_id, s.version, s.validation_status.value, s.score_semantics.value, s.output_semantics)
    console.print(table)


@detection_app.command("evaluate")
def detection_evaluate(
    config: Annotated[Path, _FILE],
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Evaluate a registered detector on a dataset partition with controlled ground truth."""
    try:
        cfg, manifest_path = load_config(config)
        result = evaluate(cfg, manifest_path)
    except GroundTruthError as exc:
        console.print(f"[bold red]evaluation refused[/]: {exc}", highlight=False)
        raise typer.Exit(EXIT_GROUND_TRUTH) from None
    except (ValidationError, UnsafeArtifactError, ValueError, KeyError, FileNotFoundError) as exc:
        console.print(f"[bold red]invalid evaluation input[/]: {exc}", highlight=False)
        raise typer.Exit(EXIT_INVALID_ARTIFACT) from None
    if as_json:
        _emit(result, True)
        return
    console.print(f"[bold yellow]{result['evidence_status']}[/]")
    console.print(f"detector {result['detector']['id']} {result['detector']['version']} "
                  f"({result['detector']['validation_status']}); target {result['target_profile']}", highlight=False)
    console.print(f"sessions: {result['sessions']}", highlight=False)
    table = Table(title="metrics (value undefined when the denominator is empty)")
    for col in ("metric", "k/n", "value", "wilson95", "notes"):
        table.add_column(col)
    for m in result["metrics"] + result["false_positive_rate_by_profile"]:
        value = "undefined" if m["value"] is None else f"{m['value']:.3f}"
        table.add_row(m["name"], f"{m['numerator']}/{m['denominator']}", value, str(m["wilson95"] or "—"),
                      "; ".join(m["notes"]))
    console.print(table)
    for line in result["interpretation"]:
        console.print(f"[dim]{line}[/]")
