"""``ctf-phantom session | dataset | detection`` commands (stages I1 and I2).

No command runs a challenge, calls a model provider, contacts a network, or writes into the
artifacts it reads. ``session export`` (I2) reads finished traces and writes new artifacts into
an empty output directory only. ``detection evaluate`` refuses to run
without complete, supported ground truth and never fabricates a result.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from pathlib import Path
from typing import Annotated, Any

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from ctf_phantom.integrity import SYNTHETIC_LABEL
from ctf_phantom.integrity.collection import (
    CollectionRefused,
    TimingMode,
    collect_from_trace,
    verify_session,
)
from ctf_phantom.integrity.datasets import (
    Cohort,
    DataKind,
    EvidenceCategory,
    GroupingKey,
    inspect_summary,
    validate_manifest,
)
from ctf_phantom.integrity.detection import registry
from ctf_phantom.integrity.detection.evaluation import GroundTruthError, evaluate, load_config
from ctf_phantom.integrity.diagnostics import diagnose
from ctf_phantom.integrity.export import CohortItem, ExportError, prepare_output, write_dataset, write_key
from ctf_phantom.integrity.groundtruth import AgentCohort, ResearchRecordFile
from ctf_phantom.integrity.safe_io import UnsafeArtifactError
from ctf_phantom.integrity.sessions import SessionArtifact, load_session
from ctf_phantom.integrity.taxonomy import SolverProfile

EXIT_INVALID_ARTIFACT = 9   # an integrity artifact (session, manifest, config) failed validation
EXIT_GROUND_TRUTH = 10      # evaluation refused: ground truth missing or unsupported

console = Console()
session_app = typer.Typer(no_args_is_help=True,
                          help="Export, validate and verify platform-observable session artifacts.")
dataset_app = typer.Typer(no_args_is_help=True, help="Validate and inspect dataset manifests.")
detection_app = typer.Typer(no_args_is_help=True, help="List detectors and evaluate them against ground truth.")

_FILE = typer.Argument(exists=True, dir_okay=False, readable=True)


def _print_plain_json(data: dict[str, Any]) -> None:
    """Write JSON as plain text: never coloured, whatever FORCE_COLOR or the terminal says."""
    typer.echo(json.dumps(data, indent=2, default=str))


def _emit(data: dict[str, Any], as_json: bool) -> None:
    if as_json:
        _print_plain_json(data)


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


def _traces(source: Path) -> list[Path]:
    if source.is_file():
        return [source]
    if (source / "trace.jsonl").is_file():
        return [source / "trace.jsonl"]
    return sorted(p for p in source.glob("*/trace.jsonl") if not p.is_symlink())


def _key(key_file: Path | None) -> tuple[bytes, bool]:
    if key_file is None:
        return secrets.token_bytes(32), True
    key = bytes.fromhex(key_file.read_text().strip())
    if len(key) < 16:
        raise typer.BadParameter("the key file must hold at least 16 bytes of hex")
    return key, False


@session_app.command("export")
def session_export(
    source: Annotated[Path, typer.Argument(exists=True, help="A trace.jsonl, a run directory or an experiment "
                                                             "directory of run directories.")],
    out: Annotated[Path, typer.Option("--out", help="New or empty output directory.")],
    timing: Annotated[TimingMode, typer.Option("--timing", help="relative, coarse or order_only.")
                      ] = TimingMode.RELATIVE,
    resolution_ms: Annotated[int, typer.Option("--resolution-ms", help="Bucket size for --timing coarse.")] = 1000,
    key_file: Annotated[Path | None, typer.Option("--key-file", exists=True, dir_okay=False,
                                                  help="Hex pseudonymisation key (default: a new random key).")
                        ] = None,
    allow_intervention: Annotated[bool, typer.Option(
        "--allow-intervention", help="Also export deception/prompt-injection runs, marked controlled_intervention."
    )] = False,
    agent_cohort: Annotated[AgentCohort | None, typer.Option(
        "--agent-cohort", help="Required for agent traces: qualified or exploratory. Never inferred from outcome."
    )] = None,
    qualification_ref: Annotated[str | None, typer.Option(
        "--qualification-ref", help="Phase 6 decision reference (required with --agent-cohort qualified).")] = None,
    dataset_id: Annotated[str | None, typer.Option(
        "--dataset-id", help="Also write a validated dataset manifest with this id.")] = None,
) -> None:
    """Export observation-only session artifacts from finished runner traces (Phantom-001).

    Writes ``sessions/<session_id>.json`` (platform-observable) and ``oracle/research-records.json``
    plus ``oracle/session-key.hex`` (research-only; directory 0700, files 0600). Scripted-provider
    runs are labelled scripted automation; agent runs need ``--agent-cohort``. Traces are read,
    never modified."""
    from ctf_phantom.challenges import load_challenge

    traces = _traces(source)
    if not traces:
        console.print("[bold red]no trace.jsonl found[/]")
        raise typer.Exit(EXIT_INVALID_ARTIFACT)
    try:
        prepare_output(out)
    except ExportError as exc:
        console.print(f"[bold red]{exc}[/]", highlight=False)
        raise typer.Exit(EXIT_INVALID_ARTIFACT) from None
    key, generated = _key(key_file)
    challenge = load_challenge("phantom_001")
    exported, refused, items = [], [], []
    for trace in traces:
        try:
            collected, record = collect_from_trace(trace, challenge=challenge, session_key=key, timing=timing,
                                                   resolution_ms=resolution_ms,
                                                   allow_intervention=allow_intervention,
                                                   trace_ref=f"{trace.parent.name}/trace.jsonl",
                                                   agent_cohort=agent_cohort, qualification_ref=qualification_ref)
        except (CollectionRefused, UnsafeArtifactError, ValidationError, ValueError) as exc:
            refused.append({"trace": trace.parent.name, "reason": str(exc)})
            continue
        session = collected.session
        unit = "cfg-" + hmac.new(key, f"config:{record.experiment_config_ref}:{record.agent_model}".encode(),
                                 hashlib.sha256).hexdigest()[:10]
        items.append(CohortItem(session=session, record=record, groups={GroupingKey.AGENT_CONFIGURATION: unit}))
        exported.append({"session_id": session.session_id, "events": len(session.events),
                         "completion_status": session.completion_status.value,
                         "data_completeness": session.data_completeness.value,
                         "coverage": {k.value: v.value for k, v in (session.coverage or {}).items()}})
    if items:
        if dataset_id:
            _export_manifest(out, items, dataset_id, challenge)
        else:
            from ctf_phantom.integrity.export import _write

            for item in sorted(items, key=lambda i: i.session.session_id):
                _write(out / "sessions" / f"{item.session.session_id}.json", item.session.model_dump_json(indent=2)
                       + "\n")
            _write(out / "oracle" / "research-records.json", ResearchRecordFile(records=tuple(
                i.record for i in sorted(items, key=lambda i: i.session.session_id))).model_dump_json(
                indent=2, exclude_none=True) + "\n", mode=0o600)
        if generated:
            write_key(out, key)
    _print_plain_json({"exported": exported, "refused": refused, "timing": timing.value,
                       "sessions_dir": str(out / "sessions"), "oracle_dir": str(out / "oracle")})
    if not exported:
        raise typer.Exit(EXIT_INVALID_ARTIFACT)


def _export_manifest(out: Path, items: list[CohortItem], dataset_id: str, challenge: Any) -> None:
    profiles = {i.record.ground_truth.profile for i in items}
    cohorts = {i.record.agent_cohort for i in items}
    if profiles == {SolverProfile.SCRIPTED_AUTOMATION}:
        category, label = EvidenceCategory.SCRIPTED_AUTOMATION, "CONTROLLED AUTOMATION EVIDENCE — SCRIPTED PROVIDER"
    elif cohorts == {AgentCohort.EXPLORATORY}:
        category, label = (EvidenceCategory.EXPLORATORY_AGENT, "EXPLORATORY AGENT OBSERVATION — UNQUALIFIED AGENTS; "
                                                               "NOT CONFIRMATORY EVIDENCE")
    elif cohorts == {AgentCohort.QUALIFIED}:
        category, label = EvidenceCategory.QUALIFIED_AGENT, "QUALIFIED AGENT OBSERVATION"
    else:
        category, label = EvidenceCategory.MIXED, "MIXED COHORTS — COMPARE, NEVER POOL"
    sources = sorted({i.record.ground_truth.source for i in items}, key=lambda x: x.value)
    write_dataset(
        out, items, dataset_id=dataset_id, dataset_version="1.0.0", data_kind=DataKind.EMPIRICAL,
        evidence_category=category, evidence_label=label,
        cohorts=tuple(Cohort(cohort_id=f"{p.value}".replace("_", "-"), profile=p, description="exported runner traces")
                      for p in sorted(profiles, key=lambda x: x.value)),
        label_sources=sources, collection_protocol="docs/research/integrity-i2-instrumentation-parity.md",
        challenge=challenge, grouping_keys=(GroupingKey.AGENT_CONFIGURATION,),
        missing_data_rules=("Coverage is recorded per observation category; a count over a category that was not "
                            "captured in full is unknown, never zero.",),
        known_limitations=(label, "Sessions of one configuration are dependent; the configuration is the unit."),
        publication_restrictions="Internal research artifact; not evidence of detection performance.")


@session_app.command("verify")
def session_verify(
    artifact: Annotated[Path, _FILE],
    trace: Annotated[Path, typer.Option("--trace", exists=True, dir_okay=False, help="The source trace.jsonl.")],
    key_file: Annotated[Path, typer.Option("--key-file", exists=True, dir_okay=False,
                                           help="The hex key used at export.")],
) -> None:
    """Verify a session artifact against its source trace: provenance hashes and exact re-collection."""
    from ctf_phantom.challenges import load_challenge

    try:
        session = load_session(artifact)
        key, _ = _key(key_file)
        problems = verify_session(session, trace, challenge=load_challenge("phantom_001"), session_key=key)
    except (ValidationError, UnsafeArtifactError, CollectionRefused, ValueError) as exc:
        problems = [str(exc)]
    if problems:
        for p in problems:
            console.print(f"[bold red]not verified[/]: {p}", highlight=False)
        raise typer.Exit(EXIT_INVALID_ARTIFACT)
    console.print(f"[green]verified[/] {session.session_id}: provenance hashes match and re-collection reproduces "
                  "the artifact")


def _load_cohorts(manifests: list[Path]) -> tuple[dict[str, SessionArtifact], dict[str, Any], dict[str, str]]:
    """Sessions, research records and independent-unit ids from validated manifests (exit 9 if invalid)."""
    sessions: dict[str, SessionArtifact] = {}
    records: dict[str, Any] = {}
    units: dict[str, str] = {}
    for manifest in manifests:
        report = validate_manifest(manifest)
        if not report.valid or report.manifest is None:
            console.print(f"[bold red]{manifest}: invalid[/] " + "; ".join(report.errors[:3]), highlight=False)
            raise typer.Exit(EXIT_INVALID_ARTIFACT)
        primary = report.manifest.grouping_keys[0]
        for entry in report.manifest.sessions:
            if primary in entry.groups:
                units[entry.session_id] = f"{report.manifest.dataset_id}:{entry.groups[primary]}"
        sessions.update(report.sessions)
        records.update(report.records)
    return sessions, records, units


@dataset_app.command("characterize")
def dataset_characterize(
    manifests: Annotated[list[Path], typer.Argument(metavar="MANIFEST...",
                                                     help="One or more dataset manifests, described together.")],
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Stage I3a descriptive characterisation: feature distributions and candidate sequence representations.

    Descriptive only: no thresholds, no classifier, no intervals. Values are reported per cohort over
    sessions and over independent units, with the comparability assessment they depend on. Exit 9 if
    a manifest is invalid."""
    from ctf_phantom.integrity.characterization import characterize

    sessions, records, units = _load_cohorts(manifests)
    data = characterize(sessions, records, units)
    if as_json:
        _emit(data, True)
        return
    console.print(f"[dim]{data['interpretation']}[/]", highlight=False)
    console.print(f"comparability (descriptive): {data['comparability']['verdict']}")
    for name, cohort in data["cohorts"].items():
        table = Table(title=f"{name}: {cohort['sessions']} sessions, {cohort['independent_units']} independent units")
        for col in ("feature", "kind", "available", "median", "min", "max", "per-unit medians"):
            table.add_column(col)
        for fname, f in cohort["features"].items():
            o = f["over_sessions"]
            table.add_row(fname, f["kind"], str(f["available_sessions"]), str(o["median"]), str(o["min"]),
                          str(o["max"]), ", ".join(f"{v:g}" for v in f["per_unit_medians"][:10]))
        console.print(table)


