---
name: rust-taste
description: Decision gates for writing Rust with taste: architecture check, pattern check (skip GoF the language already eats), idiom and crate choice, plus the owner's canonical personal-taste rules (clippy pedantic, anyhow/thiserror, newtypes, invariants in types). Use before and while writing or refactoring any Rust code.
---

# rust-taste

The compiler and clippy cover syntax and local lint; they supply no taste.
This suite supplies the decisions they cannot make: which architecture the
tool actually demands, whether a named pattern survives contact with Rust,
which idiom resolves a nontrivial write-time choice, which crate is the
community pick. This file is the lite generation hub — load it before and
while writing Rust and run each gate below the moment it applies. The
sibling skills carry the corpora and the enforcement detail.

## Gate 1 — architecture: starting a project/crate or a big new module

1. Name the tool shape you are ACTUALLY building: one-shot CLI, streaming
   pipeline, CLI with domain rules + swappable storage, one core + many
   faces, transport library, plugin host, event store with replay.
2. Pick that row in the consult table of
   `../rust-architecture/references/architecture-moc.md` and read the note
   it names before scaffolding.
3. YAGNI: default to plain modules. Add a crate, layer, or trait only when
   real reuse or a compiler-visible dependency edge demands it.

Deep: `../rust-architecture/SKILL.md`
(table: `../rust-architecture/references/architecture-moc.md`)

## Gate 2 — pattern: before implementing any named design pattern

Check the verdict index `../rust-patterns/references/patterns-moc.md`
first. The language ate much of GoF: `#[derive(Clone)]` (Prototype),
modules and crates (Facade), the `Iterator` trait, enum + `match` (State
for closed sets, Interpreter's `eval`). What stays alive wears a Rust
shape: Strategy as a generic bound, stored `fn`, or closure; Command as a
value for undo, queues, replay; Observer as a closure-keyed event bus;
Template Method as a default trait method in framework code
(composition-first in application code — contested); Decorator as
wrapping types — std's own style — and Adapter as a thin local wrapper.
Start from the meta-verdict
`skip-gof-patterns-rust-features-cover`, then the pattern's own verdict:
earns its keep, or the language ate it.

Deep: `../rust-patterns/SKILL.md`
(corpus: `../rust-patterns/references/patterns-moc.md`)

## Gate 3 — idiom: at the keyboard, when a decision is nontrivial

Triggers: error types, borrow-checker fights, builder vs Option-params,
dyn vs generic, newtype design. Search
`../rust-review/references/idioms-moc.md` for the matching `##` decision group
(do not load the whole 470-line file), open only that group's headings, and
read every matched note in full. Never
apply a rule from its slug alone; obey its Use when / avoid when. 29 notes
are contested and show both sides: take the position the surrounding
codebase already follows, and say which you took. No match?
`../rust-review/references/dropped-rules.md` records the rules that were
seen and deliberately rejected — the rule is not missing.

Deep: `../rust-review/SKILL.md`

## Gate 4 — crate: before adding any dependency

Check `../rust-crates/SKILL.md` for the community pick for the job. Error
policy: `anyhow` in binaries, `thiserror` in libraries. Prefer std; a new
dependency must earn its compile time. Keep the manifest updated and clean
with cargo-machete and cargo-audit per rust-crates.

Deep: `../rust-crates/SKILL.md`

## Personal taste — canonical screen

One line each; the named deep skill carries the enforcement detail.

- clippy pedantic, always — rust-review.
- Prefer a workspace split into logical compilation units when the project
  has multiple concerns — rust-architecture (a one-shot tool stays plain
  modules; see its YAGNI gate).
- `anyhow` in binaries, `thiserror` in libraries — rust-crates.
- Document every public trait/fn/struct; add compiled doc examples for
  nontrivial public API — rust-review.
- Prefer `Result` over panics: panic only on programmer error, and use
  `unwrap()` only in tiny, visible guarantee scopes — idioms
  (`panic-only-unrecoverable`, `unwrap-in-tiny-scopes`).
- Integration and e2e tests over unit tests; test OUR functionality,
  never third-party behaviour — rust-testing.
- Always red/green TDD; verify the tests were not edited to pass —
  rust-testing.
- cargo-mutants on core domain logic — rust-testing.
- cargo-audit + cargo-machete: dependencies updated and clean —
  rust-crates.
- Prefer fluent chaining when it reads clearly — idioms
  (`builder-setters-consume-self`, `de-nest-combinator-chains`).
- Encode invariants in the type system where possible: typestate,
  `try_from`, newtypes — idioms.
- Newtype key values, validated at construction — idioms
  (`use-newtype-to-distinguish-same-shaped-values`,
  `validate-newtypes-at-construction`).

## Phase map

| Task | Load |
| --- | --- |
| Writing / refactoring Rust | this skill (lite) |
| Reviewing a Rust diff / pre-commit | `../rust-review/SKILL.md` — run as a subagent |
| Choosing project architecture | `../rust-architecture/SKILL.md` |
| Choosing or rendering a pattern | `../rust-patterns/SKILL.md` |
| Choosing crates / touching Cargo.toml | `../rust-crates/SKILL.md` |
| Writing or reviewing tests | `../rust-testing/SKILL.md` |
