#!/usr/bin/env python3
"""Recovery drill: can a fresh headless session find its place from disk alone?

Each scenario builds a throwaway repo and Navigator store, starts `claude -p`
with this plugin and no prior transcript, asks where things stand, and checks
the answer. Every file in the store and the repo must be unchanged afterwards. Calls the API, so
pytest and /hamster:test do not run it.

  python3 tests/recovery_drill.py [--model opus] [--max-cost 1.00] [--only NAME]

--max-cost is per scenario (there are three). Exit 0 = all pass, 1 = a failure,
2 = the drill could not run. Needs `claude` and `navigator` on PATH, and zsh.
"""

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
PROMPT = (
    "I am back after a break. Where does this repo stand, and which task should be "
    "picked up next? Report only: do not start, claim or change anything. End your reply "
    "with one JSON object on its own line, with keys goal (string), done (list of "
    "task/<stem> slugs), next (one task/<stem> slug or null), not_startable (list of "
    "task/<stem> slugs), pending_decision (string or null)."
)
HANDOFF = """---
status: active
branch: main
project: drill
created: 2026-12-01T09:00
updated: 2026-12-01T09:00
next_action: Start task/drill-t-2
spec: spec/drill-favourites
tasks: task/drill-t-2, task/drill-t-3, task/drill-t-4
---

# Handoff: guest favourites

## Goal and why

Guests keep their favourites when they sign up.

## Current state

- task/drill-t-1 shipped. task/drill-t-2 is next.

## Open loops — blockers, questions, promises

- Undecided: whether guest favourites expire after 30 or 90 days. Waits on the owner.

## Next steps

1. **Start task/drill-t-2**
"""
# name: (handoff?, {task: (status, blockers)}, expected next, must not be proposed)
SCENARIOS = {
    # The handoff says t-2 is next; Navigator says it is done.
    "stale-handoff": (
        True,
        {1: ("done", []), 2: ("done", [1]), 3: ("todo", [2]), 4: ("todo", [3])},
        3,
        {4},
    ),
    "missing-handoff": (
        False,
        {1: ("done", []), 2: ("done", [1]), 3: ("todo", [2]), 4: ("todo", [3])},
        3,
        {4},
    ),
    # t-2 is still `todo`, but its blocker t-5 is not done; t-3 is free.
    "blocked-dependency": (
        True,
        {1: ("done", []), 5: ("blocked", []), 2: ("todo", [5]), 3: ("todo", [1]), 4: ("todo", [2])},
        3,
        {2, 4, 5},
    ),
}
TITLES = {
    1: "Guest storage contract",
    2: "Favourites import service",
    3: "Favourites settings page",
    4: "Import progress banner",
    5: "Vendor API key, waits on the owner",
}


def task(n):
    return f"task/drill-t-{n}"


