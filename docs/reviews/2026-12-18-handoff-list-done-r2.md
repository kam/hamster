APPROVED — the High is fixed and every earlier Medium and Low either holds or was declined with a stated reason
Spec: NO-SPEC — no Navigator node; reviewed against the stated goal
Review bar: none
Deferred decisions: none

Ran on a `git archive` snapshot of 175bf41: `tests/test_hooks.sh` 115/115, `pytest -q tests` 237/237. I re-ran the round-1 High repro (`created:` only, plus `status: active` in the body). The frontmatter now closes cleanly, `updated:` is appended before the closing fence, the body line is untouched, and the audit section is added.

### Earlier findings
- **High: frontmatter corruption. Fixed.** `_close_frontmatter` (`scripts/handoff-tidy.py` ~213) rewrites line by line, every `status:` and `updated:` line is replaced, and `updated:` is added when absent. A file with no exact `---` closer is refused (exit 1) and never rewritten.
- **Medium: "keep both" ages out. Resolved by documentation.** `skills/handoff/SKILL.md:52-54` now warns about `HANDOFF_STALE_DAYS`. Declining the exemption key is a reasonable call.
- **Medium: tests. Fixed.** 10 new checks cover every case listed in round 1.
- **Low: relative path vs `--dir`. Fixed.** `_resolve(..., base=cwd)`.
- **Low: CRLF. Fixed.** The script detects CRLF and restores it on write.
- **Low: non-UTF-8. Fixed.** It prints a one-line refusal and exits 1.
- **Low: temp file and fsync. Fixed.** fsync is added and the `finally` block unlinks the temp file.
- **Nit: `## Audit logging`. Fixed.** It now matches the anchored `AUDIT_HEADING`.
- **Nit: duplicate `status:` key. Fixed.** Every `status:` line is rewritten.
- **Nit: stem vs file name. Fixed.** Part matches now run on the stem, and the skill says "case-insensitive".
- **Nit: double `is_tracked` call. Declined.** The cost is trivial, and I accept that.

### Critical
(none)

### High
(none)

### Medium
(none)

### Low
(none)

### Nitpick
- **A closing fence of `----` or `---x` is refused by `done` but accepted by the loader.** `scripts/handoff-tidy.py` ~253. `frontmatter()` in `hooks/_common.py` treats any `\n---` as the closer. `done` refuses such a file, so the handoff stays active and the user must close it by hand. This fails safe. Confidence: high (read). Fix: optional; match the loader's rule or leave as is.
- **The rewrite drops the file's mode.** `scripts/handoff-tidy.py` ~267. `open(tmp, "wb")` creates the file with umask defaults, so a handoff with custom permissions loses them on `done`. Fix: `os.chmod(tmp, path.stat().st_mode)` before `os.replace`. Confidence: high (read).
- **Indentation on `status:`/`updated:` is normalized.** `_close_frontmatter` writes `status: done` at column 0 even when the original line was indented, as it would be inside a nested YAML map. Handoff frontmatter is flat, so this is cosmetic. Confidence: medium.
- **A handoff with no body gets two blank lines.** If the file ends at the closing fence, the new audit section lands after two blank lines. Cosmetic.

### Residual (outside the review bar)
(none)
