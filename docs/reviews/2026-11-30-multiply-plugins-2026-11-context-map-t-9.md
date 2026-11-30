APPROVED WITH NITS — round 2 (7b65dbd): all four round-1 findings fixed, each guarded by a test that fails on revert; two nitpicks remain.

Spec: COMPLIANT — t-9 brief delivered (t-4 Low-1–3, Nitpick 2–4, patch bump 0.10.0 → 0.10.1, pi regen); advances AC-CTXM-12.
Review bar: an agent session growing an instruction file past the cap — no hunk touches that surface.
Deferred decisions: two, both two-way doors recorded by the lead.
Lead choices:
- chose_claude_md_ban=2026-11-30 LEAD: keep the ban with its reason — sound; the Stop hook writes unattended, /hamster:retro asks first.
- chose_memory_types=2026-11-30 LEAD: user+feedback+project — sound; the list only reads for dedupe, the write instruction still says user or feedback.

## Round 1 (2af253c) — REQUEST-CHANGES
- Medium: README.md:37 /hamster:promote row omitted `docs/solutions/` sources.
- Low: tests/test_retro.py "root defaults to cwd" assert proved nothing; newest-first order untested.
- Low (pre-existing): hooks/_store.py memory_lessons sorted on p.stat() with no guard.
- Nitpick: one unstat-able file dropped the whole docs/solutions list.

## Round 2 (7b65dbd) — fixes verified
- README.md:37 lists "`docs/solutions/` file".
- Test compares existing_lessons(repo) with explicit-root labels; mutations `root or cwd` → `root` and → `(… if root else [])` both fail.
- os.utime mtimes pin topic-7..topic-2 order; dropping reverse=True fails.
- `_mtime`/`_newest_md` guard both callers; removing the try fails both dangling-symlink tests.
- Fail-open holds (main() wrapped; _store fails soft). Pi mirrors body-identical. Suites in a /tmp git archive: pytest 228 passed, test_hooks.sh 59/0.

### Critical
None.
### High
None.
### Medium
None.
### Low
None.
### Nitpick
1. hooks/_store.py:115 `docs_solutions_lessons`: a dangling `.md` sorts last but is still listed under "Already recorded" when the folder holds fewer than 6 docs. Fix: drop `_mtime(p) < 0` entries in `_newest_md`. (confidence: high it happens, low it matters)
2. Pre-existing: hooks/_store.py:100 `mem.is_dir()` re-raises PermissionError before Python 3.14; the hook wrapper catches it but skips the whole retro prompt. Fix: guard with try/except OSError. (confidence: medium)

### Residual (outside the review bar)
None.

## Disposition (lead, 2026-11-30)
Merge on 7b65dbd. Both nitpicks filed as a follow-up task rather than edited after approval.
