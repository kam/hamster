APPROVED — the hook moved with only the intended changes, the 35 ported tests and 7 new ones pass, and the removed recap branch is provably unreachable
Spec: NO-SPEC — plugin repo, patch-style move; checked against the brief in the review request
Review bar: none
Deferred decisions: none — "ship in hamster, not dev-lead" was settled before review; this diff carries it out.

Scope: `git -C hamster diff 572cefd..feature/recap-always-visible` (b237a2a, c6c166a). The hook was diffed against `git -C dev-lead show fix/agent-term-reset:hooks/agent-term-reset.py`.

Drift check. The hook diff against the dev-lead copy contains only:
- the docstring;
- the `MARKER` rename and the "dev-lead" → "hamster" message prefixes;
- `claude_home()` and the due dir (`HAMSTER_HANDOFF_DUE_DIR` → `HAMSTER_STATE` → `CLAUDE_HOME/hamster`);
- `_json()` and `next_command()`;
- `HAMSTER_SCRATCH_DIRS`, falling back to `DEV_LEAD_SCRATCH_DIRS`;
- the `HAMSTER_RESET=0` early return;
- `next_command()` in the probe argv, the inject argv, the MERGED text, the refused-inject message and the block message.

Merge detection, reflog handling, `handoff_names_merge`, snapshot detection, the `stop_hook_active` / `blocked` logic and fail-open all match byte for byte. `HAMSTER_STATE` / `CLAUDE_HOME` use the same layout as `hooks/_common.py:346-351` and `_lm.py` (config at `<state>/config.json`).

Tests:
- `python3 -m pytest -q tests`: 278 passed.
- `bash tests/test_hooks.sh`: passed=115 failed=0.
- `AgentTermAutoReset` has 35 tests, the same count as the dev-lead class. `NextCommand` adds 6 tests and the reset class adds 1 (`HAMSTER_RESET=0`).

c6c166a check. `read_session` sets `s["last_prompt"]` only next to `s["prompts"].append(t)` (session-recap.py:163-164). `recap()` returns None only when `prompts` is empty (:239-240). In that case `last_prompt` is None, `cutoff["active"]` is None, and `covered_by_handoff` returns False at :202. So `not lines and covered` cannot happen, and dropping the branch changes no behaviour. The claim holds.

hooks.json: PostToolUse (Bash) is new, and `agent-term-reset.py` is appended to the existing Stop group after error-retro and decision-stop.
- Hooks in one event run in parallel, so list order does not set exit-2 precedence. When decision-stop or error-retro blocks on the same Stop:
  - If a handoff already names the merge, the reset is queued while the model continues on the other block.
  - If not, both blocks reach the model at once. On the retry (`stop_hook_active`), a handoff naming the merge still queues the reset. Without one the due record is dropped and no reset happens, as designed.
- This interaction is not new. Under dev-lead the hook sat in another plugin's Stop list, and plugins' Stop hooks also run in parallel. Whether `agent-term inject` waits for the prompt to go idle before typing `/clear` decides whether a queued reset can land while a blocked turn continues. That depends on agent-term and I did not verify it.

README row added; version 0.14.0 in `plugin.json`.

Self-contained rule: holds. hamster types `/next-task`, a command name the CLI resolves, and reads `enabledPlugins` keys from `settings.json` by name. It opens no path into dev-lead and imports nothing from it. If dev-lead is absent, it falls back to `/standup`, which is hamster's own skill.

### Critical
None.

### High
None.

### Medium
None.

### Low
- **Project-scope settings ignored.** hooks/agent-term-reset.py:118. `next_command()` reads only `CLAUDE_HOME/settings.json`. A user who enables dev-lead only in a project's `.claude/settings.json` or `settings.local.json` gets `/standup`, not `/next-task`. Fix: also read `<top>/.claude/settings.json` and `settings.local.json` (top is already known on the Stop path), or document "user-scope only" in the README row. Confidence: high that the gap exists; low impact, because `reset_next` / `HAMSTER_RESET_NEXT` override it.
- **`DEV_LEAD_SCRATCH_DIRS` fallback untested.** tests/test_agent_term_reset.py:336-360. No test covers the fallback (hook :127). Fix: add one case with only `DEV_LEAD_SCRATCH_DIRS` set. Confidence: high.
- **Scratch test can read the caller's shell.** tests/test_agent_term_reset.py:350. `test_scratch_roots_default_and_ignored_entries` builds its env from `os.environ` and strips only `HAMSTER_SCRATCH_DIRS`. A developer shell that exports `DEV_LEAD_SCRATCH_DIRS` now changes the "default" result through the new fallback. Fix: strip `DEV_LEAD_SCRATCH_DIRS` too. Confidence: medium.

### Nitpick
- **Docstring dropped the probe condition.** hooks/agent-term-reset.py:28-29. The PostToolUse paragraph no longer says the record is written only "if `agent-term inject --probe` exits 0". The code still probes (`armed()`); restore the clause.
- **Duplicated helper.** hooks/agent-term-reset.py:89. `claude_home()` copies `_common.claude_home()`. Keeping the hook standalone is defensible (dev-lead's copy was, and `_common.state_dir` creates dirs on demand), so this is optional.
- **Settings read many times per run.** `next_command()` re-reads `config.json` and `settings.json` up to three times in one run. Harmless; it could be computed once.

### Residual (outside the review bar)
None.
