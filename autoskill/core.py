from __future__ import annotations

import os
import re
import runpy
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_DESCRIPTION = "Draft skill generated from an Autoskill session."
SKILL_FILE = "SKILL.md"
MEMORY_FILE = ".memory.md"
OPTIONAL_DIRS = ("scripts", "tests", "resources", "references")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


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
    write_catalog(root)
    return root


def write_catalog(home: Path | None = None) -> Path:
    root = home or autoskill_home()
    entries = [
        {
            "name": skill.name,
            "description": skill.description,
            "path": str(skill.path),
        }
        for skill in list_skills(root)
    ]
    lines = ["["]
    for index, entry in enumerate(entries):
        suffix = "," if index < len(entries) - 1 else ""
        lines.extend(
            [
                "  {",
                f'    "name": "{_json_escape(entry["name"])}",',
                f'    "description": "{_json_escape(entry["description"])}",',
                f'    "path": "{_json_escape(entry["path"])}"',
                f"  }}{suffix}",
            ]
        )
    lines.append("]")
    catalog_path = root / "catalog.json"
    catalog_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return catalog_path


def _json_escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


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

    excerpt = _session_excerpt(source)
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
    return read_skill_package(destination)


def _session_excerpt(source: Path, limit: int = 4000) -> str:
    if source.is_file():
        try:
            text = source.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return f"Binary or non-UTF-8 session file: {source.name}"
        return text[:limit].strip()

    if source.is_dir():
        names = sorted(p.name + ("/" if p.is_dir() else "") for p in source.iterdir())
        if not names:
            return "Session directory was empty."
        return "Session directory contents:\n\n" + "\n".join(f"- {item}" for item in names[:100])

    return f"Unsupported session path type: {source}"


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
    write_catalog(root)
    return read_skill_package(destination)


def export_skill(
    identifier: str,
    target: str,
    path: Path | None = None,
    home: Path | None = None,
) -> Path:
    package = resolve_registered_skill(identifier, home)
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


def export_root(target: str, path: Path | None = None) -> Path:
    if target in {"codex", "agents"}:
        return Path.home() / ".agents" / "skills"
    if target == "anthropic":
        return Path.home() / ".anthropic" / "skills"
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
