APPROVED WITH NITS: the fix prices Opus 5.5 and 5.6 at $5/M as intended and the suite passes. The new `"opus-5-"` key also matches Opus 5 IDs that carry a suffix, which is a narrow mispricing.

Spec: NO-SPEC (patch lane, no task node checked)
Review bar: none
Deferred decisions: none

### Critical
None.

### High
None.

### Medium
- **`hooks/_cache.py:14-15`: `"opus-5-"` now matches Opus 5 IDs that have a suffix.** It prices them at 5.0 when they should get 6.25. Confidence is high that the match happens (I ran it) and low that such an ID reaches the hook. On the Anthropic API, Claude Code writes `claude-opus-5`, which still falls through to 6.25, so ordinary use is fine.

  | Model ID | Result | Correct? |
  |---|---|---|
  | `us.anthropic.claude-opus-5-v1:0` (Bedrock) | 5.0 | wrong |
  | `anthropic.claude-opus-5-20260301-v1:0` (Bedrock) | 5.0 | wrong |
  | `claude-opus-5-20260301` (dated snapshot) | 5.0 | wrong |
  | `claude-opus-5@20260301` (Vertex) | 6.25 | right |

  The old key `"opus-5-5"` did not have this problem. The new comment, "claude-opus-5 has no trailing dash", is true only for the bare ID. Any later Opus 5.x also gets 5.0 without notice. That is probably intended, but nothing says so.

  Two possible fixes:
  - Use the exact keys `"opus-5-5": 5.0, "opus-5-6": 5.0`, and add one per release.
  - Or switch this one entry to a regex such as `re.search(r"opus-5-[1-9](?!\d)", model)`.

  Then add the Bedrock and dated Opus 5 IDs to the parametrized test, expecting 6.25.

### Low
- **`tests/test_cache_guards.py:125-135`: no test for a Bedrock or prefixed ID.** The tests do cover the change: `claude-opus-5-6` gets 5.0, while `claude-opus-5` and `claude-opus-4-8` stay at 6.25. But nothing tests a provider-prefixed ID, which is the case above. Add `us.anthropic.claude-opus-5-6-v1:0` (5.0) and `us.anthropic.claude-opus-5-v1:0` (6.25). Confidence: high.
- **`hooks/_cache.py:15` sonnet price unchecked:** the `claude-sonnet-5-6` test expects 2.5, the existing generic `"sonnet"` rate. I did not check Sonnet 5.6's list price. If the 5.6 release changed Sonnet's input price, this test locks in the wrong rate. Confirm against the pricing page. Confidence: low.

### Nitpick
- **`hooks/_cache.py:14` comment wording:** the comment says "Opus 5.5 and later ($4 input)", which only holds if Anthropic never reprices a later Opus 5.x. Something like "Opus 5.5+; recheck at each release" would be more accurate.

### Residual (outside the review bar)
None.

**Other checks:**
- **Old key:** nothing in the repo uses `"opus-5-5"`. The only caller of `write_price` is `hooks/_cache.py:78`. The only doc that mentions the price table is the historical review `docs/reviews/2026-11-11-fable-5-2-cache-write-price.md`, which needs no change.
- **Other IDs:** I ran `write_price` on each ID and the results are correct.
- **Version bump:** `plugin.json` and `package.json` both read 0.15.2.
- **Suite:** `python3 -m pytest tests -q` gave 297 passed, 2 subtests passed.

**What I did not read or run:** the task node and spec (none named), the rest of `_cache.py` past line 60 apart from the caller at line 78, the wake-guard and stale-guard hooks, Anthropic's pricing page, and the monorepo catalog regeneration.

---

Lead's note, after the review (not the reviewer's words): the Medium, both Low items and the nitpick were applied in the follow-up commit — the key became the reviewer's regex `opus-5-[1-9](?!\d)`, the Bedrock and dated IDs joined the parametrized test (300 passed), and the comment says to recheck at each release. Sonnet 5.6 lists at $2/$10 (Anthropic announcement, 2026-12-21), so $2.50 per M cache write holds.
