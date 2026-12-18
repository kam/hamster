REQUEST-CHANGES — `done` corrupts the frontmatter of any handoff that has no `updated:` line
Spec: NO-SPEC — no Navigator node `task/handoff-list-done`; reviewed against the stated goal
Review bar: none
Deferred decisions: none

Branch `feature/handoff-list-done` (3a832c7, hamster 0.13.0). `bash tests/test_hooks.sh`: 105 passed, 0 failed. `pytest -q tests`: 237 passed. I ran both on a `git archive` snapshot and reproduced the findings in a throwaway repo under /tmp.

### Critical
(none)

### High
- **`done` destroys the frontmatter when `updated:` is missing.** `scripts/handoff-tidy.py:229`. Confidence: high (reproduced). `end` is an index into the original `text`, but line 225 has already shortened `head` by rewriting `status: active` to `status: done` (2 chars shorter). `head[:end]` therefore slices 2 chars past the closing fence. Input: `created:` but no `updated:`. Output:
  ```
  created: 2026-03-01T00:00
  -
  updated: 2026-12-18T11:01--
  # Handoff: NoUpd
  ```
  The file has no closing `---`, so `frontmatter()` returns `{}` and `read_handoffs` drops it. The handoff never loads, never lists and never archives, and the script still prints "closed" with exit 0. Fix: insert `updated` before the status rewrite, or find the fence again in the new head (`i = head.rfind("\n---")`). Add a test fixture with no `updated:` line. All three current fixtures have one, which is why the suite passes.

### Medium
- **The write-mode option "keep both active" does not last.** `skills/handoff/SKILL.md:51`. Confidence: high (`hooks/_common.py` `archive_stale`). At session start the loader archives every `active` handoff on the branch that is more than `HANDOFF_STALE_DAYS` (7) older than the newest active one. A workstream the user chose to keep stops being listed and noticed about a week after the other one moves on, and nothing tells the user. Fix: say so in the skill's question, or exempt handoffs whose task differs from the newest one (for example a `keep: true` frontmatter key) from the stale rule.
- **The new `done` paths have no tests.** `tests/test_hooks.sh:151-177`. Confidence: high. Untested: a missing `updated:` line (the High above), a BOM, CRLF, a tracked file being refused, a path reference, `--dir`, and a `status:` line in the body. Fix: add fixtures for each. A BOM file keeps its BOM (verified), and a `status:` in the body is safe because the rewrite only touches `head`. Both still deserve a keep-test.

### Low
- **A relative path resolves against the process cwd, not `--dir`.** `scripts/handoff-tidy.py:186-187`. Confidence: high (reproduced). `done .claude/handoffs/r.md --dir /repo`, run from elsewhere, exits 1 with "no active handoff matching". Fix: when `p` is relative and `--dir` is given, resolve it against the repo top.
- **CRLF files are rewritten to LF.** `scripts/handoff-tidy.py:221,233`. `read_text`/`write_text` with the default newline translation change every line ending. Confidence: high (reproduced). Fix: open with `newline=""` on read and write, and build the inserted lines with the file's own line ending.
- **Invalid UTF-8 crashes with a traceback.** `scripts/handoff-tidy.py:221`. `read_handoffs` reads with `errors="replace"`, so a non-UTF-8 file can be selected, and `done` then rereads it strictly and raises `UnicodeDecodeError`. Fix: catch the error and print a one-line refusal with exit 1. Do not write replacement characters back.
- **A failed write leaves the temp file behind, and there is no fsync.** `scripts/handoff-tidy.py:232-234`. `os.replace` is atomic, but the temp file stays if `write_text` raises, and a crash between write and replace can leave a zero-length temp. The `*.md` glob ignores `.x.md.tmp`, so this is harmless to the loader. Fix: `try/finally` unlink, plus an optional `os.fsync`.

### Nitpick
- **`## Audit logging` counts as the audit section.** `scripts/handoff-tidy.py:199`. Confidence: high (reproduced): the entry was appended under `## Audit logging`. Fix: reuse `HISTORY_HEADING`/`is_history`, as `split` does at line 64, or anchor with `(?:\s*$|\s*[:(—–-])`.
- **A duplicate `status:` key splits the parser and the rewrite.** `scripts/handoff-tidy.py:225`. `frontmatter()` keeps the last key and the rewrite changes the first. A file with two `status:` lines (`superseded`, then `active`) stays active after `done`. This is rare. Fix: rewrite every `^\s*status:` line in the head, and match the parser's leading-whitespace tolerance.
- **The skill says "stem"; the script matches the file name.** `skills/handoff/SKILL.md` Done step 1 says "a unique part of the stem", but `_resolve` matches substrings of the whole file name, `.md` included, so `done md` matches everything and exits 2. Harmless. Align the wording or match on `stem`.
- **`is_tracked` runs twice for current-branch actives.** `list` calls it once per active in `_actives` and again in `handoff_candidates`. One git subprocess each; fine at handoff counts.

### Residual (outside the review bar)
(none)

### Checked and sound
- Loader (`hooks/handoff-load.py:183-222`): `_print_load` uses only its parameters, `return` semantics are unchanged, the sibling notice prints names only (no bodies), and `main()` stays inside the fail-open `try/except → exit 0`. The notice adds about 200 chars outside the body cap, which is acceptable.
- Tracked handoffs are excluded from `list` and `done` (verified: exit 1).
- Other branches: bare `done` filters on the current branch, and a named `done` works across branches (tested).
- Exit codes 0, 1 and 2 match the docstring and the skill.
- The `status:` rewrite is confined to the frontmatter head, so body text such as `status: active` is untouched (verified).
- README row and `plugin.json` bump are present.
