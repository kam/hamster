APPROVED WITH NITS — every round-1 fix (e31570f) checks out against the code; tests 57/57; no regressions
Spec: COMPLIANT (all five acceptance items; item 5 observed, `observed_shell` on the node)
Review bar: none
Deferred decisions: none
Reviewer: dev-lead:code-reviewer (separate agent). Every round-1 fix verified against the code; 57/57; no regressions.

### Low
- Unwritable due record skips the block and goes to the systemMessage rather than queueing. The inject would expire while the tab reads `shell` anyway; kept deliberately.
- `ps` without `-ww` could cut the command column. Fixed after review: `ps -axww -o pid=,ppid=,command=`.
- Carried, informational: exec'd wrappers missed (fails open); command lines echoed (already in transcript).

### Nitpick
- `self.due` temp dir never removed (predates branch); "→" vs "and then" wording; catalog pointer commit after merge.

### Residual
- Follow-up, outside the spec: a running background subagent also keeps the roster `busy` (observed 2026-12-21) and holds the reset; agents run in-process, so this process-tree check cannot see them.
