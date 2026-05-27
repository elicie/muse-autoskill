---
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

1. Inspect available skills:

   ```bash
   autoskill list
   autoskill catalog --format yaml
   ```

2. If a relevant skill exists, inspect it before using it:

   ```bash
   autoskill inspect <skill-name>
   ```

3. Follow the selected skill's `SKILL.md` procedure using the normal shell, editor, and file tools available in the current agent environment.

4. After a successful reusable workflow, create a draft skill from the session or evidence directory:

   ```bash
   autoskill create --from-session <session-path> --name <skill-name> --description "<trigger-focused description>"
   ```

5. Test the draft skill:

   ```bash
   autoskill test <skill-name>
   ```

6. Register the skill only after tests pass:

   ```bash
   autoskill register <skill-name>
   ```

7. Export it to Codex/Agent Skills-compatible locations when it should be available to agents:

   ```bash
   autoskill export <skill-name> --target codex
   ```

8. Append observations after real use:

   ```bash
   autoskill memory append <skill-name> --message "Observed input quirk, failure mode, or useful command."
   ```

## CLI Reference

- `autoskill init`: create the Autoskill home layout.
- `autoskill list`: show registered skills from the skill bank.
- `autoskill catalog --format json|yaml`: print the progressive-disclosure catalog.
- `autoskill inspect <skill-name>`: print the skill instructions and memory.
- `autoskill create --from-session <path>`: create a draft skill package from task/session evidence.
- `autoskill test <skill-name>`: run bundled tests for a draft or registered skill.
- `autoskill register <skill-name>`: test and install a draft skill into the skill bank.
- `autoskill export <skill-name> --target codex`: copy a registered skill into `$HOME/.agents/skills`.
- `autoskill memory append <skill-name> --message <text>`: append an immutable timestamped note to `.memory.md`.

## Skill Package Shape

```text
<skill-name>/
  SKILL.md
  .autoskill.json
  .memory.md
  scripts/
  tests/
  resources/
  references/
```

Only `SKILL.md` is required. Autoskill-generated packages also include `.autoskill.json` lifecycle metadata. `tests/` is required for strong registration confidence when a skill includes executable scripts or fragile procedures.

## Safety Notes

- Read generated `SKILL.md` and scripts before export when they came from untrusted evidence.
- Do not export skills that hardcode private paths, credentials, verifier outputs, or task-specific answers.
- Keep dependency installation explicit inside the skill instructions; do not silently install global packages.
- Prefer repository export for team skills and user export for personal workflow skills.
