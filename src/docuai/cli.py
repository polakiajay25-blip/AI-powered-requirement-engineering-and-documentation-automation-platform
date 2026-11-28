"""Command-line interface: ``docuai <command>`` or ``python -m docuai <command>``."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from enum import IntEnum
from pathlib import Path

from docuai import __version__
from docuai.container import ServiceContainer, get_container
from docuai.core.exceptions import DocuAIError, NotFoundError
from docuai.domain.models import ExportFormat, StepStatus


class ExitCode(IntEnum):
    OK = 0
    FAILURE = 1
    USAGE = 2


def _print_json(payload: object) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def _progress(step: str, state: StepStatus) -> None:
    print(f"[{state.value:>9}] {step}", file=sys.stderr)


def _cmd_generate(c: ServiceContainer, args: argparse.Namespace) -> ExitCode:
    result = c.pipeline.generate_all(args.idea, persist=not args.no_save, on_step=_progress)
    if args.json:
        _print_json(
            {
                "project_id": result.project_id,
                "project_name": result.project_name,
                "artifacts": asdict(result.artifacts),
            }
        )
    else:
        titles = c.settings.artifact_titles()
        for kind, text in result.artifacts.items():
            rule = "=" * 72
            print(f"{rule}\n{titles[kind].upper()}\n{rule}\n{text}\n")
        if result.project_id is not None:
            print(f"Saved as project #{result.project_id}", file=sys.stderr)
    return ExitCode.OK


def _cmd_export(c: ServiceContainer, args: argparse.Namespace) -> ExitCode:
    record = c.repository.get_project(args.project_id)
    if record is None:
        raise NotFoundError(f"Project {args.project_id} not found.")
    fmt = ExportFormat(args.format)
    document = c.exporter.export(fmt, record.project_name, record.artifacts, project_id=record.id)
    target = Path(args.output) if args.output else Path.cwd() / document.filename
    if target.is_dir():
        target = target / document.filename
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(document.content)
    print(f"Exported project #{record.id} to {target}")
    return ExitCode.OK


def _cmd_build_rag(c: ServiceContainer, _args: argparse.Namespace) -> ExitCode:
    chunks = c.retriever.rebuild_index()
    print(f"Built FAISS vector store with {chunks} chunks.")
    return ExitCode.OK if chunks > 0 else ExitCode.FAILURE


def _cmd_health(c: ServiceContainer, _args: argparse.Namespace) -> ExitCode:
    health = c.llm.check_health()
    _print_json(asdict(health))
    return (
        ExitCode.OK if health.reachable and health.configured_model_available else ExitCode.FAILURE
    )


def _cmd_list(c: ServiceContainer, args: argparse.Namespace) -> ExitCode:
    projects = c.repository.list_projects(limit=args.limit, search=args.search)
    if args.json:
        _print_json([asdict(p) for p in projects])
    else:
        for p in projects:
            print(f"[{p.id}] {p.created_at}  {p.project_name.splitlines()[0][:100]}")
    return ExitCode.OK


def _cmd_serve(_c: ServiceContainer, _args: argparse.Namespace) -> ExitCode:
    from docuai.api.app import run

    run()
    return ExitCode.OK


Handler = Callable[[ServiceContainer, argparse.Namespace], ExitCode]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="docuai", description="DocuAI Platform CLI")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Run the full multi-agent pipeline for a project idea")
    gen.add_argument("idea", help="Project idea description")
    gen.add_argument("--no-save", action="store_true", help="Do not persist the result")
    gen.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    gen.set_defaults(handler=_cmd_generate)

    exp = sub.add_parser("export", help="Export a saved project to a file")
    exp.add_argument("project_id", type=int)
    exp.add_argument("format", choices=[f.value for f in ExportFormat])
    exp.add_argument("-o", "--output", help="Output file or directory (default: CWD)")
    exp.set_defaults(handler=_cmd_export)

    lst = sub.add_parser("list-projects", help="List saved projects")
    lst.add_argument("--limit", type=int, default=None)
    lst.add_argument("--search", default=None)
    lst.add_argument("--json", action="store_true")
    lst.set_defaults(handler=_cmd_list)

    sub.add_parser("build-rag", help="(Re)build the FAISS index").set_defaults(
        handler=_cmd_build_rag
    )
    sub.add_parser("health", help="Check LLM connectivity").set_defaults(handler=_cmd_health)
    sub.add_parser("serve", help="Start the REST API server").set_defaults(handler=_cmd_serve)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handler: Handler = args.handler
    try:
        return int(handler(get_container(), args))
    except DocuAIError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return int(ExitCode.FAILURE)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
