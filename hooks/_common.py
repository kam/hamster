"""Shared helpers for every hamster hook. Kept dependency-free (stdlib only).

Hooks import this file by path (sys.path insert of their own dir).
Every helper fails soft: bad input yields None / defaults, never an exception
the caller has to handle.
"""

import datetime as dt
import os
import re
import subprocess
from pathlib import Path

HANDOFF_DIR = ".claude/handoffs"
EXCLUDE_LINE = ".claude/handoffs/"

# --- secrets -----------------------------------------------------------------
# Shape list first (cheap, precise), then key=value, then a generic
# high-entropy catch-all. Every snapshot field passes through redact().
_NB = r"(?<![A-Za-z0-9])"  # "task-…", "risk-…" are words, not keys
_TOKEN_SHAPES = [
    _NB + r"sk-[A-Za-z0-9_-]{16,}",  # OpenAI / Anthropic (sk-ant-, sk-proj-)
    _NB + r"sk_(?:live|test)_[A-Za-z0-9]{16,}",  # Stripe
    _NB + r"rk_(?:live|test)_[A-Za-z0-9]{16,}",
    r"AKIA[A-Z0-9]{16}",  # AWS access key id
    r"AIza[0-9A-Za-z_-]{35}",  # Google API key
    r"ya29\.[0-9A-Za-z_-]{20,}",  # Google OAuth
    r"gh[pousr]_[A-Za-z0-9]{20,}",  # GitHub tokens
    r"github_pat_[A-Za-z0-9_]{20,}",
    r"glpat-[A-Za-z0-9_-]{20,}",  # GitLab
    _NB + r"xox[abposr]-[A-Za-z0-9-]{10,}",  # Slack
    _NB + r"xapp-[A-Za-z0-9-]{10,}",
    r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",  # JWT
    r"-----BEGIN[^-]{0,40}-----",  # PEM headers (any kind)
    r"PuTTY-User-Key-File-\d",
    r"[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/@]+@",  # scheme://user:pass@
]
_BEARER = r"(?i:bearer)\s+[A-Za-z0-9._~+/=-]{16,}"
_CATCHALL_SHAPES = [
    r"(?i:api[_-]?key|secret|token|passw(?:or)?d|pwd|auth)"  # key: value / key=value
    r"[A-Za-z0-9_-]*\s*[:=]\s*[\"']?[^\s\"',;]{6,}",
    r"\b[A-Za-z0-9+/]{40,}={0,2}\b",  # long base64-ish blobs
    r"\b[0-9a-f]{48,}\b",  # long hex (private keys, hashes)
]
SECRET = re.compile("|".join(f"(?:{s})" for s in [*_TOKEN_SHAPES, _BEARER, *_CATCHALL_SHAPES]))
# Token shapes only — no key=value or long-blob catch-alls, which flag prose
# such as "Auth: passwordless magic links", and a bearer value must hold a digit
# ("Bearer authentication/authorization" is prose). For text a person wrote.
SECRET_TOKEN = re.compile(
    "|".join(f"(?:{s})" for s in [*_TOKEN_SHAPES, r"(?i:bearer)\s+(?=\S*\d)[A-Za-z0-9._~+/=-]{16,}"])
)


def redact(text):
    return SECRET.sub("<redacted>", text or "")


def clip(text, n):
    text = redact((text or "").replace("\r", ""))
    return text if len(text) <= n else text[:n] + " …"


# --- env ---------------------------------------------------------------------
def env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


# --- git ---------------------------------------------------------------------
def git(args, cwd):
    try:
        out = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, errors="replace", timeout=5
        )
    except Exception:
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def repo_context(cwd):
    """(toplevel, branch_key, git_common_dir). toplevel is None outside a
    work tree or when it resolves to $HOME. branch_key is the branch name, or
    `detached@<sha7>` — the same string in both hooks, so a snapshot written
    on a detached HEAD reloads on that HEAD."""
    top = git(["rev-parse", "--show-toplevel"], cwd)
    if not top or os.path.realpath(top) == os.path.realpath(str(Path.home())):
        return None, None, None
    branch = git(["branch", "--show-current"], cwd)
    if not branch:
        sha = git(["rev-parse", "--short=7", "HEAD"], cwd) or "unknown"
        branch = f"detached@{sha}"
    common = git(["rev-parse", "--git-common-dir"], cwd)
    if common and not os.path.isabs(common):
        common = os.path.join(cwd, common)
    return top, branch, common


