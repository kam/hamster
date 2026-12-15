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

Prints one line per action. Exit 0 on success or nothing to do, 1 on bad use.
"""
import datetime as dt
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
    repo_context,
    split_sections,
)

DATE = re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2})?")


def split(path):
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    fm_end = text.find("\n---", 3) + 4 if text.startswith("---") else 0
    head, body = text[:fm_end], text[fm_end:]
    pre, sections = split_sections(body)

    updates = [
        n for n, (h, _) in enumerate(sections) if re.match(r"##\s+Update\b", h, re.I)
    ]
    newest = None
    if updates:
        def key(n):
            m = DATE.search(sections[n][0])
            return (m.group(0).replace(" ", "T") if m else "", -n)
        newest = max(updates, key=key)

    kept, moved = [], []
    for n, (h, b) in enumerate(sections):
        if n in updates and n != newest:
            moved.append(b)
        elif re.match(r"##\s+(History|Changelog)\b", h, re.I):
            moved.append(b)
        elif re.match(r"##\s+Audit log\b", h, re.I):
            lines = b.splitlines(keepends=True)
            entries = [i for i, ln in enumerate(lines) if ln.startswith("- ")]
            if len(entries) > AUDIT_KEEP:
                cut = entries[-AUDIT_KEEP]
                first = entries[0]
                moved.append("## Audit log (older entries)\n\n" + "".join(lines[first:cut]))
                b = "".join(lines[:first] + lines[cut:])
            kept.append(b)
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
    path.write_text(new, encoding="utf-8")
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


def main(argv):
    if len(argv) >= 2 and argv[1] == "split" and len(argv) == 3:
        split(argv[2])
        return 0
    if len(argv) >= 2 and argv[1] == "archive":
        return archive(argv[2] if len(argv) > 2 else ".")
    print(__doc__, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
