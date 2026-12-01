APPROVED: the branch (8cd8a1c, ffcce0d) is ready. All three round-1 items are fixed and nothing new turned up.

Spec: NO-SPEC: a nit-fix task. Both required items from the t-9 review hold; the version is 0.10.2 in plugin.json and package.json.
Review bar: none
Deferred decisions: none

## Round 2 (delta check, ffcce0d)

- Low, `memory_path_for` (fixed): hooks/_store.py:149-155 puts `direct.exists()` and `list(mem.glob("*.md"))` inside `try/except OSError` and returns `None`. Materialising the glob inside the `try` also catches errors raised during iteration.
- New test `test_memory_path_for_survives_an_untraversable_memory_dir` patches `exists` on the Path subclass to raise EACCES; it fails on the parent commit. `monkeypatch` restores `exists` afterwards.
- Nit, redundant assert (fixed): the non-discriminating `"dangling" not in names` line is gone.
- Nit, `_mtime` docstring (fixed): it now says `_newest_md` drops the -1 entries.

Suite: `python3 -m pytest -q tests` gives 231 passed on Python 3.14.6.

## Round 1 (8cd8a1c): APPROVED WITH NITS

- Both new tests fail on main's `_store.py` and pass on the branch: `docs_solutions_lessons` returned `[real.md, dangling.md]` on main; `memory_lessons` and `memory_path_for` raised `PermissionError` with the `Denied` stub on main.
- Ordering and ties: sort key is `e[0]` only; Python's sort stays stable under `reverse`, so equal mtimes keep glob order as before. Filtering `m >= 0` after the sort is equivalent to filtering first.
- Limit after filtering: `docs_solutions_lessons` slices the filtered list, so a dangling entry no longer takes a slot.
- Low: `memory_path_for` `direct.exists()` unguarded (readable but not traversable dir, EACCES before 3.12). Fixed in round 2.
- Nit: `assert "dangling" not in names` passed on main too. Fixed in round 2.
- Nit: `_mtime` docstring. Fixed in round 2.

### Critical
None.
### High
None.
### Medium
None.
### Low
None.
### Nitpick
None.
### Residual (outside the review bar)
None.

Files: hamster/hooks/_store.py, hamster/tests/test_retro.py
