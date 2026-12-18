APPROVED — a covered session now shows its recap to the user only, the empty-recap path behaves as before, and the suites are green.
Spec: NO-SPEC — patch-size change on `feature/recap-always-visible` (572cefd, 0.13.2); I found no task node.
Review bar: none
Deferred decisions: none

**What I verified**
- **Control flow** (hooks/session-recap.py:295–312):
  - Covered session with recap lines: prints `systemMessage` only, with no `hookSpecificOutput`, so the model gets nothing beyond the handoff.
  - Covered session with no recap lines: `return`, which keeps the old rule that an older session is not "the last session".
  - Uncovered session with no recap lines: `continue` to the next candidate, as before.
  - Uncovered session with recap lines: both outputs, as before.
  - The `continue`/`return` logic is correct.
- **Output shape:** a top-level `systemMessage` with no `hookSpecificOutput` is valid SessionStart output.
- **Tests:** `bash tests/test_hooks.sh` gives passed=115 failed=0, and `python3 -m pytest -q tests` gives 237 passed. The covered cases now check that the user sees the recap and the model does not (active handoff, and auto-snapshot after the last record). The uncovered cases now check for `additionalContext`, not just non-empty output, which is a stronger test.
- **Docs:** the README table row and the docstring describe the new split correctly. A grep of the repo's markdown (excluding `docs/reviews/`) finds no other text saying a covered recap is silent.

### Critical
None.

### High
None.

### Medium
None.

### Low
1. **No test for a covered session with no recap lines** (tests/test_hooks.sh, near the handoff block at about line 263; confidence high). The new `if covered: return` inside `if not lines:` is the only branch here that changed meaning: before, a covered session returned before `recap()` ran. No test covers it. If it were changed to `continue`, an older, uncovered session would be recapped to the model with no test failing. **Fix:** add a case with a covered newest session whose transcript has no prompts, an older uncovered session that does have prompts, and assert the output is empty.
2. **`recap()` now runs for covered sessions too** (hooks/session-recap.py:298; confidence high). This adds a transcript parse and git log work to every covered SessionStart, which is the common case after a handoff. The work is bounded and the parse is clipped. No change needed; noted for cost tracking.

### Nitpick
3. **The rule sits in two places** (hooks/session-recap.py:10–14 and README.md:27). The docstring now holds the version history ("Until 0.13.2 …") and the README holds the same rule. That is acceptable for a docstring; just don't add more history to the README row.

### Residual (outside the review bar)
None.
