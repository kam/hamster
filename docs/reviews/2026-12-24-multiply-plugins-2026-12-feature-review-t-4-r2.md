APPROVED — all four round-1 Mediums and all six Lows are closed; what is new is two Lows and three Nitpicks, none of which contradicts a script
Spec: COMPLIANT — AC-FRM-9, 10 and 11 met; the M1 and M2 gaps under AC-FRM-10 are fixed
Review bar: agent accidents through `task.py` and `/ship`; a doc line that contradicts the scripts holds the merge
Deferred decisions: none (t-4 opens no fork)
Lead choices: none on the node

Scope: `709f4c3..6f735c5`, 9 files, +18/-16. HEAD is 6f735c5; hamster is still at ad3f383.

### Round-1 findings

| ID | State | Evidence |
|---|---|---|
| M1 | Closed | `git-workflow.md:18` and `:31` except `follow-up`. Matches `feature_mode_spec` (returns "" for a follow-up, so its base is `main`) and `integrate`, which refuses one. |
| M2 | Closed | `navigator-store.md:122` carries the mode's `dropped` + `integrated=reverted` form. Wording nit below. |
| M3 | Closed | `navigator-store.md:74` and `next-task.md:15` send a `review` task without `integrated` to `task.py integrate`, which accepts `doing` or `review`. The mirror has the same edits. |
| M4 | Closed | Follow-ups says to insert with `--blocked-by`, a real and repeatable `navigator insert` flag. `next-task.md:16` and `standup.md:18` both deny a `follow-up` the integrated-blocker exception, so it stays held until its blockers are `done` or `dropped`. `next-task.md:19` names the feature review. Leaving hamster unchanged is right. |
| L1 | Closed | `phase-5-completion.md:5` matches its steps 4 and 5, and the record check in `integrate`. |
| L2 | Closed | Matches `TASK_STEM_SPEC_RE` (`<spec>-t-<n>`), `need_spec_field`, and the `main` base for any other slug. |
| L3 | Closed | `ready --spec` judges the newest `<spec-stem>` record, so an accepted finding does need an approving `-r3`. |
| L4 | Closed in `feature-review.md` | The sibling doc still says the opposite: N1. |
| L5 | Closed | `parallel-and-review.md:7` covers both paragraphs named in round 1. |
| L6 | Closed | Undo says the redo carries the `high-risk` and `sec` tags, which `is_risky` reads. |
| Nit 1 | Closed | `--resume` from the linked worktree matches `own_place` in `claim`. |
| Nit 2 | Closed | `SKILL.md:55` points to the mode; the file is 168 lines, under 250. |
| Lead's addition | Correct | `task-decomposition.md:125`: `integrate` leaves an ordinary task at `review` with no `reviewed`, by design. |

### Critical
None.

### High
None.

### Medium
None.

### Low
- **N1 `parallel-and-review.md`, Parallel Execution, "Use `isolation: "worktree"` on the Agent tool" and the example under it.** Confidence high.
  - `feature-review.md` > Builders now says to spawn without it. The new line 7 only redefines `main`, so a lead reading this section alone still isolates the builder and gets a second tree off the claimed branch.
  - It contradicts another doc, not a script, so it does not hold the merge.
  - Fix: extend line 7 with "and spawn builders without `isolation`: `claim --worktree` has made the tree".
- **N2 `parallel-and-review.md`, "Integration pattern" (cherry-pick, patch-apply, transcription).** Confidence medium.
  - Read with line 7's substitution, these are ways onto the shared branch that skip `integrate`, so `integrated` and `tests` are never set. `ready --spec` would then report the task as not integrated, so nothing ships unseen.
  - An earlier paragraph already says the lead integrates in this mode.
  - Fix: add "not in feature review mode: `task.py integrate` only" to that heading line.

### Nitpick
- `navigator-store.md:122`: the comment ends "too" after a command that sets `--status todo`. Merged into one call, that is `--status` twice, which exits 2. Say "instead of `--status todo`". `reverted=` belongs only to the undo on `main`.
- `phase-5-completion.md:5`: "replaces step 5's merge" leaves step 5's push and clean-up standing for a risky task, though the shared branch is not pushed and `/ship` cleans up. "Replaces step 5's merge, push and clean-up" is exact.
- `next-task.md:19`: the feature review is named only when no candidate is free. If another spec has an unblocked `todo`, step 4 takes it and says nothing of the waiting review. A clause in step 8 would cover it.

### Residual (outside the review bar)
None new. The hand merge stays documented in `feature-review.md` > What nothing enforces.

### Checks
- Read against the code: `claim`, `integrate`, `ready`, `ready --spec`, `record_problem` and `field_pass` in `task.py`; `TASK_STEM_SPEC_RE`, `VERDICT_SCAN_LINES` and `spec_approval_problem` in `merge_gates.py`.
- Not opened this round: `review-record.py`. No changed line makes a new claim about it.
- Not run: test suites (no code changed) and `pi-package.py`. Mirror parity was read from the diff.
- Nothing was modified.
