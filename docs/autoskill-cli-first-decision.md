# Autoskill CLI-First Architecture Decision

Status: accepted for v1

Date: 2026-05-27

## Decision

Autoskill v1 will be implemented as a CLI-first system that produces and manages `SKILL.md` skill packages.

MCP is not part of v1. It remains a future adapter only if a real client integration requires tool discovery over MCP.

```text
Primary product: autoskill CLI
Primary artifact: SKILL.md skill package
Primary integration: an autoskill-runner skill that teaches shell-capable agents to use the CLI
Storage: ~/.autoskill/skills
MCP: optional future adapter, not required for v1
```

## Why This Is The Right Default

The MUSE-Autoskill paper treats skills as long-lived artifacts: structured folders with instructions, optional scripts/resources/tests, evaluation, and skill-level memory. That maps directly to a filesystem package plus CLI lifecycle commands.

Agent Skills are also filesystem-first. A skill is a directory containing `SKILL.md`; the agent sees only `name` and `description` at startup, then reads the full skill body only when relevant. That progressive-disclosure model does not require MCP.

MCP is useful when an agent needs a standardized tool server. It is not necessary for v1 when the target agent has shell access and can run a local CLI.

## Product Shape

Autoskill should ship these pieces first:

```text
autoskill CLI
  init
  list
  catalog --format json|yaml
  inspect <skill>
  create --from-session <path>
  test <skill>
  register <skill>
  export <skill> --target codex|agents|anthropic|path
  memory append <skill> --message <text>

skill package
  <skill-name>/
    SKILL.md
    .autoskill.json
    .memory.md
    scripts/
    tests/
    resources/
    references/

agent integration skill
  autoskill-runner/
    SKILL.md
```

The `autoskill-runner` skill is the bridge. It tells Codex or another shell-capable agent when and how to call the `autoskill` CLI.

## How Agents Use It

Install one runner skill into a Codex-supported skill location:

```text
$HOME/.agents/skills/autoskill-runner/SKILL.md
# or
$REPO_ROOT/.agents/skills/autoskill-runner/SKILL.md
```

The runner skill instructs the agent to use commands like:

```bash
autoskill list
autoskill catalog --format yaml
autoskill inspect pdf-excel-diff
autoskill create --from-session ./.autoskill/sessions/<session-id>
autoskill test pdf-excel-diff
autoskill export pdf-excel-diff --target codex
autoskill memory append pdf-excel-diff --message "Observed failure mode..."
```

For a normal task, the user does not call Autoskill directly. The agent sees the runner skill, checks existing skills, completes the task, and creates or updates a reusable skill only when the workflow is worth preserving.

## Why Not MCP In v1

MCP adds a server runtime, client configuration, permission handling, transport concerns, and compatibility testing. None of that is needed for the first useful version.

The v1 goal is local, reproducible skill lifecycle management:

```text
successful task/session -> generated skill package -> tests pass -> export to agent skills path -> reuse
```

A CLI can do this with fewer moving parts, works in CI, works from a terminal, and can still be called by any agent with shell access.

## When MCP Becomes Worth Adding

Add an MCP adapter later only if one of these becomes true:

- A target agent cannot run shell commands but can call MCP tools.
- Remote or hosted skill management is required.
- Multiple users need a shared skill service with auth and audit logs.
- The agent needs typed tool calls instead of command-line conventions.
- Interactive MCP Apps/UI are needed.

If that happens, MCP should wrap the same core library and expose these tools:

```text
autoskill.list_skills
autoskill.read_skill
autoskill.create_skill
autoskill.evaluate_skill
autoskill.export_skill
autoskill.append_skill_memory
```

MCP must not become the source of truth. The filesystem skill bank and CLI remain canonical.

## Implementation Order

1. Build core filesystem models for skill packages and manifests.
2. Implement the CLI commands for `init`, `list`, `catalog`, `inspect`, `test`, and `export`.
3. Add `create --from-session` with a template generator that can be replaced by a richer generator.
4. Add test-gated registration.
5. Add append-only skill memory.
6. Create the `autoskill-runner` skill for Codex.
7. Add export targets for other agents.
8. Consider MCP only after v1 proves the CLI workflow.

## Source Basis

- [MUSE-Autoskill paper](https://arxiv.org/abs/2605.27366): skills are lifecycle-managed assets with creation, memory, management, evaluation, and refinement.
- [Agent Skills overview](https://agentskills.io/): skills are folders with `SKILL.md`, optional scripts/resources/references/assets, and progressive disclosure.
- [Anthropic Agent Skills explainer](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills): `name` and `description` are preloaded first; full `SKILL.md` and referenced files are read only when needed.
- [Codex Agent Skills docs](https://developers.openai.com/codex/skills): Codex supports skills in CLI, IDE extension, and app; Codex reads user skills from `$HOME/.agents/skills` and repository skills from `.agents/skills`.
- [Claude Code Agent Skills docs](https://docs.claude.com/en/docs/claude-code/skills): Claude Code reads personal skills from `~/.claude/skills` and project skills from `.claude/skills`.
- [MCP official docs](https://modelcontextprotocol.io/docs/getting-started/intro): MCP is a standard protocol for connecting AI applications to external systems.
- [Codex MCP docs](https://developers.openai.com/codex/mcp): Codex MCP servers are configured through `codex mcp` or `config.toml`, with local STDIO servers started by a command.

## Final Rule

For this project, do not start by building an MCP server.

Build the CLI and skill package lifecycle first. Make agents use it through an `autoskill-runner` skill. Add MCP only when a concrete integration proves shell-based CLI use is insufficient.
