---
name: rust-architecture
description: Choose the architecture of a Rust tool: a consult table from tool shape (one-shot CLI, streaming pipeline, one core many faces, plugin host, ...) to 14 reference notes with compile-verified Rust shapes, real-repo citations and honest verdicts. Use when designing a new Rust project, workspace or module layout, or restructuring dependency direction.
---

# rust-architecture

Architecture is the dependency arrows — not the boxes, not the folder names.
In Cargo an arrow is only compiler-visible at a **crate edge**: inside one
crate any module may `use` any other, so every direction rule held only by
visibility or naming is honorary (`dependency-rule-family-compared.md`).
This skill picks the shape; the notes under `references/architecture/` give
the smallest idiomatic Rust rendering of each shape, real-repo citations, and
the honest verdict — including "the brand adds nothing" where true. The
corpus map with the full table and per-wave summaries is
`references/architecture-moc.md`; this file is the front door and does not
duplicate note content. Bare note filenames below resolve under
`references/architecture/`.

## Consult — name the tool shape you are ACTUALLY building, then pick the row

Not the architecture you heard of first. One row, one starting note; read the
note in full — each says when *not* to use it and which neighbor fits better.

| Tool shape | Start at |
| --- | --- |
| One-shot CLI: input file → output file, no state | `fcis-in-rust.md` |
| Streaming pipeline: records through stages | `pipes-and-filters-in-rust.md` |
| CLI with real domain rules + swappable storage | `hexagonal-in-rust.md` |
| Many independent features, shared conventions | `vertical-slice-in-rust.md` |
| One core, several faces (CLI + GUI + agent) | `core-plus-thin-clients-in-rust.md` |
| Shared mutable state, concurrent clients | `actor-single-writer-in-rust.md` |
| GUI app in Rust | `elm-architecture-in-rust.md` (TEA = state discipline; the egui/iced/Slint render-plane decision is the vault note `rust-gui-framework-tradeoffs` — not vendored here) |
| Classic n-tier service (web + DB) | `layered-in-rust.md`, then `clean-architecture-in-rust.md` / `onion-in-rust.md` via rule 4 |
| Network transport library | `sans-io-in-rust.md` |
| Event store with replay/audit requirements | `event-sourcing-cqrs-in-rust.md` |
| Extendable tool: third-party plugins | `plugin-microkernel-in-rust.md` |

## Cross-cutting rules the corpus keeps repeating

1. **Side effects belong at the boundary.** FCIS, hexagonal ports and
   sans-I/O are the same wall seen from three doors: the core decides and
   hands effects to the edge; the shell/driver executes them
   (`fcis-in-rust.md`, `hexagonal-in-rust.md`, `sans-io-in-rust.md` — the
   sans-I/O note files FCIS as its "push-shaped sibling; same wall,
   different door").
2. **The brand adds nothing by default.** All four dependency-rule brands
   reduce to "a trait declared by the inner side, an impl in an outer crate,
   a wiring point" (`dependency-rule-family-compared.md`); Clean bills
   itself as a trait-per-use-case tax (`clean-architecture-in-rust.md`);
   the plugin note states flatly that "the brand adds nothing above that
   boundary decision" (`plugin-microkernel-in-rust.md`). Every note's
   "When NOT to use it" section is load-bearing — read it before adopting,
   never after.
3. **Crate vs module.** Publish a boundary as a crate when it must be
   *reused* or its dependency direction must be *compiler-enforced*; keep
   app-private glue in modules
   (`../rust-review/references/idioms/prefer-small-single-purpose-crates.md`,
   `../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md`,
   exactly as the MOC's closing paragraph).
4. **Family overlap is naming more than structure.** Layered, Hexagonal,
   Onion and Clean state one dependency rule and differ mainly in ring
   names; read `dependency-rule-family-compared.md` before choosing among
   them — the only compiler-visible difference is which boundaries are
   crate edges.

## Workflow when the task is a real project

1. Run the consult row above; read that note fully — the compile-verified
   shape and the citations live there, not here.
2. Before scaffolding, ask the YAGNI question: **could plain modules + one
   crate pass the next 6 months?** Default yes — add a crate, layer or
   trait only when real reuse or an enforced edge demands it (rule 3;
   `layered-in-rust.md` and `vertical-slice-in-rust.md` both disclaim
   small tools in "When NOT to use it").
3. Escalate workspace/crate-layout policy to `references/taste.md`.
4. Record the decision — chosen shape + why, a paragraph — in the project
   README or AGENTS.md, so the next reader re-decides from evidence instead
   of inferring a brand from folder names.

## Phase pointers

- Entry: `../rust-taste/SKILL.md` Gate 1 routes design work here.
- Findings about an existing tree: escalate to `../rust-review/SKILL.md`
  and cite this corpus in the finding line by note slug, e.g.
  `../rust-architecture: dependency-rule-family-compared` — same citation
  discipline as its idiom findings.
- Object-level pattern questions: `../rust-patterns/SKILL.md`; write-time
  idioms: `../rust-review/references/idioms-moc.md`.

## No invented verdicts

Every shape, rule and verdict here traces to a file under
`references/architecture/` or a note the MOC cites. Spot-cite the filename
inline when advising; a verdict you cannot trace to a note is an opinion —
drop it or go read the note.
