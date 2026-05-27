# Autoskill

Autoskill is a stdlib-first CLI for managing filesystem skill packages.

```bash
autoskill init
autoskill create --from-session ./session-notes.md --name pdf-excel-diff
autoskill test pdf-excel-diff
autoskill register pdf-excel-diff
autoskill export pdf-excel-diff --target codex
autoskill memory append pdf-excel-diff --message "Observed failure mode..."
```

The default home is `~/.autoskill`; set `AUTOSKILL_HOME` to override it.
Registered skills live under `skills/`, drafts under `staging/`.
