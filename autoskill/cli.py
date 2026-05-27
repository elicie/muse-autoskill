from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import (
    AutoskillError,
    MEMORY_FILE,
    METADATA_FILE,
    SKILL_FILE,
    append_memory,
    catalog_text,
    create_draft_from_session,
    export_skill,
    init_home,
    list_skills,
    read_skill_package,
    register_skill,
    resolve_skill,
    run_skill_tests,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="autoskill",
        description="Manage filesystem SKILL.md packages.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init", help="Create the Autoskill home directories.")
    subparsers.add_parser("list", help="List registered skills.")

    catalog_parser = subparsers.add_parser("catalog", help="Print the progressive-disclosure skill catalog.")
    catalog_parser.add_argument("--format", choices=("json", "yaml"), default="json", dest="format_name")

    inspect_parser = subparsers.add_parser("inspect", help="Show skill metadata and files.")
    inspect_parser.add_argument("skill")

    create_parser = subparsers.add_parser("create", help="Create a draft skill from a session path.")
    create_parser.add_argument("--from-session", required=True, dest="from_session")
    create_parser.add_argument("--name")
    create_parser.add_argument("--description")

    test_parser = subparsers.add_parser("test", help="Run a skill package's tests.")
    test_parser.add_argument("skill")

    register_parser = subparsers.add_parser("register", help="Test and register a staged draft skill.")
    register_parser.add_argument("skill")

    export_parser = subparsers.add_parser("export", help="Export a registered skill to an agent skill path.")
    export_parser.add_argument("skill")
    export_parser.add_argument("--target", required=True, choices=("codex", "agents", "anthropic", "path"))
    export_parser.add_argument("--path", type=Path)

    memory_parser = subparsers.add_parser("memory", help="Manage skill memory.")
    memory_subparsers = memory_parser.add_subparsers(dest="memory_command", required=True)
    append_parser = memory_subparsers.add_parser("append", help="Append a memory entry to a skill.")
    append_parser.add_argument("skill")
    append_parser.add_argument("--message", required=True)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        return dispatch(args)
    except AutoskillError as exc:
        print(f"autoskill: error: {exc}", file=sys.stderr)
        return 2


def dispatch(args: argparse.Namespace) -> int:
    if args.command == "init":
        root = init_home()
        print(f"Initialized Autoskill home: {root}")
        return 0

    if args.command == "list":
        skills = list_skills()
        if not skills:
            print("No registered skills found.")
            return 0
        for skill in skills:
            description = f" - {skill.description}" if skill.description else ""
            print(f"{skill.name}{description}")
        return 0

    if args.command == "inspect":
        package = resolve_skill(args.skill)
        loaded = read_skill_package(package.path)
        print(f"name: {loaded.name}")
        print(f"description: {loaded.description}")
        print(f"path: {loaded.path}")
        print()
        print(f"== {SKILL_FILE} ==")
        print((loaded.path / SKILL_FILE).read_text(encoding="utf-8").rstrip())
        memory_path = loaded.path / MEMORY_FILE
        if memory_path.exists():
            print()
            print(f"== {MEMORY_FILE} ==")
            print(memory_path.read_text(encoding="utf-8").rstrip())
        metadata_path = loaded.path / METADATA_FILE
        if metadata_path.exists():
            print()
            print(f"== {METADATA_FILE} ==")
            print(metadata_path.read_text(encoding="utf-8").rstrip())
        print("files:")
        for child in sorted(loaded.path.rglob("*")):
            if child.is_file():
                print(f"  {child.relative_to(loaded.path)}")
        return 0

    if args.command == "catalog":
        print(catalog_text(args.format_name))
        return 0

    if args.command == "create":
        package = create_draft_from_session(
            Path(args.from_session),
            name=args.name,
            description=args.description,
        )
        print(f"Created draft skill: {package.path}")
        return 0

    if args.command == "test":
        code, output = run_skill_tests(args.skill)
        if output:
            print(output)
        return code

    if args.command == "register":
        package = register_skill(args.skill)
        print(f"Registered skill: {package.path}")
        return 0

    if args.command == "export":
        destination = export_skill(args.skill, args.target, args.path)
        print(f"Exported skill to: {destination}")
        return 0

    if args.command == "memory" and args.memory_command == "append":
        path = append_memory(args.skill, args.message)
        print(f"Appended memory: {path}")
        return 0

    raise AutoskillError(f"Unhandled command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
