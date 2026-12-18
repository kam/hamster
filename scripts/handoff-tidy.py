#!/usr/bin/env python3
"""handoff-tidy.py — keep handoffs small. Deterministic, stdlib only.

  handoff-tidy.py split <handoff.md>   Move history out of a handoff into
      archive/<stem>.history.md (appended, never overwritten): every
      `## Update …` section except the newest, any `## History`/`## Changelog`
      section, and audit-log entries beyond the last 10. The newest Update
      stays in place for the model to fold into the body (`/handoff compact`).
  handoff-tidy.py archive [<repo dir>] Move `done`/`superseded` handoffs and
      stale same-branch actives into .claude/handoffs/archive/ (the loader
      does this at session start too).
  handoff-tidy.py list [--json] [<repo dir>]   Active handoffs on every branch,
      newest first: file, branch, updated, title, next_action; `*` marks the
      one the loader shows for the current branch. Frontmatter and title only.
  handoff-tidy.py done [<name>] [--note <text>] [--dir <repo dir>]   Mark an
      active handoff `status: done`, stamp `updated`, append a closing audit
      entry. <name> is a path, file name, stem, or a unique part of the stem.
      Without <name>: the one active handoff on the current branch; with
      several, prints them and exits 2 so the caller can ask which.

Prints one line per action. Exit 0 on success or nothing to do, 1 on bad use
or no match, 2 when the choice is ambiguous.
"""
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
from _common import (  # noqa: E402
    ARCHIVE_SUBDIR,
    AUDIT_KEEP,
    HANDOFF_DIR,
    archive_stale,
    env_int,
    file_stamp,
    handoff_candidates,
    handoffs_to_load,
    is_history,
    is_tracked,
    is_update,
    newest_update,
    read_handoffs,
    repo_context,
    split_sections,
)


def split(path):
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    fm_end = text.find("\n---", 3) + 4 if text.startswith("---") else 0
    head, body = text[:fm_end], text[fm_end:]
    pre, sections = split_sections(body)

    newest = newest_update(sections)

    kept, moved = [], []
    for n, (h, b) in enumerate(sections):
        if n == newest:
            kept.append(b)
        elif re.match(r"##\s+Audit log", h, re.I) and is_history(h):
            lines = b.splitlines(keepends=True)
            entries = [i for i, ln in enumerate(lines) if ln.startswith("- ")]
            if len(entries) > AUDIT_KEEP:
                cut = entries[-AUDIT_KEEP]
                first = entries[0]
                moved.append("## Audit log (older entries)\n\n" + "".join(lines[first:cut]))
                b = "".join(lines[:first] + lines[cut:])
            kept.append(b)
        elif is_update(h) or is_history(h):
            moved.append(b)
        else:
            kept.append(b)

    if not moved:
        print(f"nothing to split in {path.name} ({len(text) // 1000} KB)")
        return
    adir = path.parent / ARCHIVE_SUBDIR
    adir.mkdir(exist_ok=True)
    hist = adir / f"{path.stem}.history.md"
    stamp = dt.datetime.now().strftime("%Y-%m-%dT%H:%M")
    chunk = f"\n# Split from {path.name} at {stamp}\n\n" + "".join(
        m if m.endswith("\n") else m + "\n" for m in moved
    )
    with hist.open("a", encoding="utf-8") as f:
        f.write(chunk)
    new = head + pre + "".join(kept)
    tmp = path.with_name(f".{path.name}.tmp")  # atomic: a crash never truncates
    tmp.write_text(new, encoding="utf-8")
    os.replace(tmp, path)
    print(
        f"split {path.name}: {len(text) // 1000} KB -> {len(new) // 1000} KB; "
        f"{len(moved)} section(s) appended to {os.path.relpath(hist)}"
    )


def archive(cwd):
    top, branch, _ = repo_context(cwd)
    if not top:
        print("not in a git work tree")
        return 1
    hdir = Path(top) / HANDOFF_DIR
    if not hdir.is_dir():
        print("no handoff directory")
        return 0
    moved = archive_stale(hdir, branch, env_int("HANDOFF_STALE_DAYS", 7))
    print(f"archived {len(moved)}: " + ", ".join(moved) if moved else "nothing to archive")
    return 0


def _title(text):
    for line in text.splitlines():
        if line.startswith("# "):
            t = line[2:].strip()
            return t[len("Handoff:"):].strip() if t.lower().startswith("handoff:") else t
    return ""


def _actives(hdir, top):
    """Untracked `active` handoffs on every branch, newest first, as dicts."""
    out = []
    for p, text, fm in read_handoffs(hdir):
        if fm["status"] != "active" or is_tracked(p, top):
            continue
        out.append(
            {
                "file": p.name,
                "path": str(p),
                "branch": fm["branch"],
                "updated": file_stamp(p, fm).strftime("%Y-%m-%dT%H:%M"),
                "title": _title(text),
                "next_action": fm.get("next_action", ""),
            }
        )
    return sorted(out, key=lambda h: h["updated"], reverse=True)


def _hdir(cwd):
    top, branch, _ = repo_context(cwd)
    if not top:
        print("not in a git work tree")
        return None, None, None
    return top, branch, Path(top) / HANDOFF_DIR


