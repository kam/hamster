"""Prompt-cache cost helpers shared by wake-guard and stale-guard. Stdlib only.
The block-once memory `confirmed()` left with the blocks in 0.8.4.

A transcript's last assistant `usage` says how many tokens the next call will
carry; its timestamp says whether the cache that held them is still warm. Every
helper fails soft: unreadable input yields None, never an exception.
"""

import datetime as dt
import json
import os
import re

# $/M 5-minute cache-write tokens, list price. First substring match wins.
WRITE_PRICE = {"fable-5-2": 10.0, "fable": 12.5, "opus": 6.25, "sonnet": 2.5,
               "haiku-5-5": 0.125, "haiku": 1.25}
# Haiku 5.5 bills a prompt over 100k tokens at 5x (cache write $0.625/M).
TIERED = {"haiku-5-5": (100_000, 0.625)}
# Opus 5.5 and 5.6 list at $4 input ($5 write). A minor version is one digit, so a dated or
# Bedrock Opus 5 ID (opus-5-20260301, opus-5-v1:0) stays at the old rate. Recheck at each release.
_OPUS_5X = re.compile(r"opus-5-[1-9](?!\d)")
_TAIL_STEPS = (400_000, 4_000_000)  # one image line can exceed the first window


def write_price(model, tokens=0):
    model = model or ""
    if _OPUS_5X.search(model):
        return 5.0
    for key, price in WRITE_PRICE.items():
        if key in model:
            cut, over = TIERED.get(key, (None, price))
            return over if cut is not None and tokens > cut else price
    return WRITE_PRICE["opus"]


def last_call(path):
    """(context_tokens, utc_timestamp, model) of the last billed assistant
    message in a transcript, or None."""
    try:
        size = os.path.getsize(path)
    except OSError:
        return None
    for window in _TAIL_STEPS:
        try:
            with open(path, "rb") as fh:
                fh.seek(max(0, size - window))
                lines = fh.read().decode("utf-8", errors="replace").splitlines()
        except OSError:
            return None
        for line in reversed(lines):
            if '"usage"' not in line:
                continue
            try:
                d = json.loads(line)
                msg = d.get("message") or {}
                u = msg.get("usage") or {}
                stamp = dt.datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00"))
            except (ValueError, KeyError, AttributeError, TypeError):
                continue
            if d.get("type") != "assistant":
                continue
            tokens = sum(
                u.get(k) or 0
                for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
            )
            if tokens:
                return tokens, stamp, msg.get("model") or ""
        if window >= size:
            break
    return None


def cold(path, idle_seconds, min_tokens):
    """(tokens, idle_minutes, dollars) when the transcript's cache has gone cold
    and re-warming it costs real money; None when it is warm, small, or unknown."""
    call = last_call(path)
    if not call:
        return None
    tokens, stamp, model = call
    idle = (dt.datetime.now(dt.timezone.utc) - stamp).total_seconds()
    if idle < idle_seconds or tokens < min_tokens:
        return None
    return tokens, int(idle // 60), tokens * write_price(model, tokens) / 1e6
