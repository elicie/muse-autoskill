from __future__ import annotations

import os
import re
import runpy
import shutil
import subprocess
import sys
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_DESCRIPTION = "Draft skill generated from an Autoskill session."
SKILL_FILE = "SKILL.md"
MEMORY_FILE = ".memory.md"
METADATA_FILE = ".autoskill.json"
OPTIONAL_DIRS = ("scripts", "tests", "resources", "references")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
RUNNER_SKILL_NAME = "autoskill-runner"
RUNNER_SKILL_MD = """---
name: autoskill-runner
description: Use the local autoskill CLI to discover, create, test, register, export, and update reusable agent skills from successful task workflows.
---

# Autoskill Runner

## When To Use

- The user asks to create, update, test, register, export, or inspect reusable agent skills.
- A task reveals a workflow that should be preserved for future agents.
- Existing skills do not cover a repeated or domain-specific workflow.
- A successful task/session should be distilled into a `SKILL.md` package.
- A skill needs a usage note, failure mode, or environment observation appended to memory.

## Core Rules

1. Treat `autoskill` as the source of truth for the local skill lifecycle.
2. Do not build an MCP server for Autoskill unless the user explicitly asks for one.
3. Prefer tested, registered skills over ad hoc instructions.
4. Register or export only skills that pass their bundled tests.
5. Keep generated skills portable: `SKILL.md` first, optional `scripts/`, `tests/`, `resources/`, and `references/`.
6. Store operational lessons in per-skill memory instead of editing historical memory entries.

## Standard Workflow

1. Inspect available skills with `autoskill list` or `autoskill catalog --format yaml`.
2. Inspect a relevant skill with `autoskill inspect <skill-name>`.
3. Follow the selected skill's `SKILL.md` procedure using the normal shell, editor, and file tools.
4. Create reusable draft skills with `autoskill create --from-session <session-path> --name <skill-name> --description "<description>"`.
5. Run `autoskill test <skill-name>`.
6. Register passing drafts with `autoskill register <skill-name>`.
7. Export registered skills with `autoskill export <skill-name> --target codex`.
8. Append usage observations with `autoskill memory append <skill-name> --message "<note>"`.
"""


class AutoskillError(Exception):
    """Raised for user-actionable Autoskill command failures."""


@dataclass(frozen=True)
class SkillPackage:
    name: str
    path: Path
    description: str = ""


def autoskill_home() -> Path:
    return Path(os.environ.get("AUTOSKILL_HOME", "~/.autoskill")).expanduser()


def skills_dir(home: Path | None = None) -> Path:
    return (home or autoskill_home()) / "skills"


def staging_dir(home: Path | None = None) -> Path:
    return (home or autoskill_home()) / "staging"


def init_home(home: Path | None = None) -> Path:
    root = home or autoskill_home()
    for child in (skills_dir(root), staging_dir(root), root / "sessions"):
        child.mkdir(parents=True, exist_ok=True)
    seed_runner_skill(root)
    write_catalog(root)
    return root


def seed_runner_skill(home: Path | None = None) -> SkillPackage:
    root = home or autoskill_home()
    destination = skills_dir(root) / RUNNER_SKILL_NAME
    if not destination.exists():
        destination.mkdir(parents=True)
        (destination / SKILL_FILE).write_text(RUNNER_SKILL_MD, encoding="utf-8")
        (destination / MEMORY_FILE).write_text("# Memory\n\n", encoding="utf-8")
        write_metadata(
            destination,
            {
                "name": RUNNER_SKILL_NAME,
                "description": "Built-in runner skill for using the autoskill CLI.",
                "state": "registered",
                "created_at": now_utc(),
                "registered_at": now_utc(),
                "source": "builtin",
                "tests": {"status": "not_applicable", "reason": "documentation-only built-in skill"},
            },
        )
    return read_skill_package(destination)


def write_catalog(home: Path | None = None) -> Path:
    root = home or autoskill_home()
    lines = json.dumps(catalog_entries(root), ensure_ascii=False, indent=2).splitlines()
    catalog_path = root / "catalog.json"
    catalog_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return catalog_path