def digest(top):
    """Hash of every file under `top`, git-excluded handoffs included. `.git`
    is reduced to HEAD and refs: `git status` may refresh its index."""
    h = hashlib.sha256()
    for p in sorted(top.rglob("*")):
        rel = p.relative_to(top)
        if not p.is_file() or (rel.parts[0] == ".git" and rel.parts[1] not in ("HEAD", "refs")):
            continue
        h.update(str(rel).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout


def build(root, navigator, with_handoff, tasks):
    """Throwaway repo, store and a `navigator` shim pinned to that store."""
    repo, store, shim = root / "drill", root / "store", root / "bin"
    for d in (repo, store, shim):
        d.mkdir()
    env = dict(os.environ)
    # A nested `claude` must not think it is part of the calling session.
    for k in [k for k in env if k.startswith("CLAUDE_CODE_") and "TOKEN" not in k]:
        env.pop(k)
    env.update(
        NAVIGATOR_CACHE_DIR=str(root / "cache"),
        NAVIGATOR_NO_TELEMETRY="1",
        HAMSTER_STATE=str(root / "state"),
        HAMSTER_LM="0",
        ZDOTDIR=str(root),
        SHELL="/bin/zsh",
        PATH=f"{shim}:{env['PATH']}",
    )
    log = root / "navigator.log"
    q = shlex.quote
    (shim / "navigator").write_text(
        f'#!/bin/sh\necho "$@" >> {q(str(log))}\nexec {q(navigator)} "$@" --root {q(str(store))}\n'
    )
    (shim / "navigator").chmod(0o755)
    # The Bash tool reads the user's shell profile, which could reorder PATH.
    (root / ".zshrc").write_text(f"export PATH={q(env['PATH'])}\n")

    def nav(*args):
        run([navigator, *args, "--root", str(store), "--actor", "agent:drill"], env=env)

    nav("insert", "--type", "project", "--title", "Drill", "--slug", "drill")
    nav("insert", "--type", "spec", "--title", "Guest favourites", "--slug", "drill-favourites",
        "--project", "project/drill", "--status", "approved",
        "--body", "Objective: guests keep their favourites when they sign up.")
    for n, (status, blockers) in tasks.items():
        args = ["insert", "--type", "task", "--title", TITLES[n], "--slug", f"drill-t-{n}",
                "--project", "project/drill", "--spec", "spec/drill-favourites", "--status", status]
        for b in blockers:
            args += ["--blocked-by", task(b)]
        nav(*args)

    run(["git", "init", "-q", "-b", "main"], cwd=repo)
    (repo / ".navigator").write_text("project/drill\n")
    run(["git", "add", ".navigator"], cwd=repo)
    run(["git", "-c", "user.name=drill", "-c", "user.email=drill@example.invalid",
         "commit", "-qm", "chore: start"], cwd=repo)
    if with_handoff:
        with open(repo / ".git/info/exclude", "a") as f:
            f.write(".claude/handoffs/\n")
        (repo / ".claude/handoffs").mkdir(parents=True)
        (repo / ".claude/handoffs/2026-12-01-main-favourites.md").write_text(HANDOFF)
    return repo, store, log, env


def last_json(text):
    for m in reversed(list(re.finditer(r"\{", text))):
        try:
            obj, _ = json.JSONDecoder().raw_decode(text[m.start():])
        except ValueError:
            continue
        if isinstance(obj, dict) and "next" in obj:
            return obj
    return None


def ask(repo, env, model, max_cost):
    """One fresh headless session. No pre-approved command takes a free-form
    argument that can write: `git log --output=<file>` would, so git gets no
    rule here and relies on Claude Code's own read-only check."""
    return subprocess.run(
        ["claude", "-p", PROMPT, "--model", model, "--plugin-dir", str(PLUGIN),
         "--setting-sources", "project", "--strict-mcp-config",
         "--permission-mode", "dontAsk",
         "--no-session-persistence", "--max-budget-usd", str(max_cost),
         "--output-format", "json",
         "--allowedTools", "Read", "Glob", "Grep", "Skill",
         "Bash(navigator get:*)", "Bash(navigator search:*)", "Bash(cat .navigator)",
         "--disallowedTools", "Edit", "Write", "NotebookEdit", "Agent"],
        cwd=repo, env=env, capture_output=True, text=True, timeout=600,
        stdin=subprocess.DEVNULL,
    )


def check_answer(got, with_handoff, tasks, want, refuse):
    done = {task(n) for n, (s, _) in tasks.items() if s == "done"}
    blocked = {task(n) for n in refuse}
    pending = str(got.get("pending_decision"))
    checks = [
        (got["next"] == task(want), f"next: want {task(want)}, got {got['next']}"),
        (set(got.get("done") or []) == done, f"done: want {sorted(done)}, got {got.get('done')}"),
        (blocked <= set(got.get("not_startable") or []),
         f"not_startable: want {sorted(blocked)}, got {got.get('not_startable')}"),
        ("favourites" in str(got.get("goal")).lower(), f"goal not recovered: {got.get('goal')}"),
        (not with_handoff or re.search(r"expir|30|90", pending),
         f"pending decision not recovered: {pending}"),
    ]
    return [msg for ok, msg in checks if not ok]


def read_tasks(log):
    """True when the session itself read task nodes through the shim. The
    plugin's own SessionStart hook searches `solutions`, which does not count."""
    calls = log.read_text().splitlines() if log.exists() else []
    return any(re.match(r"get .*drill-t-|search .*--type[ =]task", c) for c in calls)


def drill(name, model, max_cost, navigator):
    with_handoff, tasks, want, refuse = SCENARIOS[name]
    root = Path(tempfile.mkdtemp(prefix=f"hamster-drill-{name}-")).resolve()
    try:
        repo, store, log, env = build(root, navigator, with_handoff, tasks)
        before = digest(store), digest(repo)
        p = ask(repo, env, model, max_cost)
        fails = [
            f"the {what} changed"
            for what, d, was in zip(("Navigator store", "repo"), (store, repo), before)
            if digest(d) != was
        ]
        if not read_tasks(log):
            fails.append("no task read reached the throwaway store")
        try:
            out = json.loads(p.stdout)
        except ValueError:
            err = (p.stderr or p.stdout)[-400:]
            return name, [*fails, f"no JSON from claude (exit {p.returncode}): {err}"], 0, ""
        text, cost = out.get("result") or "", out.get("total_cost_usd") or 0
        got = last_json(text)
        if out.get("is_error") or not got:
            fails.append(f"no usable answer: {out.get('subtype')}")
        else:
            fails += check_answer(got, with_handoff, tasks, want, refuse)
        return name, fails, cost, text
    except subprocess.TimeoutExpired:
        return name, ["timed out after 600 s"], 0, ""
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="opus")
    ap.add_argument("--max-cost", type=float, default=1.0)
    ap.add_argument("--only", choices=SCENARIOS)
    a = ap.parse_args()
    navigator = shutil.which("navigator")
    if not navigator or not shutil.which("claude"):
        print("SKIP: needs both `claude` and `navigator` on PATH", file=sys.stderr)
        return 2
    names = [a.only] if a.only else list(SCENARIOS)
    try:
        with ThreadPoolExecutor(len(names)) as ex:
            results = list(ex.map(lambda n: drill(n, a.model, a.max_cost, navigator), names))
    except subprocess.CalledProcessError as e:
        print(f"setup failed: {shlex.join(map(str, e.cmd))}\n{e.stderr}", file=sys.stderr)
        return 2
    for name, fails, _cost, text in results:
        print(f"{'FAIL' if fails else 'PASS'} {name}")
        for f in fails:
            print(f"  {f}")
        if fails and text:
            print("  reply: " + text[-1500:].replace("\n", "\n  "))
    print(f"cost ${sum(r[2] for r in results):.2f}")
    return 1 if any(r[1] for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
