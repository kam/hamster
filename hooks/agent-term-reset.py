#!/usr/bin/env python3
"""agent-term auto-reset after a merge — hamster (0.14.0, background-command hold 0.15.1; dev-lead 0.20–0.37).

When the session runs in an agent-term tab with auto-reset armed, every merge
onto main/master/production ends with agent-term typing `/clear` and the next
command in the tab, once a handoff names the merge. The model cannot run
`/clear` (a CLI built-in), so without this the user types both after every
task. The fresh session reloads the handoff (handoff-load.py) and shows the
recap (session-recap.py): the cycle is session continuity, hence hamster.

The next command: HAMSTER_RESET_NEXT, else `reset_next` in
~/.claude/hamster/config.json, else `/next-task` when dev-lead is enabled
(user settings, then the project's `.claude/settings.json` and
`settings.local.json`, later wins), else `/standup`.

Outside an armed tab this hook does nothing: no message, no Stop block, no
marker. Outside agent-term (`AGENT_TERM_SESSION` unset) it ends before
reading its input; in an agent-term tab it probes first, so a paused or
disarmed tab costs one probe per `merge`-word command and no git call.

Two events, dispatched on `hook_event_name`:

  PostToolUse (Bash): a merge just landed on a protected branch — the newest
    HEAD reflog entry reads `merge <ref>: …` (merge commit or fast-forward; a
    merge of a remote-tracking ref is a sync and skipped). The command's `cd`
    / `git -C` targets are checked before `cwd`, so a task that lands in a
    sibling repo counts; a target under a scratch root (HAMSTER_SCRATCH_DIRS,
    default /tmp and $TMPDIR) is a dry run and does not. Only if
    `agent-term inject --probe` exits 0 (checked first), writes a due record
    and tells the model to write the handoff naming the merge SHA.
  Stop: with a due record, the newest handoff under the session repo's
    `.claude/handoffs/` (auto-snapshots skipped) newer than the merge and
    naming its SHA queues `agent-term inject /clear <next>`. Without one,
    block the stop once to get it written; the retry goes through. If
    agent-term refuses the inject, block once to ask the user instead.
    Before queueing, look for the session's running background commands
    (programs under a shell-snapshot wrapper owned by the Claude process):
    while one runs, the roster status reads `shell`, agent-term counts the
    tab busy and the inject expires unseen. Block once naming each (pid,
    command); if one still runs at the next stop, queue nothing and tell
    the user (systemMessage) to run `/clear` and the next command.

Records: ~/.claude/hamster/handoff-due/<session>.json (HAMSTER_HANDOFF_DUE_DIR).
HAMSTER_RESET=0 disables; silent under DEV_LEAD_CONDUCTOR=1 (a conductor
child starts every task fresh). Fails open.
"""

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

PROTECTED = {"main", "master", "production"}
MARKER = "hamster-agent-term-reset"
# "merge" as a word: `git branch --merged`, `git log --merges` are not merges.
MERGE_WORD = re.compile(r"(?<![\w-])merge(?![\w-])")
# `cd [--] <dir>` and `git [options] -C <dir>`; a quoted path may hold spaces.
DIR_TARGET = re.compile(
    r"""(?<![\w-])(cd(?:\s+--)?|git(?:\s+(?:-c\s+\S+|--?[\w-]+(?:=\S+)?))*?\s+-C)"""
    r"""\s+("[^"]+"|'[^']+'|[^\s;&|()<>]+)""")
# A merge in a `cd` / `git -C` target counts only if its reflog entry is this
# recent: the command's own merge, not an old one a `grep merge` names.
FRESH_SECONDS = 120

MERGED = (
    "hamster auto-reset — THE MERGE SUCCEEDED. This is not an error.\n\n"
    "  merged: {subject}\n\n"
    "This session runs in an agent-term tab with auto-reset armed. Write the "
    "handoff now: invoke the `hamster:handoff` skill (plain installs: "
    "`handoff`) in write mode, naming the handoff file for this work when "
    "several are active. Its `next_action` names the next task or says the "
    "spec shipped; `Current state` MUST carry the merge SHA ({short}) — the "
    "reset checks for it — and the push status. If this merge completes the "
    "handoff's Goal, close it with done mode instead, naming {short} in the "
    "note. Inside `/ship`, Step 6.5 is this step — write it once there.\n\n"
    "Then finish with a short report and end the turn. Do not ask the user "
    "to `/clear` and do not start the next task: once you stop, agent-term "
    "types `/clear` and then `{next}` in this tab, and the handoff "
    "reloads in the fresh session. A background command of yours still "
    "running (a dev server, a Monitor) keeps the tab busy and holds the "
    "reset: stop it before you end the turn."
)