def list_handoffs(cwd, as_json=False):
    top, branch, hdir = _hdir(cwd)
    if not top:
        return 1
    if not hdir.is_dir():
        print("[]" if as_json else "no handoff directory")
        return 0
    actives = _actives(hdir, top)
    mine, _tracked, _other = handoff_candidates(hdir, top, branch)
    shown = {str(c[2]) for c in handoffs_to_load(mine) if c[1] == "active"}
    snaps = sum(1 for _p, _t, fm in read_handoffs(hdir) if fm["status"] == "auto-snapshot")
    for h in actives:
        h["loads"] = h["path"] in shown
        h["current_branch"] = h["branch"] == branch
    if as_json:
        print(json.dumps(actives, indent=2))
        return 0
    if not actives:
        print("no active handoffs")
    for h in actives:
        mark = "*" if h["loads"] else " "
        print(f"{mark} {h['updated'].replace('T', ' ')}  {h['branch']}  {h['file']}")
        if h["title"]:
            print(f"    {h['title']}")
        if h["next_action"]:
            print(f"    next: {h['next_action']}")
    if snaps:
        print(f"{snaps} auto-snapshot(s), not listed")
    return 0


def _resolve(actives, ref, branch, base="."):
    """(match, candidates): one handoff, or the list to choose from. `ref` is
    a path (relative to `base`), a file name, a stem, or part of a stem."""
    if ref is None:
        mine = [h for h in actives if h["branch"] == branch]
        return (mine[0], mine) if len(mine) == 1 else (None, mine)
    p = Path(ref).expanduser()
    if not p.is_absolute():
        p = Path(base) / p
    if p.is_file():
        hit = [h for h in actives if Path(h["path"]).resolve() == p.resolve()]
        if hit:
            return hit[0], hit
    exact = [h for h in actives if ref in (h["file"], h["file"][:-3])]
    if exact:
        return exact[0], exact
    part = [h for h in actives if ref.lower() in h["file"][:-3].lower()]
    return (part[0], part) if len(part) == 1 else (None, part)


AUDIT_HEADING = re.compile(r"^##\s+Audit log(?:\s*$|\s*[:(—–-])", re.I)


def _audit_append(body, entry):
    pre, sections = split_sections(body)
    for n, (h, b) in enumerate(sections):
        if AUDIT_HEADING.match(h):
            tail = "\n" if n < len(sections) - 1 else ""
            sections[n] = (h, b.rstrip("\n") + "\n" + entry + "\n" + tail)
            return pre + "".join(t for _, t in sections)
    return body.rstrip("\n") + "\n\n## Audit log\n\n" + entry + "\n"


def _close_frontmatter(fm_lines, stamp):
    """Set every `status:` to done (the parser reads the last one) and every
    `updated:` to the stamp; add `updated:` when absent."""
    out, seen = [], False
    for line in fm_lines:
        if re.match(r"^\s*status:", line):
            line = "status: done"
        elif re.match(r"^\s*updated:", line):
            line, seen = f"updated: {stamp}", True
        out.append(line)
    if not seen:
        out.append(f"updated: {stamp}")
    return out


def done(cwd, ref=None, note=""):
    top, branch, hdir = _hdir(cwd)
    if not top:
        return 1
    actives = _actives(hdir, top) if hdir.is_dir() else []
    match, cands = _resolve(actives, ref, branch, cwd)
    if not match:
        if not cands:
            where = f"matching `{ref}`" if ref else f"on branch `{branch}`"
            print(f"no active handoff {where}")
            return 1
        print(f"{len(cands)} active handoffs match; name one:")
        for h in cands:
            print(f"  {h['file']}  ({h['branch']}, {h['updated']}) {h['title']}")
        return 2
    path = Path(match["path"])
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        print(f"cannot read {path.name} as UTF-8 ({e.__class__.__name__}); close it by hand")
        return 1
    crlf = "\r\n" in text
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    text = text[len(bom):].replace("\r\n", "\n")
    lines = text.split("\n")
    close = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if lines[0].rstrip() != "---" or close is None:
        print(f"{path.name} has no frontmatter block; close it by hand")
        return 1
    stamp = dt.datetime.now().strftime("%Y-%m-%dT%H:%M")
    fm = _close_frontmatter(lines[1:close], stamp)
    body = "\n".join(lines[close + 1 :])
    entry = f"- {stamp} done" + (f": {note.strip()}" if note.strip() else ".")
    new = "\n".join(["---", *fm, "---"]) + "\n" + _audit_append(body, entry)
    if crlf:
        new = new.replace("\n", "\r\n")
    tmp = path.with_name(f".{path.name}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write((bom + new).encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    print(f"closed {path.name} ({match['branch']}); archived at the next session start")
    return 0


def main(argv):
    if len(argv) >= 2 and argv[1] == "split" and len(argv) == 3:
        split(argv[2])
        return 0
    if len(argv) >= 2 and argv[1] == "archive":
        return archive(argv[2] if len(argv) > 2 else ".")
    if len(argv) >= 2 and argv[1] == "list":
        rest = argv[2:]
        as_json = "--json" in rest
        rest = [a for a in rest if a != "--json"]
        return list_handoffs(rest[0] if rest else ".", as_json)
    if len(argv) >= 2 and argv[1] == "done":
        ref, note, cwd, rest = None, "", ".", argv[2:]
        while rest:
            a = rest.pop(0)
            if a == "--note" and rest:
                note = rest.pop(0)
            elif a == "--dir" and rest:
                cwd = rest.pop(0)
            elif ref is None and not a.startswith("--"):
                ref = a
            else:
                print(__doc__, file=sys.stderr)
                return 1
        return done(cwd, ref, note)
    print(__doc__, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
