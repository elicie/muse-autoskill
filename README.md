# Autoskill

Autoskill is a stdlib-first CLI for managing filesystem `SKILL.md` packages.
It is CLI-first by design: skills are the artifact, the filesystem skill bank
is the source of truth, and MCP is not required for v1.

## Quick Start

```bash
python -m pip install -e .
autoskill init
autoskill create --from-session ./session-notes.md --name pdf-excel-diff
autoskill test pdf-excel-diff
autoskill register pdf-excel-diff
autoskill catalog --format yaml
autoskill export pdf-excel-diff --target codex
autoskill memory append pdf-excel-diff --message "Observed failure mode..."
```

The default home is `~/.autoskill`; set `AUTOSKILL_HOME` to override it.
Registered skills live under `skills/`, drafts under `staging/`.

## Commands

- `autoskill init`: create the skill bank and seed the built-in `autoskill-runner` skill.
- `autoskill list`: list registered skills.
- `autoskill catalog --format json|yaml`: print only `name`, `description`, and `path` for progressive disclosure.
- `autoskill inspect <skill>`: print `SKILL.md`, `.memory.md`, `.autoskill.json`, and file list.
- `autoskill create --from-session <path>`: create a staged draft skill from a session directory or file.
- `autoskill test <skill>`: run bundled tests, falling back to a basic stdlib test runner if pytest is unavailable.
- `autoskill register <skill>`: test and copy a staged draft into the registered skill bank.
- `autoskill export <skill> --target codex|agents|anthropic|path`: export a registered, passing skill. `codex` and `agents` use `$HOME/.agents/skills`; `anthropic` uses `$HOME/.claude/skills`.
- `autoskill memory append <skill> --message <text>`: append timestamped skill memory.

## Package Shape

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

`SKILL.md` is required. The other files and directories are optional, except
that generated Autoskill packages include `.autoskill.json` for lifecycle
metadata. Registration and export refuse packages containing symlinks.

## Validation

```bash
pytest -q
python -m compileall autoskill
```