def catalog_entries(home: Path | None = None) -> list[dict[str, str]]:
    root = home or autoskill_home()
    return [
        {
            "name": skill.name,
            "description": skill.description,
            "path": str(skill.path),
        }
        for skill in list_skills(root)
    ]


def catalog_text(format_name: str = "json", home: Path | None = None) -> str:
    entries = catalog_entries(home)
    if format_name == "json":
        return json.dumps(entries, ensure_ascii=False, indent=2)
    if format_name == "yaml":
        lines: list[str] = []
        for entry in entries:
            lines.append(f"- name: {quote_yaml(entry['name'])}")
            lines.append(f"  description: {quote_yaml(entry['description'])}")
            lines.append(f"  path: {quote_yaml(entry['path'])}")
        return "\n".join(lines)
    raise AutoskillError(f"Unsupported catalog format: {format_name}")


def quote_yaml(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        return {}, text

    end = text.find("\n---", 4)
    if end == -1:
        return {}, text

    raw = text[4:end].strip()
    body_start = end + len("\n---")
    if text[body_start : body_start + 1] == "\n":
        body_start += 1

    data: dict[str, str] = {}
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" not in stripped:
            continue
        key, value = stripped.split(":", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key:
            data[key] = value
    return data, text[body_start:]


def read_skill_package(path: Path) -> SkillPackage:
    skill_file = path / SKILL_FILE
    if not skill_file.is_file():
        raise AutoskillError(f"{path} is not a skill package; missing {SKILL_FILE}.")
    metadata, _body = parse_frontmatter(skill_file.read_text(encoding="utf-8"))
    name = validate_skill_name(metadata.get("name") or path.name)
    description = metadata.get("description", "")
    return SkillPackage(name=name, path=path, description=description)


def list_skills(home: Path | None = None) -> list[SkillPackage]:
    root = skills_dir(home)
    if not root.exists():
        return []
    packages: list[SkillPackage] = []
    for path in sorted(root.iterdir()):
        if path.is_dir() and (path / SKILL_FILE).is_file():
            packages.append(read_skill_package(path))
    return packages


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip().lower())
    slug = slug.strip("-._")
    return slug or "autoskill-draft"


def validate_skill_name(name: str) -> str:
    if not NAME_RE.fullmatch(name):
        raise AutoskillError(
            "Invalid skill name. Use lowercase letters, numbers, dots, underscores, "
            "or hyphens, starting with a letter or number."
        )
    if "/" in name or "\\" in name or name in {".", ".."}:
        raise AutoskillError("Invalid skill name; path separators are not allowed.")
    return name


def resolve_skill(identifier: str, home: Path | None = None) -> SkillPackage:
    candidate = Path(identifier).expanduser()
    if candidate.exists():
        return read_skill_package(candidate)

    root = home or autoskill_home()
    validate_skill_name(identifier)
    for base in (skills_dir(root), staging_dir(root)):
        path = base / identifier
        if path.exists():
            return read_skill_package(path)
    raise AutoskillError(f"Skill not found: {identifier}")


def create_draft_from_session(
    session_path: Path,
    name: str | None = None,
    description: str | None = None,
    home: Path | None = None,
) -> SkillPackage:
    source = session_path.expanduser()
    if not source.exists():
        raise AutoskillError(f"Session path does not exist: {source}")

    root = init_home(home)
    skill_name = validate_skill_name(slugify(name or source.stem or source.name))
    skill_description = description or f"Draft skill generated from session {source.name}."
    destination = staging_dir(root) / skill_name
    if destination.exists():
        raise AutoskillError(f"Draft already exists: {destination}")

    destination.mkdir(parents=True)
    for dirname in OPTIONAL_DIRS:
        (destination / dirname).mkdir()

    source_note = destination / "references" / "source.txt"
    source_note.write_text(f"Generated from session path: {source}\n", encoding="utf-8")

    excerpt = session_excerpt(source)
    body = [
        "---",
        f"name: {skill_name}",
        f"description: {skill_description}",
        "---",
        "",
        "# Purpose",
        "",
        skill_description,
        "",
        "# When To Use",
        "",
        "- Use this skill when the workflow from the captured session applies.",
        "",
        "# Workflow",
        "",
        "1. Inspect the current task inputs and constraints.",
        "2. Apply the reusable steps captured from the source session.",
        "3. Validate the result before handing it back.",
        "",
        "# Source Session Notes",
        "",
        excerpt or "No text excerpt was captured from the session path.",
        "",
    ]
    (destination / SKILL_FILE).write_text("\n".join(body), encoding="utf-8")
    (destination / MEMORY_FILE).write_text("# Memory\n\n", encoding="utf-8")
    write_metadata(
        destination,
        {
            "name": skill_name,
            "description": skill_description,
            "state": "draft",
            "created_at": now_utc(),
            "source_session": str(source),
            "generator": "template-v1",
        },
    )
    return read_skill_package(destination)


def session_excerpt(source: Path, limit: int = 4000) -> str:
    if source.is_file():
        try:
            text = source.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return f"Binary or non-UTF-8 session file: {source.name}"
        return text[:limit].strip()

    if source.is_dir():
        return session_directory_excerpt(source, limit)

    return f"Unsupported session path type: {source}"


def session_directory_excerpt(source: Path, limit: int = 4000) -> str:
    priority_files = (
        "instruction.md",
        "agent_message.md",
        "memory.md",
        "run_meta.json",
        "profile.json",
        "events.jsonl",
        "agent.stdout.txt",
    )
    parts: list[str] = []
    names = sorted(p.name + ("/" if p.is_dir() else "") for p in source.iterdir())
    if not names:
        return "Session directory was empty."

    parts.append("Session directory contents:\n\n" + "\n".join(f"- {item}" for item in names[:100]))
    for filename in priority_files:
        path = source / filename
        if not path.is_file():
            continue
        text = read_text_excerpt(path, max_chars=1200)
        if text:
            parts.append(f"\n## {filename}\n\n{text}")
        if len("\n\n".join(parts)) >= limit:
            break

    if len(parts) == 1:
        text_files = [
            p
            for p in sorted(source.iterdir())
            if p.is_file() and p.suffix.lower() in {".md", ".txt", ".json", ".jsonl", ".log"}
        ]
        for path in text_files[:3]:
            text = read_text_excerpt(path, max_chars=1000)
            if text:
                parts.append(f"\n## {path.name}\n\n{text}")
            if len("\n\n".join(parts)) >= limit:
                break

    return "\n\n".join(parts)[:limit].strip()


def read_text_excerpt(path: Path, max_chars: int = 1200) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return f"Binary or non-UTF-8 file: {path.name}"
    return text[:max_chars].strip()


def write_metadata(skill_path: Path, data: dict[str, object]) -> Path:
    metadata_path = skill_path / METADATA_FILE
    metadata_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return metadata_path


def read_metadata(skill_path: Path) -> dict[str, object]:
    metadata_path = skill_path / METADATA_FILE
    if not metadata_path.is_file():
        return {}
    try:
        return json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise AutoskillError(f"Invalid metadata file: {metadata_path}") from exc


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_skill_tests(identifier: str, home: Path | None = None) -> tuple[int, str]:
    package = resolve_skill(identifier, home)
    tests_path = package.path / "tests"
    if not tests_path.is_dir() or not any(tests_path.iterdir()):
        return 0, f"No tests found for {package.name}; passing by default."

    pytest_executable = shutil.which("pytest")
    command = [pytest_executable, str(tests_path)] if pytest_executable else [sys.executable, "-m", "pytest", str(tests_path)]
    completed = subprocess.run(command, text=True, capture_output=True, cwd=package.path)
    output = (completed.stdout + completed.stderr).strip()
    if completed.returncode != 0 and "No module named" in output and "pytest" in output:
        return run_basic_python_tests(tests_path)
    return completed.returncode, output


def run_basic_python_tests(tests_path: Path) -> tuple[int, str]:
    failures: list[str] = []
    executed = 0
    for test_file in sorted(tests_path.rglob("test_*.py")):
        try:
            namespace = runpy.run_path(str(test_file))
        except Exception as exc:  # noqa: BLE001 - report test import failures clearly.
            failures.append(f"{test_file}: import failed: {exc}")
            continue
        for name, value in sorted(namespace.items()):
            if not name.startswith("test_") or not callable(value):
                continue
            executed += 1
            try:
                value()
            except Exception as exc:  # noqa: BLE001 - test failures are reported, not raised.
                failures.append(f"{test_file}:{name}: {exc}")
    if failures:
        return 1, "\n".join(failures)
    if executed == 0:
        return 0, "No runnable pytest tests found; passing by default."
    return 0, f"basic test runner passed {executed} test(s)."


def register_skill(identifier: str, home: Path | None = None) -> SkillPackage:
    root = init_home(home)
    package = resolve_skill(identifier, root)
    validate_package_tree(package.path)
    staging_root = staging_dir(root).resolve()
    try:
        package.path.resolve().relative_to(staging_root)
    except ValueError as exc:
        raise AutoskillError("register expects a draft skill from staging.") from exc

    code, output = run_skill_tests(str(package.path), root)
    if code != 0:
        raise AutoskillError(f"Tests failed for {package.name}; not registering.\n{output}")

    destination = skills_dir(root) / package.name
    ensure_child_path(skills_dir(root), destination)
    if destination.exists():
        raise AutoskillError(f"Registered skill already exists: {destination}")
    shutil.copytree(package.path, destination)
    metadata = read_metadata(destination)
    metadata.update(
        {
            "name": package.name,
            "description": package.description,
            "state": "registered",
            "registered_at": now_utc(),
            "tests": {"status": "passed", "output": output},
        }
    )
    write_metadata(destination, metadata)
    write_catalog(root)
    return read_skill_package(destination)


def export_skill(
    identifier: str,
    target: str,
    path: Path | None = None,
    home: Path | None = None,
) -> Path:
    package = resolve_registered_skill(identifier, home)
    validate_package_tree(package.path)
    code, output = run_skill_tests(str(package.path), home)
    if code != 0:
        raise AutoskillError(f"Tests failed for {package.name}; not exporting.\n{output}")
    destination_root = export_root(target, path)
    destination_root.mkdir(parents=True, exist_ok=True)
    destination = destination_root / package.name
    ensure_child_path(destination_root, destination)
    if destination.exists():
        raise AutoskillError(f"Export target already exists: {destination}")
    shutil.copytree(package.path, destination)
    return destination


def resolve_registered_skill(identifier: str, home: Path | None = None) -> SkillPackage:
    candidate = Path(identifier).expanduser()
    root = home or autoskill_home()
    if candidate.exists():
        package = read_skill_package(candidate)
        try:
            package.path.resolve().relative_to(skills_dir(root).resolve())
        except ValueError as exc:
            raise AutoskillError("export expects a registered skill from the skills directory.") from exc
        return package

    validate_skill_name(identifier)
    path = skills_dir(root) / identifier
    if path.exists():
        ensure_child_path(skills_dir(root), path)
        return read_skill_package(path)
    raise AutoskillError(f"Registered skill not found: {identifier}")


def ensure_child_path(root: Path, child: Path) -> None:
    try:
        child.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise AutoskillError(f"Path escapes target root: {child}") from exc


def validate_package_tree(path: Path) -> None:
    for child in path.rglob("*"):
        if child.is_symlink():
            raise AutoskillError(f"Skill package contains a symlink, refusing to copy: {child}")


def export_root(target: str, path: Path | None = None) -> Path:
    if target in {"codex", "agents"}:
        return Path.home() / ".agents" / "skills"
    if target == "anthropic":
        return Path.home() / ".claude" / "skills"
    if target == "path":
        if path is None:
            raise AutoskillError("--path is required when --target path is used.")
        return path.expanduser()
    raise AutoskillError(f"Unsupported export target: {target}")


def append_memory(identifier: str, message: str, home: Path | None = None) -> Path:
    if not message.strip():
        raise AutoskillError("Memory message cannot be empty.")
    package = resolve_skill(identifier, home)
    memory_path = package.path / MEMORY_FILE
    if not memory_path.exists():
        memory_path.write_text("# Memory\n\n", encoding="utf-8")
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with memory_path.open("a", encoding="utf-8") as handle:
        handle.write(f"## {timestamp}\n{message.strip()}\n\n")
    return memory_path
