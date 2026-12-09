APPROVED — dev-lead:code-reviewer, round 2. All round-1 fixes hold; no path runs the cd unwrapped under auto; no Critical/High/Medium remains.

Spec: COMPLIANT — all four t-2 acceptance items delivered, with tests that re-run each prescription.
Review bar: crafted shell spellings, copied hook code and raw file writes are residuals.
Deferred decisions: decision_review_bar ASKED ef78048758cb verified (last ledger line for the qhash, entrypoint cli, answer matches). Lead choice auto_only followed.

Tests: dev-lead `python3 hooks/test_guards.py` 807 OK (2026-12-09, after ec67278); WorktreeCdGuard ExploreModelRouter GitGuardT10Holes 67 OK after 60135bb. hamster `pytest -q tests` 236 passed, `tests/test_hooks.sh` 69 passed; `tests/test_rules.py` 92 passed after review fixes.

## Round 2 findings (all addressed in 60135bb unless noted)

- L1 Rule 10 named "Run instead:" but hamster prints "Run instead, with command:" / "with fields:" JSON — Rule 10 reworded.
- L2 collision note promised a hamster fix that may not come — now "may".
- L3 env strip removed GIT_CONFIG_GLOBAL/SYSTEM too — narrowed to COUNT/KEY_n/VALUE_n/PARAMETERS.
- L4 crash in `_rewrite_collision` hid the prescription — wrapped, falls back to a note.
- Nits: `_emit` docstring order, module-state comment; zsh `^` residual excluded from the `-C` form. Hamster `again`-path test: not added (nit).

## Round 1 (REQUEST-CHANGES, fixed in 845385c)

- H1 globs in the `git -C` prescription expanded in the session cwd — glob/brace/tilde/history chars take the subshell.
- M1 gate 7 + hamster rewrite prescriptions blocked each other — gate 7 names the collision; two-step chain tested through both hooks; Rule 10 "once per message".
- M2 cross-hook test skipped 4 of 7 hooks — every registered script called, static updatedInput allowlist.
- L1 gate 7 auto block fired before later gates — held in `_AUTO_BLOCK` until `_emit`.
- Lows: hamster warn notes kept, multi-field JSON, vendored rule fixtures, Rule 10 scoped, hooks.json description.

Side fix (ec67278): test_guards.py stripped of inherited refguard GIT_CONFIG_* env — 57 false failures, also on main.
