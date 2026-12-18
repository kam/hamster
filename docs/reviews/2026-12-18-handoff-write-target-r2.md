APPROVED — all round-1 findings fixed; the named-file update re-points `branch:`, the path-vs-title rule is explicit, `new: <title>` creates a handoff without asking
Spec: NO-SPEC — patch lane, branch feature/handoff-write-target, commits 87a5098..a08956a
Review bar: none
Deferred decisions: none

Reviewed: `git diff 87a5098..a08956a`: `skills/handoff/SKILL.md` (mode table, write step 1), `README.md:33`, plus the r1 review record. Version stays 0.13.1, which is right because it is still unreleased on the same branch.

Round-1 fixes:
- **M1 — fixed.** `SKILL.md` step 1: a named file whose `branch:` is merged into `HEAD` (`git merge-base --is-ancestor`), or whose branch is gone, gets `branch:` set to the current branch. The loader finds it again.
- **L1 — fixed.** The argument is a file when it ends in `.md` or contains `.claude/handoffs/`; anything else is a title.
- **L2 — fixed.** Only a top-level `.claude/handoffs/*.md` with `status: active` qualifies, never `archive/`. Anything else is an error.
- **L3 — fixed.** The README row lists `/handoff [<title>|<file>]`.
- **Nitpick — fixed.** The table now says "named handoff file".

### Critical
None.
### High
None.
### Medium
None.
### Low
- **L4. The `new:` form is missing from the mode table and has no summary suffix.** `SKILL.md:26` and step 1. Confidence: medium. Step 1 accepts `new: <title>`, but dev-lead's ship passes `new: <title> — <summary>`. The `<file>` form documents `[— <summary>]`; the `new:` form does not, so the summary could be read as part of the title. Fix: add `/handoff new: <title> [— <summary>]` to the write row and say the text after `—` is the summary.
- **L5. "Branch no longer exists" also re-points abandoned branches.** Step 1. Confidence: low. A handoff whose branch was deleted without merging also moves to the current branch and loads there. Callers like `/ship` only pass merged work, so ordinary use does not hit this. Fix, optional: re-point only when the branch is merged, or when the caller says it merged.
### Nitpick
None.
### Residual (outside the review bar)
None.

Tests: instruction-text-only change; no suite applies.
