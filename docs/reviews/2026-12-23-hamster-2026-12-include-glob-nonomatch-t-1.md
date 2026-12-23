APPROVED — the guard skips only the hazard nonomatch removes, fails to "rule applies", and all three suites pass
Spec: COMPLIANT — all 3 acceptance lines are delivered; the rule split goes beyond the spec text but closes a real gap
Review bar: none (reads `default`)
Deferred decisions: none open. `decision_glob_blocks` (ASKED 2026-12-23, "nonomatch in Claude shells") matches the fork the diff takes. I found no other gated choice, so `gate=none` holds.
Lead choices: the `unless_zsh_option` key; newest snapshot as the source; unreadable snapshot means the rule applies; no key on the brace rule; the `=`/spaced split (not yet recorded, see Low 2)

### Critical
### High
### Medium
### Low
1. **The live install needs two files, but the spec and task name one** (confidence high). The live `unquoted-include-glob.json` equals main's version. Copying only the new one drops `rg -g *.md` and `--include *.md` coverage in every session. After merge, install `unquoted-include-glob-spaced.json` first, then `unquoted-include-glob.json` with `--force`. Then run `rules.py list` and `rules.py test`.
2. **The split is not recorded** (high). The task node has only `chose_source`, and the spec's Change section still describes one rule. Fix: add `chose_split=2026-12-23 LEAD: … — spaced globs still expand under nonomatch` to the node and update the spec line.
3. **`setopt` lines inside function bodies count as set options** (high; reproduced). `hooks/_rules.py`, `shell_options()`: `ln.strip()` means a snapshot holding `f () {\n\tsetopt nonomatch\n}` skips the rule. Real option lines are unindented and function bodies are tab-indented. The newest real snapshot has no such line, and the cost would be one zsh "no matches found" retry. Fix: test `ln.startswith("setopt ")` and strip only the tail; add that test case.
4. **`rules.py check` does not explain a skipped rule** (high, from reading). `scripts/rules.py` `cmd_check` prints a note for `when`-gated rules but none for this key. Under nonomatch, `check Bash "grep --include=*.md x"` says only "no rule fires". Fix: add the same kind of note for rules carrying `unless_zsh_option`.
5. **`CLAUDE_CONFIG_DIR` is ignored** (medium). The Claude Code binary's own text places snapshots under `$CLAUDE_CONFIG_DIR or ~/.claude`; the hook reads only `~/.claude`. With a custom directory the rule keeps applying, or reads a stale snapshot. Fix: fall back through that variable.

### Nitpick
1. `--include=[a-z` (unclosed bracket) still aborts with "bad pattern" under nonomatch, because that is a separate zsh option. Cost: one retry. No change needed.
2. The README's example rule reuses the id `unquoted-include-glob` without the new key. It is still valid as an illustration.

### Residual (outside the review bar)

**What I checked**
- **Suites:** `rules.py test` gave 12 ok, `test_hooks.sh` passed=120 failed=0, pytest 326 passed and 2 subtests. The 12 are the installed rules, so they include the old live glob rule; pytest covers the new fixtures.
- **Test isolation:** I re-ran `test_hooks.sh` and pytest with the snapshot variable pointing at a nonomatch snapshot; results were identical. The suites will not break once real snapshots carry the option.
- **Failure and speed:** every error returns an empty set, including a file deleted mid-scan. The read took 0.5 ms on the real 15-file directory. It happens only after a keyed rule's pattern matches, once per hook run.
- **Newest-file choice:**
  - A stray newer file without the option makes the rule apply, which is safe.
  - An mtime tie or another session's snapshot can pick wrongly in either direction. That costs one block or one zsh abort, which the spec accepts.
  - There is no size cap; real files are about 30 KB, so I would not add one.
- **Old rule vs the pair:** 13 mixed command shapes in both modes, 26 runs. 25 were identical. The other is an improvement: `rg --glob=*.md -g *.rb x` now gets both globs quoted, where the old rule missed the first. I found no lost shape and no new false positive.
- **`=` forms under real zsh with nonomatch:** `~/x*`, `=ls*`, `!*.md`, `*(a|b)`, `<1-3>*`, `^a*`, `**/*.md` and `*.md,x` all arrive intact.
  - `*.md(N)` vanishes in bare zsh, but the Bash tool's shell sets `nobareglobqual`, so that qualifier form should not apply there.
  - Expansion would need a path literally named `--include=…`, so skipping is safe.
- **Key validation:** rejects empty, underscored, integer and list values.

**Not verified:** that a real snapshot carries the option. `~/.zshrc` was edited at 17:41 and the newest snapshot I saw is from 17:35, so none has `setopt nonomatch` yet. Sourcing `~/.zshrc` with `CLAUDECODE=1` does list `nonomatch`; without it, it does not. I could not confirm that Claude Code sets `CLAUDECODE` while taking the snapshot. If it does not, the change is harmless but saves nothing. After restarting a session, run `grep -l '^setopt nonomatch' ~/.claude/shell-snapshots/*.sh`.

No CLAUDE.md in the hamster repo; I used the monorepo's.

Files: /Users/kam/Projects/smile/multiply-plugins/hamster/hooks/_rules.py, /Users/kam/Projects/smile/multiply-plugins/hamster/scripts/rules.py, /Users/kam/Projects/smile/multiply-plugins/hamster/tests/fixtures/rewrite-rules/