# The Bash tool runs every command, background ones included, through a
# wrapper shell that sources Claude's shell snapshot. MCP servers and hooks
# are children of the Claude process too, but never through this wrapper.
SNAPSHOT_SHELL = "/shell-snapshots/snapshot-"


def git(args, cwd):
    try:
        out = subprocess.run(["git"] + args, cwd=cwd, capture_output=True,
                             text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def claude_home():
    return os.environ.get("CLAUDE_HOME") or os.path.join(os.path.expanduser("~"), ".claude")


def due_path(session_id):
    root = os.environ.get("HAMSTER_HANDOFF_DUE_DIR") or os.path.join(
        os.environ.get("HAMSTER_STATE") or os.path.join(claude_home(), "hamster"),
        "handoff-due")
    return root, os.path.join(root, session_id + ".json")


def _json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def project_dir(cwd):
    """The session's project: CLAUDE_PROJECT_DIR, else the nearest parent of
    `cwd` holding `.git` (no git call: this runs before the probe)."""
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env and os.path.isdir(env):
        return env
    d = os.path.abspath(cwd or os.getcwd())
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


_NEXT = {}


def next_command(cwd=None):
    """What agent-term types after `/clear`. dev-lead's enablement merges the
    settings scopes as Claude Code does: user, then the project's
    `.claude/settings.json`, then `settings.local.json`, later wins."""
    if "cmd" in _NEXT:
        return _NEXT["cmd"]
    env = os.environ.get("HAMSTER_RESET_NEXT", "").strip()
    state = os.environ.get("HAMSTER_STATE") or os.path.join(claude_home(), "hamster")
    cfg = str(_json(os.path.join(state, "config.json")).get("reset_next") or "").strip()
    if env.startswith("/"):
        cmd = env
    elif cfg.startswith("/"):
        cmd = cfg
    else:
        files = [os.path.join(claude_home(), "settings.json")]
        top = project_dir(cwd)
        if top:
            files += [os.path.join(top, ".claude", n) for n in ("settings.json", "settings.local.json")]
        enabled = {}
        for f in files:
            plugins = _json(f).get("enabledPlugins")
            if isinstance(plugins, dict):
                enabled.update(plugins)
        dev_lead = any(k.split("@")[0] == "dev-lead" and v for k, v in enabled.items())
        cmd = "/next-task" if dev_lead else "/standup"
    _NEXT["cmd"] = cmd
    return cmd


# --- merge detection (PostToolUse) -----------------------------------------

def scratch_roots():
    raw = os.environ.get("HAMSTER_SCRATCH_DIRS", os.environ.get("DEV_LEAD_SCRATCH_DIRS"))
    entries = raw.split(os.pathsep) if raw is not None else ["/tmp", tempfile.gettempdir()]
    roots = []
    for d in entries:
        d = os.path.expanduser(d)
        if not os.path.isabs(d):
            continue
        r = os.path.realpath(d)
        if r != os.sep and r not in roots:
            roots.append(r)
    return roots


def is_scratch(path):
    real = os.path.realpath(path)
    return any(real == r or real.startswith(r.rstrip(os.sep) + os.sep)
               for r in scratch_roots())


def command_dirs(cmd, cwd):
    """The command's `cd` / `git -C` targets, last first, then `cwd`."""
    dirs, base = [], cwd
    for match in DIR_TARGET.finditer(cmd):
        path = os.path.expanduser(match.group(2).strip("\"'"))
        path = os.path.normpath(os.path.join(base, path))
        if not os.path.isdir(path):
            continue
        if match.group(1).startswith("cd"):
            base = path
        if path != cwd and is_scratch(path) and not is_scratch(cwd):
            continue
        if path not in dirs and path != cwd:
            dirs.append(path)
    dirs.reverse()
    return dirs + [cwd]


def merged_sha(cmd, where):
    """HEAD's SHA when a merge just landed on a protected branch here."""
    if git(["rev-parse", "--abbrev-ref", "HEAD"], where) not in PROTECTED:
        return None
    subject = git(["log", "-g", "-1", "--format=%gs", "HEAD"], where) or ""
    if subject.startswith("merge ") and ":" in subject:
        ref = subject[len("merge "):subject.index(":")].strip()
        remotes = (git(["remote"], where) or "").split()
        if any(ref.startswith(r + "/") for r in remotes):
            return None  # `git merge origin/main`: a sync, not a task
    elif not (subject.startswith("pull") and "gh pr merge" in cmd):
        if subject:
            return None
        parents = git(["log", "-1", "--pretty=%P"], where)  # no reflog at all
        if not parents or len(parents.split()) < 2:
            return None
    return git(["rev-parse", "HEAD"], where)


def fresh_reflog(where):
    stamp = git(["log", "-g", "-1", "--date=unix", "--format=%gd", "HEAD"], where)
    found = re.search(r"\{(\d+)\}", stamp or "")
    return bool(found) and time.time() - int(found.group(1)) <= FRESH_SECONDS


def already_reported(where, sha):
    git_dir = git(["rev-parse", "--absolute-git-dir"], where)
    if not git_dir:
        return True
    path = os.path.join(git_dir, MARKER)
    try:
        if os.path.exists(path) and open(path).read().strip() == sha:
            return True
        with open(path, "w") as fh:
            fh.write(sha)
    except OSError:
        pass
    return False


def handoff_root(repo_dir, session_dir):
    """Top of the repo whose `.claude/handoffs/` owes the handoff: the
    session's (where SessionStart reloads it), else the merged repo's."""
    project = os.environ.get("CLAUDE_PROJECT_DIR")
    order = ((repo_dir, project) if repo_dir == session_dir
             else (project, session_dir, repo_dir))
    for path in order:
        if not path or not os.path.isdir(path):
            continue
        top = git(["rev-parse", "--show-toplevel"], path)
        if top and os.path.isdir(os.path.join(top, ".claude", "handoffs")):
            return top
    return None


def armed(session_id):
    """`agent-term inject --probe` exits 0 only for a live instance that owns
    this tab with inject enabled and not paused."""
    if not shutil.which("agent-term"):
        return False
    try:
        return subprocess.run(
            ["agent-term", "inject", "--probe", "--claude-session", session_id,
             "/clear", next_command()],
            capture_output=True, timeout=5).returncode == 0
    except Exception:
        return False


def on_merge(data):
    cmd = (data.get("tool_input") or {}).get("command") or ""
    session = data.get("session_id") or ""
    if not session or not MERGE_WORD.search(cmd) or not armed(session):
        return
    cwd = os.path.normpath(data.get("cwd") or os.getcwd())
    for where in command_dirs(cmd, cwd):
        sha = merged_sha(cmd, where)
        if not sha or (where != cwd and not fresh_reflog(where)):
            continue
        if not already_reported(where, sha):
            break
    else:
        return
    top = handoff_root(where, cwd)
    if not top:
        return
    root, path = due_path(session)
    try:
        os.makedirs(root, exist_ok=True)
        with open(path, "w") as fh:
            json.dump({"sha": sha, "top": top, "ts": time.time(), "reset": True}, fh)
    except OSError:
        return
    subject = git(["log", "-1", "--pretty=%s"], where) or "(unknown)"
    print(MERGED.format(subject=subject, short=sha[:7], next=next_command()),
          file=sys.stderr)
    sys.exit(2)


# --- reset (Stop) -----------------------------------------------------------

FRONTMATTER = re.compile(r"\A﻿?---[ \t]*\r?\n(.*?)^---[ \t]*\r?$", re.S | re.M)
SNAPSHOT = re.compile(
    r"""^status:[ \t]*(["']?)auto-snapshot\1(?:[ \t]+#.*)?[ \t]*\r?$""", re.M)


def is_snapshot(text):
    head = FRONTMATTER.match(text)
    return bool(head and SNAPSHOT.search(head.group(1)))


def handoff_names_merge(top, due):
    """The newest written handoff is newer than the merge and names its SHA.
    Snapshots are skipped: one taken after the merge carries the SHA from the
    transcript tail without being a handoff."""
    short = (due.get("sha") or "")[:7]
    if not short:
        return False
    stamped = []
    for p in glob.glob(os.path.join(top, ".claude", "handoffs", "*.md")):
        try:
            stamped.append((os.path.getmtime(p), p))
        except OSError:
            continue
    for mtime, p in sorted(stamped, reverse=True):
        try:
            with open(p, errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        if not is_snapshot(text):
            return mtime >= due.get("ts", 0) and short in text
    return False


def process_table():
    """{pid: (ppid, command)} from `ps`; {} when ps fails."""
    try:
        out = subprocess.run(["ps", "-axww", "-o", "pid=,ppid=,command="],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    table = {}
    for line in out.splitlines():
        parts = line.split(None, 2)
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            table[int(parts[0])] = (int(parts[1]), parts[2] if len(parts) > 2 else "")
    return table


def claude_pid(table, start):
    """The Claude process above `start`: the first ancestor with a roster
    file (~/.claude/sessions/<pid>.json), else one whose program is `claude`."""
    sessions = os.path.join(claude_home(), "sessions")
    pid, named = start, None
    for _ in range(32):
        if pid not in table or pid <= 1:
            break
        if pid != start:
            if os.path.exists(os.path.join(sessions, f"{pid}.json")):
                return pid
            words = table[pid][1].split()
            if named is None and words and os.path.basename(words[0]) == "claude":
                named = pid
        pid = table[pid][0]
    return named


def background_commands(table=None, start=None):
    """[(pid, command)] for the session's running background commands: the
    programs under each snapshot wrapper shell the Claude process owns (the
    wrapper itself when it has none). The Stop hook runs with no foreground
    Bash command, so every wrapper left is a background one."""
    table = process_table() if table is None else table
    start = os.getpid() if start is None else start
    owner = claude_pid(table, start)
    if owner is None:
        return []
    mine, pid = set(), start  # this hook's own chain never counts
    while pid in table and pid not in mine:
        mine.add(pid)
        pid = table[pid][0]
    found = []
    for wrapper, (ppid, cmd) in sorted(table.items()):
        if ppid != owner or wrapper in mine or SNAPSHOT_SHELL not in cmd:
            continue
        kids = [(p, c) for p, (pp, c) in sorted(table.items()) if pp == wrapper]
        found += kids or [(wrapper, "(background shell)")]
    return [(p, c if len(c) <= 120 else c[:117] + "...") for p, c in found]


def remember(path, due):
    """Rewrite the due record; False when it cannot be written (then the hook
    must not block, or it could block every stop)."""
    try:
        with open(path, "w") as fh:
            json.dump(due, fh)
        return True
    except OSError:
        return False


def queue_reset(session_id):
    try:
        return subprocess.run(
            ["agent-term", "inject", "--claude-session", session_id,
             "/clear", next_command()],
            capture_output=True, timeout=10).returncode == 0
    except Exception:
        return False


def on_stop(data):
    session = data.get("session_id") or ""
    if not session:
        return
    _, path = due_path(session)
    if not os.path.exists(path):
        return
    try:
        with open(path) as fh:
            due = json.load(fh)
    except (OSError, ValueError):
        due = {}  # unreadable: drop it, or every Stop would trip on it
    if not due.get("reset"):  # a pre-0.38.0 nag record: nothing to do
        os.remove(path)
        return
    top, short = due.get("top") or "", (due.get("sha") or "")[:7]
    if top and handoff_names_merge(top, due):
        try:
            running = background_commands()
        except Exception:
            running = []  # fail open: today's reset
        if running:
            if not due.get("bg_blocked") and remember(path, {**due, "bg_blocked": True}):
                names = "\n".join(f"  - pid {p}: {c}" for p, c in running)
                print("hamster auto-reset — the handoff is written, but a background "
                      "command of yours is still running, so the tab stays busy and "
                      f"agent-term will never type `/clear` → `{next_command()}`:\n"
                      f"{names}\n"
                      "Stop each with TaskStop on its background task, which ends "
                      "the whole tree; `kill <pid>` can orphan the program's own "
                      "children. One that belongs to a running subagent: wait for "
                      "the agent, or TaskStop the agent, never kill its pid. If the "
                      "user still needs a command, restart it detached (`nohup "
                      "<command> > <log> 2>&1 &`) so it is no longer yours. Then end "
                      "the turn.", file=sys.stderr)
                sys.exit(2)
            try:
                os.remove(path)
            except OSError:
                pass  # the user still gets the message
            print(json.dumps({"systemMessage": (
                "hamster auto-reset held: a background command is still running "
                f"({'; '.join(f'pid {p}: {c}' for p, c in running)}), so agent-term "
                f"cannot reset this tab. Run `/clear` and then `{next_command()}` "
                "yourself; the handoff reloads on session start.")}))
            return
        os.remove(path)
        if queue_reset(session):
            return
        print("hamster auto-reset — the handoff is written, but agent-term did "
              "not accept the reset (paused, disarmed, or the tab closed). End "
              "your turn by asking the user to run `/clear` and then "
              f"`{next_command()}`; the handoff reloads on session start.",
              file=sys.stderr)
        sys.exit(2)
    if not top or due.get("blocked") or data.get("stop_hook_active"):
        os.remove(path)  # no handoff naming the merge: no reset
        return
    due["blocked"] = True
    with open(path, "w") as fh:
        json.dump(due, fh)
    print(f"hamster auto-reset — merge {short} landed and no handoff under "
          f"{top}/.claude/handoffs/ names it. Before ending the turn, invoke the "
          f"`hamster:handoff` skill (plain installs: `handoff`) in write mode "
          f"with {short} in `Current state` (or close it with done mode, naming "
          f"{short}, if this merge completes the Goal). agent-term types "
          f"`/clear` → `{next_command()}` once a handoff names the merge; without one "
          f"there is no reset.", file=sys.stderr)
    sys.exit(2)


def main():
    if (os.environ.get("HAMSTER_RESET", "1") == "0" or os.environ.get("DEV_LEAD_CONDUCTOR") == "1"
            or not os.environ.get("AGENT_TERM_SESSION")):
        return
    data = json.load(sys.stdin)
    next_command(data.get("cwd"))  # resolve once, from the session's project
    event = data.get("hook_event_name")
    if event == "PostToolUse":
        on_merge(data)
    elif event == "Stop":
        on_stop(data)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)  # fail open: a reset helper never traps a session
