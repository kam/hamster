APPROVED — `next_command()` merges user, project and local settings the way Claude Code does, the three earlier Lows and two of the nits are fixed, and the suites pass
Spec: NO-SPEC — follow-up fix to the review record `2026-12-18-agent-term-reset-move.md` (Low 1, Low 2, Low 3, nits 1 and 3)
Review bar: none
Deferred decisions: none

Scope: `git diff main...fix/reset-next-project-settings` (bde9338). It touches 4 files: the hook, its tests, the README row and `plugin.json` (0.14.1).

Fixes from the prior record:
- **Low 1, project settings scope:** fixed at `hooks/agent-term-reset.py:131-156`. `enabledPlugins` is merged with `dict.update` in this order: user `settings.json`, then the project's `.claude/settings.json`, then `.claude/settings.json.local`'s sibling `settings.local.json`. A later scope wins key by key, so `dev-lead@local-plugins: false` in user settings and `true` in the project resolves to `/next-task`.
  - The project comes from `CLAUDE_PROJECT_DIR` when that directory exists. Otherwise it is the nearest parent of the payload `cwd` that holds a `.git` entry, found without a git call.
  - The precedence order is unchanged: `HAMSTER_RESET_NEXT`, then `reset_next`, then settings. The docstring and README now state it in that order.
- **Low 2, `DEV_LEAD_SCRATCH_DIRS` fallback untested:** fixed. The `scratch3` case sets only `DEV_LEAD_SCRATCH_DIRS`.
- **Low 3, test env could leak the developer's shell:** fixed. The default-roots case strips both scratch variables.
- **Nit 1, probe clause missing from the docstring:** restored.
- **Nit 3, settings read repeatedly:** fixed. `main()` resolves the command once from the payload `cwd`. The module-level `_NEXT` cache then serves the probe, the inject and every message. Each hook run is its own process, so the cache cannot go stale between runs.

Tests:
- `python3 -m pytest -q tests`: 281 passed.
- `bash tests/test_hooks.sh`: passed=115 failed=0.
- `CLAUDE_PROJECT_DIR=<monorepo> pytest tests/test_agent_term_reset.py`: 44 passed.
- New cases:
  - the user-off / project-on / local-off override chain;
  - project found from a subdirectory `cwd` without `CLAUDE_PROJECT_DIR`;
  - an end-to-end armed merge whose message and fake `agent-term` argv both carry `/next-task` from project settings.
- `NextCommand` strips `CLAUDE_PROJECT_DIR` and passes an empty temp dir as `cwd`, so the real checkout's settings cannot reach it.

Correctness:
- A malformed `cwd` in the payload (not a string) raises `TypeError` in `os.path.abspath`. The `__main__` fail-open catches it and exits 0, the same as a malformed payload before this change.
- A non-dict `enabledPlugins` is ignored.
- The self-contained rule still holds. The hook reads settings files and matches plugin names; it opens no dev-lead path.

### Critical
None.

### High
None.

### Medium
None.

### Low
- **Fallback can stop at a submodule.** hooks/agent-term-reset.py:117-123. Without `CLAUDE_PROJECT_DIR`, the walk stops at the first `.git` entry, which in a submodule is a file. A session started at a monorepo root with its `cwd` inside a submodule then reads the submodule's `.claude/` and not the root's. Claude Code sets `CLAUDE_PROJECT_DIR` for hook processes, so this needs that variable to be unset, which is rare. Fix (optional): note in the docstring that the fallback finds the innermost repo. Confidence: medium.

### Nitpick
- **Resolution runs on every Bash call.** hooks/agent-term-reset.py:391. `next_command()` now runs on every PostToolUse Bash in an agent-term tab, before the `MERGE_WORD` filter: up to 4 small JSON reads plus a directory walk, where before it ran only on a merge. That is milliseconds. Resolving lazily on first use, passing `cwd` down, would keep the cache and skip the work on non-merge commands. Optional.
- **Not every settings scope is read.** Managed or policy settings and the `--settings` CLI file are not merged. They are an unlikely place to enable dev-lead, and `reset_next` / `HAMSTER_RESET_NEXT` override it anyway.

### Residual (outside the review bar)
None.
