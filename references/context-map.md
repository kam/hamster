# Context map — where each fact lives

Every session pays for what loads at startup on every turn. A fact written to the wrong home is either paid for in every unrelated session or missed when it matters. Before writing any project fact, find its row here and write it there. This file is canonical in dev-lead (`skills/tech-lead/references/context-map.md`) and vendored, byte-identical, into hamster (`references/context-map.md`).

## The map

| Fact | Home | Loads | Cap |
|---|---|---|---|
| Commands; hard rules; gotchas that bite on any task; one pointer per top-level area | `CLAUDE.md` | every turn | 8,000 bytes target (startup bytes), 20,000 bytes hard per file (guarded) |
| Rules for one layer (models, views, tests) | `.claude/rules/<name>.md` with valid `paths:` frontmatter | when a matching file is read | ~1 KB each |
| How a component, field or check behaves: field rules, lock order, edge cases | the stack's reference doc (`docs/data-model.md`, `ARCHITECTURE.md`), else `docs/dev/<topic>.md`; never a file `CLAUDE.md` `@`-imports | by pointer, when followed | one topic per file |
| A lesson: a root cause that wasn't where the symptom pointed, a tooling trap, an approach abandoned and why | `docs/solutions/YYYY-MM-<topic>.md` | 6 filenames at start (dev-lead `solutions-recall`) | a few dated lines per topic |
| A mistake a hook can catch (a command shape, a path, a flag) | hamster rule (`/hamster:promote`) | when it fires | — |
| A decision with the options it rejected | `docs/decisions.md` (hamster `decisions`); long rationale in `docs/adr/` | decided rows of `docs/decisions.md`, capped; ADRs by pointer | — |
| What was built, why, task state | Navigator spec/task nodes | on demand | — |
| How the user works: preferences, corrections | auto-memory | `MEMORY.md` index | hamster `memory-prune` |
| Knowledge that holds beyond this project | knowledge vault (`/memory-vault:remember`) | recall on prompt | — |
| Where the session stands | handoff (`.claude/handoffs/`) | at start | 12,000 chars |

## Admission test for a `CLAUDE.md` line

Write a line to `CLAUDE.md` only when both hold:

1. A session starting **any** task in this repo would go wrong without it.
2. A one-line pointer to another file cannot carry it.

Everything else goes to its row above. `CLAUDE.md` gets at most one pointer per area (`docs/dev/billing.md` — billing models and jobs), never one per model, service or file; area pointers are admitted by this rule, not by the test. A fact needed only when working in one area fails test 1: it belongs in that area's reference doc or a path-scoped rule.

## What `CLAUDE.md` holds

Target ≤ 8,000 startup bytes. In order:

1. What the project is: 2–3 lines.
2. Commands: setup, test, lint, run; whether a push deploys.
3. Hard rules: one line each, the why in a clause.
4. Gotchas that bite on any task: one line each, what breaks and what to do instead.
5. Map: one row per top-level area, pointing at its reference doc.
6. Where the other docs live: decisions, solutions, specs, `docs/dev/`.
7. Bootstrap marker blocks (`## Rails agent rules` and the like) kept whole: the bootstraps check the heading and re-append a missing block.

## Startup bytes

The measure is what loads, not the size of one file: `CLAUDE.md` + `CLAUDE.local.md` + every file they `@`-import, recursively + every `.claude/rules/*.md` without valid `paths:` frontmatter. Moving detail into an `@`-imported file, or into a rule file with broken frontmatter, saves nothing. The 8,000-byte target applies to startup bytes; the guarded 20,000-byte cap applies to each instruction file.

## Over the cap

A dev-lead guard refuses an edit or merge that leaves an instruction file (`CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, or a symlink's referent) over 20,000 bytes and larger than before. When it refuses, or the file is already over the cap and a new fact qualifies:

- Write the fact to the area's reference doc, else `docs/dev/<topic>.md`, and skip the `CLAUDE.md` line.
- Report "`CLAUDE.md` over cap — run `/dev-lead:claude-md-split`".
- Never split mid-task: the split is its own branch and review.
