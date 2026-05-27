from __future__ import annotations

import os
import json
import re
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest


CLI = [sys.executable, "-m", "autoskill.cli"]


def run_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> subprocess.CompletedProcess[str]:
    home = tmp_path
    autoskill_home = home / ".autoskill"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("AUTOSKILL_HOME", str(autoskill_home))

    env = os.environ.copy()
    env["HOME"] = str(home)
    env["AUTOSKILL_HOME"] = str(autoskill_home)

    return subprocess.run(
        [*CLI, *args],
        cwd=str(home),
        capture_output=True,
        text=True,
        env=env,
    )


def skill_markdown(name: str, description: str) -> str:
    return dedent(
        f"""\
        ---
        name: {name}
        description: {description}
        ---

        # {name}
        Purpose: {description}
        """
    )


def write_skill_package(root: Path, name: str, *, with_tests: bool = False, passing: bool = True) -> Path:
    skill_dir = root / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(skill_markdown(name, "Pytest coverage fixture"))

    if with_tests:
        (skill_dir / "tests").mkdir(parents=True, exist_ok=True)
        if passing:
            (skill_dir / "tests" / "test_smoke.py").write_text("def test_smoke():\n    assert True\n")
        else:
            (skill_dir / "tests" / "test_smoke.py").write_text("def test_smoke():\n    assert False\n")

    return skill_dir


def staged_roots(autoskill_home: Path) -> list[Path]:
    return [autoskill_home / "staging", autoskill_home / "skills" / "staging"]


def staged_skill_dirs(autoskill_home: Path) -> set[Path]:
    paths: set[Path] = set()
    for root in staged_roots(autoskill_home):
        if not root.exists():
            continue
        for skill_dir in root.iterdir():
            if skill_dir.is_dir() and (skill_dir / "SKILL.md").exists():
                paths.add(skill_dir)
    return paths


def create_skill_in_staging_candidates(autoskill_home: Path, name: str, with_tests: bool, passing: bool = True) -> list[Path]:
    skill_paths = []
    for root in staged_roots(autoskill_home):
        root.mkdir(parents=True, exist_ok=True)
        skill_paths.append(write_skill_package(root, name, with_tests=with_tests, passing=passing))
    return skill_paths