def is_tracked(path, cwd):
    """True when git knows the file (index or HEAD). Tracked handoffs came
    from someone else's commit and are never loaded."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "--error-unmatch", "--", str(path)],
            cwd=cwd,
            capture_output=True,
            timeout=5,
        )
        return out.returncode == 0
    except Exception:
        return True  # unknown → treat as untrusted


def ensure_excluded(common_dir, line=EXCLUDE_LINE):
    """Append `line` (default: the handoffs dir) to <git-common-dir>/info/exclude. Returns True
    only when the line is present afterwards. Worktrees and submodules share
    a common dir, so this works where `.git` is a file."""
    if not common_dir:
        return False
    try:
        exclude = Path(common_dir) / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        existing = exclude.read_text(encoding="utf-8", errors="replace") if exclude.exists() else ""
        if line in existing.splitlines():
            return True
        with open(exclude, "a", encoding="utf-8") as fh:
            fh.write(
                ("" if existing.endswith("\n") or not existing else "\n") + line + "\n"
            )
        return True
    except Exception:
        return False


# --- frontmatter -------------------------------------------------------------
def frontmatter(text):
    text = text.lstrip("﻿")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    fm = {}
    for line in text[3:end].splitlines():
        m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_-]*):\s*(.*)$", line)
        if m:
            fm[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return fm


def read_handoffs(hdir):
    """Yield (path, text, frontmatter) for every *.md in hdir that has a
    `status:` and `branch:`. Unreadable files are skipped. Every hook selects
    candidates through this one function so they agree on what counts."""
    for p in sorted(hdir.glob("*.md")):
        try:
            text = p.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")
        except Exception:
            continue
        fm = frontmatter(text)
        if fm.get("status") and fm.get("branch"):
            yield p, text, fm


LOADABLE = ("active", "auto-snapshot")


def handoff_candidates(hdir, top, branch):
    """(mine, tracked, other_branches): loadable files for this branch as
    (stamp, status, path, text), tracked ones refused (relative paths), and
    branch names seen elsewhere."""
    mine, tracked, other_branches = [], [], set()
    for p, text, fm in read_handoffs(hdir):
        if fm["status"] not in LOADABLE:
            continue
        if fm["branch"] != branch:
            other_branches.add(fm["branch"])
            continue
        if is_tracked(p, top):
            tracked.append(os.path.relpath(p, top))
            continue
        mine.append((file_stamp(p, fm), fm["status"], p, text))
    return mine, tracked, other_branches


def handoffs_to_load(mine):
    """The candidates handoff-load.py prints, in print order: the newest by
    stamp; when that is an auto-snapshot and an `active` handoff exists, the
    newest active one first, then the snapshot as the delta. The recap hook
    reads the same list, so both hooks agree on what was loaded."""
    if not mine:
        return []
    mine = sorted(mine, key=lambda c: c[0], reverse=True)
    newest = mine[0]
    if newest[1] == "auto-snapshot":
        manual = next((c for c in mine if c[1] == "active"), None)
        if manual:
            return [manual, newest]
    return [newest]


def parse_stamp(value):
    """ISO date or date-time → naive local datetime, or None. Offset-aware
    stamps are converted to local time first. Future stamps are rejected so
    `updated: 9999-…` cannot win the sort."""
    if not value:
        return None
    try:
        stamp = dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo:
        stamp = stamp.astimezone().replace(tzinfo=None)  # local wall-clock
    if stamp > dt.datetime.now() + dt.timedelta(minutes=5):
        return None
    return stamp


def file_stamp(path, fm):
    """Best timestamp for ordering: parsed `updated:`/`created:`, else mtime."""
    return (
        parse_stamp(fm.get("updated"))
        or parse_stamp(fm.get("created"))
        or dt.datetime.fromtimestamp(path.stat().st_mtime)
    )


# --- handoff hygiene ---------------------------------------------------------
# Sections that are history, not current state. The loader never loads them;
# `handoff-tidy.py split` moves them to archive/<stem>.history.md.
# Exact headings only: `## Update strategy for X` and `## History of the bug`
# are content, not history.
UPDATE_HEADING = re.compile(r"^##\s+Update(?:\s*$|\s*[:(—–-]|\s+\d{4}-\d{2}-\d{2})", re.I)
HISTORY_HEADING = re.compile(
    r"^##\s+(?:Audit log|History|Changelog)(?:\s*$|\s*[:(—–-])", re.I
)
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2})?")
ARCHIVE_SUBDIR = "archive"
AUDIT_KEEP = 10  # audit-log entries kept in the handoff; older ones go to history


def split_sections(body):
    """Split markdown into (preamble, [(heading, text), ...]) at `## ` lines
    outside fenced code. `text` includes its heading line."""
    pre, sections, cur, fence = [], [], None, None
    for line in body.splitlines(keepends=True):
        m = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if m:
            mark = m.group(1)
            if fence is None:
                fence = mark
            elif mark[0] == fence[0] and len(mark) >= len(fence) and not line.strip()[len(mark):]:
                fence = None
        elif fence is None and line.startswith("## "):
            cur = [line.rstrip("\n"), []]
            sections.append(cur)
        # Every line lands somewhere: pre + sections must round-trip to body.
        (pre if cur is None else cur[1]).append(line)
    return "".join(pre), [(h, "".join(t)) for h, t in sections]


def is_update(heading):
    return bool(UPDATE_HEADING.match(heading))


def is_history(heading):
    return is_update(heading) or bool(HISTORY_HEADING.match(heading))


def newest_update(sections):
    """Index of the freshest `## Update` section, or None: the latest date in
    its heading; on a tie or no date, the later section (sessions append)."""
    best = None
    for n, (h, _) in enumerate(sections):
        if not is_update(h):
            continue
        m = _DATE.search(h)
        key = (m.group(0).replace(" ", "T")[:16] if m else "", n)
        if best is None or key > best[0]:
            best = (key, n)
    return best[1] if best else None


def archive_stale(hdir, branch, stale_days):
    """Move handoffs that can never load again into hdir/archive/: `done` and
    `superseded` files, and `active` files on `branch` that are older than
    the branch's newest active by more than `stale_days`. Returns moved names.
    Moves, never deletes; the archive is git-excluded with its parent."""
    try:  # one git call, not one per file; on failure touch nothing
        r = subprocess.run(
            ["git", "ls-files", "--", "."], cwd=hdir, capture_output=True, text=True, timeout=5
        )
        if r.returncode != 0:
            return []
        tracked = {(hdir / ln).resolve() for ln in r.stdout.splitlines() if ln}
    except Exception:
        return []
    moved, actives = [], []
    for p, _text, fm in read_handoffs(hdir):
        if p.resolve() in tracked:  # never touch a committed file from a hook
            continue
        st = fm["status"]
        if st in ("done", "superseded"):
            moved.append(p)
        elif st == "active" and fm["branch"] == branch:
            actives.append((file_stamp(p, fm), p))
    if len(actives) > 1:
        actives.sort(reverse=True)
        newest = actives[0][0]
        cutoff = dt.timedelta(days=stale_days)
        moved += [p for s, p in actives[1:] if newest - s > cutoff]
    if not moved:
        return []
    adir = hdir / ARCHIVE_SUBDIR
    out = []
    try:
        adir.mkdir(exist_ok=True)
    except Exception:
        return []
    for p in moved:
        # link() fails if dest exists, so two sessions never clobber each other.
        for n in range(1, 100):
            dest = adir / (p.name if n == 1 else f"{p.stem}.{n}{p.suffix}")
            try:
                os.link(p, dest)
            except FileExistsError:
                continue
            except Exception:
                break
            try:
                p.unlink()
                out.append(p.name)
            except FileNotFoundError:  # another session moved it first
                dest.unlink(missing_ok=True)
            except Exception:
                pass
            break
    return out


def slug(value):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-")[:80] or "x"


# --- hamster state -----------------------------------------------------------
def claude_home():
    return Path(os.environ.get("CLAUDE_HOME") or (Path.home() / ".claude"))


def state_dir(*parts):
    """~/.claude/hamster/<parts...>, created on demand. HAMSTER_STATE overrides."""
    base = Path(os.environ.get("HAMSTER_STATE") or (claude_home() / "hamster"))
    p = base.joinpath(*parts) if parts else base
    try:
        (p if not parts or not p.suffix else p.parent).mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return p


def memory_dir(cwd):
    """Claude Code auto-memory directory for a project cwd."""
    return claude_home() / "projects" / re.sub(r"[/.]", "-", cwd) / "memory"


def has_navigator():
    import shutil

    return shutil.which("navigator") is not None
