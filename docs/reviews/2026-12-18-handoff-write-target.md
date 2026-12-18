APPROVED — write mode's named-file path is sound and agrees with what /ship passes; two clarity gaps remain
Spec: NO-SPEC — patch lane, branch feature/handoff-write-target, commit 87a5098
Review bar: none
Deferred decisions: none

Reviewed: `git diff main...feature/handoff-write-target`: `.claude-plugin/plugin.json` 0.13.0 → 0.13.1 and `skills/handoff/SKILL.md` (mode table and write step 1). I read write and done modes in full, plus `scripts/handoff-tidy.py` `done()`/`_resolve` and the `handoff-load.py` selection docstring.

Cross-plugin agreement: the write form `/handoff <file> [— <summary>]` matches ship's `<file> — <summary>`. Done mode's `<name>` takes a path, file name, stem or unique stem part on any branch (`handoff-tidy.py done` → `_resolve`), so it accepts whatever ship passes. Exit 2 on several matches is documented.

### Critical
None.
### High
None.
### Medium
- **M1. The named-file update never says what happens to `branch:`.** `skills/handoff/SKILL.md:47-51` (step 1) and step 5 ("Set the frontmatter … `branch`"). Confidence: medium. When /ship names a handoff whose `branch:` is the merged feature branch, step 5 can be read as "reset branch to current" or "leave it". If it stays `feature/x`, the loader (selection is `branch:` == current branch) never loads that handoff on `main` again. The ship SHA and next action are then lost to the next session. Fix: one clause in step 1's named-file branch, e.g. "keep its `branch:` unless the caller has merged that branch; then set `branch:` to the current branch." Or state plainly that the named file keeps its branch and callers must close it with done mode.
### Low
- **L1. The rule that tells a path from a title is underspecified.** `SKILL.md:47-50`. Confidence: medium. "An existing handoff path or file name" is a path. "A path that does not resolve to an `active` handoff is an error". Neither says how a non-existent argument is classed, so a title containing `/` (e.g. "auth/login refactor") or ending in `.md` could be refused as a bad path. The opposite case, a title equal to an existing file name, is practically unreachable because file names carry a date and branch prefix. Fix: "treat the argument as a path when it ends in `.md` or contains `.claude/handoffs/`; anything else is a title."
- **L2. Files under `archive/` and non-manual statuses are not named.** `SKILL.md:48`. Confidence: low. "Under `.claude/handoffs/`" includes `archive/`. The active-only rule already errors on `done`, `superseded` and `auto-snapshot` files, so the outcome is correct, but naming `archive/` saves a read. Fix: "top-level `.claude/handoffs/*.md` only."
- **L3. README mode row is stale.** `hamster/README.md:33` lists `/handoff`, `resume`, `list`, `done [<name>]` but not the new `/handoff <file>` form. Fix: add it to the row.
### Nitpick
- The table row says "or the named file" while step 1 says "path or file name"; one term would read better.
### Residual (outside the review bar)
None.

Tests: instruction-text-only change, no code touched, no suite applies. Version bump present; the catalog regen and pointer commit are the monorepo's step.