def test_init_creates_home_layout_with_catalog(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    autoskill_home = tmp_path / ".autoskill"
    assert autoskill_home.is_dir()
    assert (autoskill_home / "skills").is_dir()

    catalog_like = list(autoskill_home.glob("catalog.*")) + list(autoskill_home.glob("**/catalog.*"))
    frontmatter_like = list(autoskill_home.glob("**/*frontmatter*"))
    assert catalog_like or frontmatter_like
    assert (autoskill_home / "skills" / "autoskill-runner" / "SKILL.md").is_file()


def test_catalog_outputs_progressive_disclosure_formats(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    autoskill_home = tmp_path / ".autoskill"
    write_skill_package(autoskill_home / "skills", "pdf-excel-diff", with_tests=False)

    result = run_cli(tmp_path, monkeypatch, "catalog", "--format", "json")
    assert result.returncode == 0
    entries = json.loads(result.stdout)
    assert any(entry["name"] == "pdf-excel-diff" for entry in entries)
    assert all(set(entry) == {"name", "description", "path"} for entry in entries)

    result = run_cli(tmp_path, monkeypatch, "catalog", "--format", "yaml")
    assert result.returncode == 0
    assert "- name: \"pdf-excel-diff\"" in result.stdout


def test_inspect_prints_skill_markdown(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    autoskill_home = tmp_path / ".autoskill"
    skill_dir = autoskill_home / "skills" / "pdf-excel-diff"
    skill_text = skill_markdown("pdf-excel-diff", "Converts excel comparisons into pdf-friendly docs")
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(skill_text)

    result = run_cli(tmp_path, monkeypatch, "inspect", "pdf-excel-diff")
    assert result.returncode == 0
    assert "pdf-excel-diff" in result.stdout
    assert "Converts excel comparisons into pdf-friendly docs" in result.stdout


def test_memory_append_writes_timestamped_memory_file(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    autoskill_home = tmp_path / ".autoskill"
    skill_dir = autoskill_home / "skills" / "pdf-excel-diff"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(skill_markdown("pdf-excel-diff", "Capture failure evidence"))

    message = "Observed failure mode: output drift in generated headings."
    result = run_cli(tmp_path, monkeypatch, "memory", "append", "pdf-excel-diff", "--message", message)
    assert result.returncode == 0

    memory_file = skill_dir / ".memory.md"
    assert memory_file.is_file()
    contents = memory_file.read_text()
    assert message in contents
    assert re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", contents)


def test_create_from_session_creates_staging_skill(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    autoskill_home = tmp_path / ".autoskill"
    pre_staged = staged_skill_dirs(autoskill_home)

    session_dir = tmp_path / ".autoskill" / "sessions" / "task-session"
    session_dir.mkdir(parents=True, exist_ok=True)
    (session_dir / "notes.md").write_text("Session notes for extraction.")
    result = run_cli(tmp_path, monkeypatch, "create", "--from-session", str(session_dir))
    assert result.returncode == 0

    post_staged = staged_skill_dirs(autoskill_home)
    assert len(post_staged) > len(pre_staged)

    created = next(iter(post_staged - pre_staged))
    assert (created / "SKILL.md").is_file()
    assert (created / ".autoskill.json").is_file()


def test_create_from_session_uses_priority_session_files(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    session_dir = tmp_path / ".autoskill" / "sessions" / "rich-session"
    session_dir.mkdir(parents=True, exist_ok=True)
    (session_dir / "instruction.md").write_text("Original user task.")
    (session_dir / "agent_message.md").write_text("Final agent answer.")
    (session_dir / "events.jsonl").write_text('{"event":"tool_call"}\n')

    result = run_cli(
        tmp_path,
        monkeypatch,
        "create",
        "--from-session",
        str(session_dir),
        "--name",
        "rich-session-skill",
    )
    assert result.returncode == 0

    skill_md = tmp_path / ".autoskill" / "staging" / "rich-session-skill" / "SKILL.md"
    contents = skill_md.read_text()
    assert "instruction.md" in contents
    assert "Original user task." in contents
    assert "agent_message.md" in contents
    assert "Final agent answer." in contents


def test_register_gate_runs_tests_and_installs_skill(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    autoskill_home = tmp_path / ".autoskill"
    failed_skill = "failing-gated-skill"
    passed_skill = "gated-skill"

    create_skill_in_staging_candidates(autoskill_home, failed_skill, with_tests=True, passing=False)
    create_skill_in_staging_candidates(autoskill_home, passed_skill, with_tests=True, passing=True)

    fail_result = run_cli(tmp_path, monkeypatch, "register", failed_skill)
    assert fail_result.returncode != 0
    assert not (autoskill_home / "skills" / failed_skill).exists()

    pass_result = run_cli(tmp_path, monkeypatch, "register", passed_skill)
    assert pass_result.returncode == 0
    metadata = json.loads((autoskill_home / "skills" / passed_skill / ".autoskill.json").read_text())
    assert metadata["state"] == "registered"
    assert metadata["tests"]["status"] == "passed"
    assert (
        (autoskill_home / "skills" / passed_skill / "SKILL.md").is_file()
        or (tmp_path / ".agents" / "skills" / passed_skill / "SKILL.md").is_file()
    )


def test_export_to_codex_agents_copies_skill(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    autoskill_home = tmp_path / ".autoskill"
    skill_dir = autoskill_home / "skills" / "pdf-excel-diff"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(skill_markdown("pdf-excel-diff", "Reusable task artifact"))

    target_ok = False
    for target in ("codex", "agents"):
        result = run_cli(tmp_path, monkeypatch, "export", "pdf-excel-diff", "--target", target)
        if result.returncode == 0:
            target_ok = True
            break

    assert target_ok, f"export failed for codex and agents: {result.stdout} {result.stderr}"
    assert (tmp_path / ".agents" / "skills" / "pdf-excel-diff" / "SKILL.md").is_file()


def test_register_rejects_frontmatter_names_that_escape_roots(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    autoskill_home = tmp_path / ".autoskill"
    staging_skill = autoskill_home / "staging" / "escape-skill"
    staging_skill.mkdir(parents=True)
    (staging_skill / "SKILL.md").write_text(skill_markdown("../../outside-skill", "Invalid path name"))
    (staging_skill / "tests").mkdir()
    (staging_skill / "tests" / "test_smoke.py").write_text("def test_smoke():\n    assert True\n")

    result = run_cli(tmp_path, monkeypatch, "register", "escape-skill")
    assert result.returncode != 0
    assert not (autoskill_home / "outside-skill").exists()
    assert not (tmp_path / "outside-skill").exists()


def test_export_rejects_staging_traversal_and_failing_registered_tests(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    autoskill_home = tmp_path / ".autoskill"
    write_skill_package(autoskill_home / "staging", "draft-only", with_tests=False)

    result = run_cli(tmp_path, monkeypatch, "export", "../staging/draft-only", "--target", "codex")
    assert result.returncode != 0
    assert not (tmp_path / ".agents" / "skills" / "draft-only").exists()

    write_skill_package(autoskill_home / "skills", "broken-registered", with_tests=True, passing=False)
    result = run_cli(tmp_path, monkeypatch, "export", "broken-registered", "--target", "codex")
    assert result.returncode != 0
    assert not (tmp_path / ".agents" / "skills" / "broken-registered").exists()


def test_export_to_explicit_path_and_refuses_collision(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    autoskill_home = tmp_path / ".autoskill"
    write_skill_package(autoskill_home / "skills", "portable-skill", with_tests=False)
    export_root = tmp_path / "exports"

    result = run_cli(tmp_path, monkeypatch, "export", "portable-skill", "--target", "path", "--path", str(export_root))
    assert result.returncode == 0
    assert (export_root / "portable-skill" / "SKILL.md").is_file()

    result = run_cli(tmp_path, monkeypatch, "export", "portable-skill", "--target", "path", "--path", str(export_root))
    assert result.returncode != 0


def test_export_to_anthropic_uses_claude_skills_path(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    autoskill_home = tmp_path / ".autoskill"
    write_skill_package(autoskill_home / "skills", "claude-skill", with_tests=False)

    result = run_cli(tmp_path, monkeypatch, "export", "claude-skill", "--target", "anthropic")
    assert result.returncode == 0
    assert (tmp_path / ".claude" / "skills" / "claude-skill" / "SKILL.md").is_file()


def test_register_and_export_reject_symlinked_skill_packages(tmp_path, monkeypatch):
    result = run_cli(tmp_path, monkeypatch, "init")
    assert result.returncode == 0

    autoskill_home = tmp_path / ".autoskill"
    staging_skill = write_skill_package(autoskill_home / "staging", "symlink-draft", with_tests=True, passing=True)
    outside = tmp_path / "outside.txt"
    outside.write_text("outside")
    (staging_skill / "resources").mkdir()
    (staging_skill / "resources" / "outside-link").symlink_to(outside)

    result = run_cli(tmp_path, monkeypatch, "register", "symlink-draft")
    assert result.returncode != 0
    assert not (autoskill_home / "skills" / "symlink-draft").exists()

    registered_skill = write_skill_package(autoskill_home / "skills", "symlink-registered", with_tests=False)
    (registered_skill / "resources").mkdir(exist_ok=True)
    (registered_skill / "resources" / "outside-link").symlink_to(outside)
    result = run_cli(tmp_path, monkeypatch, "export", "symlink-registered", "--target", "codex")
    assert result.returncode != 0
    assert not (tmp_path / ".agents" / "skills" / "symlink-registered").exists()