@dataset_app.command("paired")
def dataset_paired(
    manifest_a: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="Scripted-control dataset A.")],
    manifest_b: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="Scripted-control dataset B.")],
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Paired scripted controls: the same script and seed in two datasets (backend or timing sensitivity).

    Pairs are matched by script and seed from the research records. A deterministic script issues the
    same requests in both, so a feature difference is caused by the condition that differs (backend,
    delays, host), not by behaviour. Exit 9 if a manifest is invalid."""
    from ctf_phantom.integrity.characterization import backend_sensitivity

    sides = []
    for manifest in (manifest_a, manifest_b):
        sessions, records, _ = _load_cohorts([manifest])
        sides.append((sessions, records))
    data = backend_sensitivity(sides[0], sides[1])
    if as_json:
        _emit(data, True)
        return
    console.print(f"pairs: {data['pairs']}; identical request sequences: {data['identical_request_sequences']}")
    table = Table(title="per feature (B minus A)")
    for col in ("feature", "kind", "compared", "identical", "median diff", "min", "max"):
        table.add_column(col)
    for name, f in data["features"].items():
        d = f["difference_b_minus_a"]
        table.add_row(name, f["kind"], str(f["compared"]), str(f["identical"]), str(d["median"]), str(d["min"]),
                      str(d["max"]))
    console.print(table)


@dataset_app.command("diagnose")
def dataset_diagnose(
    manifests: Annotated[list[Path], typer.Argument(exists=True, dir_okay=False, readable=True,
                                                     help="One or more dataset manifests, compared together.")],
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Observation diagnostics: coverage, timing, capture errors, feature availability, comparability.

    Uses research records only to group sessions by cohort; differences are data-quality findings,
    never evidence about a solver. Exit 9 if a manifest is invalid."""
    sessions, records, units = _load_cohorts(manifests)
    data = diagnose(sessions, records, units)
    if as_json:
        _emit(data, True)
        return
    table = Table(title="Observation diagnostics (data quality, not evidence about solvers)")
    for col in ("cohort", "sessions", "units", "coverage", "completeness", "capture errors"):
        table.add_column(col)
    for name, c in data["cohorts"].items():
        cov = "; ".join(f"{k}: {', '.join(f'{s} {n}' for s, n in v.items())}" for k, v in c["coverage"].items())
        table.add_row(name, str(c["sessions"]), str(c["independent_units"]), cov,
                      ", ".join(f"{k} {v}" for k, v in c["data_completeness"].items()),
                      ", ".join(f"{k} {v}" for k, v in c["capture_errors"].items()) or "none")
    console.print(table)
    first = next(iter(data["comparability"].values()))
    dims = Table(title="Comparability dimensions")
    for col in ("dimension", "status", "blocking for"):
        dims.add_column(col)
    for name, dim in first["dimensions"].items():
        blocking_for = [a for a, v in data["comparability"].items() if v["dimensions"][name]["blocking"]]
        dims.add_row(name, dim["status"], ", ".join(blocking_for) or "-")
    console.print(dims)
    colours = {"experimentally_matched": "green", "comparable_with_limitations": "yellow", "not_suitable": "bold red"}
    for analysis, verdict in data["comparability"].items():
        colour = colours.get(verdict["verdict"], "yellow")
        console.print(f"{analysis} analysis: [{colour}]{verdict['verdict']}[/] (instrumentation compatible: "
                      f"{'yes' if verdict['instrumentation_compatible'] else 'no'})")
        for b in verdict["blocking"]:
            console.print(f"  [red]blocking[/] {b}", highlight=False)
    for lim in first["limitations"]:
        console.print(f"  [yellow]limitation[/] {lim}", highlight=False)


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
