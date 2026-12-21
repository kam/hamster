REQUEST-CHANGES — code sound, tests 57/57; acceptance item 5 (observe roster `shell`) had no evidence and the README row was stale
Spec: GAPS (item 5 unobserved at review time)
Review bar: none
Deferred decisions: none
Reviewer: dev-lead:code-reviewer (separate agent), round 1, commit 4e32cb1

Scope: `git -C hamster diff main...fix/multiply-plugins-2026-12-reset-background-command-t-1` — `hooks/agent-term-reset.py`, `tests/test_agent_term_reset.py`, both manifests to 0.15.1.

Lead choice: `chose_target` — the spec's dev-lead files were removed 2026-12-18; the change lands in hamster. Two-way door, no finding.

### Critical
None.

### High
- **[Spec] Acceptance 5 unconfirmed.** `shell` was inferred from agent-term source (`tabstatus.rs:55`), not observed.

### Medium
- **[Docs] README.md:28** reset row omits the background-command hold.
- **[Correctness] Subagent shells count.** A running subagent's Bash wrappers are children of the same `claude`; the block text told the model to `kill <pid>`.

### Low
- `kill <pid>` on the named program can orphan its children (e.g. `node vite` under `npm run dev`); prefer TaskStop.
- When the due record cannot be written, `os.remove` likely raises and the systemMessage never prints.
- A wrapper that execs its program is missed (falls back to today's behaviour). Informational.
- Command lines echoed (cut to 120 chars). Already in the transcript. Informational.

### Nitpick
- `import time` inside a test method; temp `CLAUDE_HOME` dirs never removed; package.json 0.12.1 → 0.15.1 drift fix noted in commit body.

## Fixes (e31570f)
- High: observed 2026-12-21 — roster `~/.claude/sessions/68694.json` read `busy` → `shell` at 15:12:23 when the turn ended with only a background `sleep 75` running, back to `busy` at 15:13:35 when its completion woke the session. Recorded on the task node as `observed_shell`. An earlier 90 s run read `busy` throughout while a background subagent ran.
- README row: one sentence on the hold and the systemMessage fallback.
- Block text: TaskStop on the background task (ends the whole tree); a subagent's command — wait for or TaskStop the agent, never kill its pid.
- `os.remove` before the systemMessage wrapped in `try/except OSError`.
- Test nits: `import time` at module scope; `addCleanup(shutil.rmtree, …)` on both temp homes.
- Not changed: exec'd wrappers and command echo (informational, fail open / already in transcript).

## Round 2 (e31570f) — APPROVED WITH NITS
Spec: COMPLIANT (all five acceptance items; item 5 observed, `observed_shell` on the node)
Reviewer: dev-lead:code-reviewer (separate agent). Every round-1 fix verified against the code; 57/57; no regressions.

### Low
- Unwritable due record skips the block and goes to the systemMessage rather than queueing. The inject would expire while the tab reads `shell` anyway; kept deliberately.
- `ps` without `-ww` could cut the command column. Fixed after review: `ps -axww -o pid=,ppid=,command=`.
- Carried, informational: exec'd wrappers missed (fails open); command lines echoed (already in transcript).

### Nitpick
- `self.due` temp dir never removed (predates branch); "→" vs "and then" wording; catalog pointer commit after merge.

### Residual
- Follow-up, outside the spec: a running background subagent also keeps the roster `busy` (observed 2026-12-21) and holds the reset; agents run in-process, so this process-tree check cannot see them.
