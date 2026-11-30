APPROVED WITH NITS — AC-CTXM-12 is met, the vendored pair is byte-identical and registered, the pi mirror regenerates with no diff, and both suites pass. The findings below are all Low or Nitpick.
Spec: COMPLIANT — every clause of AC-CTXM-12 is delivered (evidence below).
Review bar: guards an agent session that grows an instruction file past the cap. This diff is prompt and hook-text routing, so no finding falls under the bar.
Deferred decisions: none. The task node defers nothing, and the spec has no `gate` key.

Reviewer: dev-lead:code-reviewer (agent ad684bcce58c2701d), 2026-11-30, on hamster `da17204` (branch feature/multiply-plugins-2026-11-context-map-t-4) plus the monorepo `scripts/check-vendored.py` hunk.

**Spec evidence (AC-CTXM-12):**
- **`/retro` cites the map:** `commands/retro.md:68` reads `${CLAUDE_PLUGIN_ROOT}/references/context-map.md` first.
- **Project fact goes to a rule, `docs/solutions/` or `docs/dev/` before `CLAUDE.md`:** `commands/retro.md:69-70`, plus the new targets "Project solutions doc", "Project reference doc", and "Project CLAUDE.md — last resort" (`commands/retro.md:80-83`).
- **Memory only for user/feedback facts:** `hooks/error-retro.py:254-264`, where step 2 reads "type user or feedback" and the old "feedback or project" is gone.
- **Hook names `docs/solutions/` for project facts:** same span, as `docs/solutions/YYYY-MM-<topic>.md`.
- **Vendored copy:** `cmp` shows the two maps are identical. `scripts/check-vendored.py` lists the pair (`dev-lead/skills/tech-lead/references/context-map.md` → `hamster/references/context-map.md`) and exits 0 with `ok hamster/references/context-map.md`.

**Verification:**
- `python3 -m pytest -q tests`: 224 passed.
- `bash tests/test_hooks.sh`: passed=59, failed=0.
- `python3 tools/pi-package.py hamster` from the monorepo root left the hamster tree clean (no status, no diff). So `pi/prompts/retro.md`, `package.json` and `pi/extensions/hooks-bridge.ts` are generator output.

**`CONTEXT_MAP` path:** `hooks/error-retro.py:52-53` builds it with `abspath` and two `dirname`s, which gives `<root>/references/context-map.md` in all four layouts:
- **Marketplace in-place:** the hook is at `hamster/hooks/`, so the path is `hamster/references/`, which exists.
- **`install.sh` link mode:** `ln -s "$HERE" "$ROOT"` (`install.sh:44`) links the whole checkout. Hook commands get `${CLAUDE_PLUGIN_ROOT}` set to `$ROOT`. The path becomes `~/.claude/hamster-plugin/references/context-map.md`, which resolves through the symlink.
- **`install.sh --copy` mode:** `cp -R "$HERE" "$ROOT"` copies `references/` too.
- **pi:** the bridge leaves `${CLAUDE_PLUGIN_ROOT}` literal in prompts and maps it in the system prompt (`hooks-bridge.ts:118`). This matches the convention `retro.md` already uses for `scripts/rules.py`.

**Consistency with the map:** the routing matches the map's rows for a lesson, a component/reference doc, a hook-catchable mistake, user preferences and the admission test. The gaps are listed under Low.

### Critical
None.

### High
None.

### Medium
None.

### Low
1. **`hooks/error-retro.py:220` and `hooks/_store.py:93-100`: the "Already recorded" list never covers the new project home.** (confidence: high) `existing_lessons` merges Navigator `solutions` hits with auto-memory only; it does not scan `docs/solutions/`. A lesson saved there by an earlier fire is absent from the list. Fix: add a `docs_solutions_lessons(cwd)` listing `docs/solutions/*.md` filenames (cap ~6) to `existing_lessons`; widen `memory_lessons` to user and feedback.
2. **`hooks/error-retro.py:262-263` is stricter than the map and than `/retro`.** (confidence: medium) The hook says "Do not add the lesson to `CLAUDE.md`"; the map admits an any-task gotcha and `commands/retro.md:83` keeps `CLAUDE.md` as a last resort. Fix: "only if it passes the map's admission test", or keep the ban with its reason in one clause.
3. **`commands/retro.md:69-70` (mirrored in `pi/prompts/retro.md:68-69`): the project-specific routing list omits two map rows** (confidence: medium): path-scoped `.claude/rules/<name>.md` and `docs/decisions.md`. Fix: add a "Path-scoped rule" target and mention `.claude/rules/` in step 1, then regenerate pi.
4. **The monorepo catalog is not regenerated yet.** (confidence: high) `plugin.json` is 0.10.0; `.claude-plugin/marketplace.json` still says 0.9.1. Expected next step of the submodule cycle (t-6), along with the `scripts/check-vendored.py` hunk.

### Nitpick
1. `pi/extensions/hooks-bridge.ts:131-133` and `package.json` hunks are generator drift from earlier changes; correct to commit, worth a commit-message line. (confidence: high)
2. `tests/test_retro.py:57-62`: nothing guards `commands/retro.md` citing the map; add a one-line pytest. (confidence: high)
3. `commands/promote.md:2`: lesson sources could name "a `docs/solutions/` file". (confidence: medium)
4. `hooks/error-retro.py:22` docstring needs updating once Low-1 is fixed. (confidence: high)

### Residual (outside the review bar)
None.

## Disposition (lead, 2026-11-30)
Merged on the approved diff `da17204`. Lows 1–3 and Nitpicks 2–4 filed as follow-up task t-9 rather than edited after approval; Low-4 is t-6's catalog step.
