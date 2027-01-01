---
name: rust-patterns
description: >-
  Design-pattern selection in Rust: a skip-GOF-first meta-rule plus 36 reference notes (23 GoF patterns in Rust + 13 Rust-native patterns) each with origin, ASCII structure, compiled Rust rendering and a verdict (earns its keep / the language ate it). Use when deciding whether a design pattern fits a Rust problem or how to render one idiomatically.
---

# rust-patterns

GoF is a useful index of recurring problems and a shared vocabulary for
review — not a to-do list. Rust features ate many of the 23, and 13
Rust-native techniques carry what is left, equally worthy of the name.
This skill picks the pattern; the corpus under `references/patterns/`
shows the rendering and the honest verdict. This file is the decision-first
front door: note bodies live there, never duplicated here.

## Skip GOF first — the meta-verdict

Before writing pattern-named machinery, name the language feature that
carries the intent. The language already has `enum`, `Iterator`, `Drop`,
closures, `OnceLock`, default trait methods and wrapping types — most GoF
scaffolds are unnecessary next to them. Keep the pattern vocabulary for
prose and review; drop the ceremony from the code. Entry point with the
full rule, both positions and a worked example:
[skip-gof-patterns-rust-features-cover](../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md).

## Meta-structure — 36 notes

- **GoF (23)**: creational (5), structural (7), behavioral (11) — each
  note opens with its OOP origin, then the Rust rendering and verdict.
- **Rust-native (13)**: type system (typestate, newtype, parse-don't-
  validate, sealed trait), runtime & state (RAII guard, mem::take/replace,
  interior-mutability ladder, on-stack dynamic dispatch), composition &
  modules (pipeline composition, combinator idioms, extension trait,
  modules as interfaces, contained mutability).

The index below enumerates all 36 with filename and verdict; the full map
with cross-links is `references/patterns-moc.md`. ⚔ = contested: the MOC
flags it and the note shows both positions.

## Index — Pattern | verdict | start at

Verdicts are one-line condensations of each MOC row's em-dash clause; the
note's own verdict decides. Bare filenames resolve under
`references/patterns/`.

### GoF creational (5)

| Pattern | Verdict | Start at |
| --- | --- | --- |
| Abstract Factory | one trait + assoc types = family; mixing fails to compile | `abstract-factory-in-rust.md` |
| Builder | consuming builder, validating `build(self)`: named args | `builder-in-rust.md` |
| Factory Method | required creation hook; plain functions and enums eat rest | `factory-method-in-rust.md` |
| Prototype ⚔ | absorbed by `#[derive(Clone)]`; rest is clone depth | `prototype-in-rust.md` |
| Singleton ⚔ | repudiated as architecture; inject value, OnceLock last | `singleton-in-rust.md` |

### GoF structural (7)

| Pattern | Verdict | Start at |
| --- | --- | --- |
| Adapter | alive, nearly trivial: own foreign value, impl your trait | `adapter-in-rust.md` |
| Bridge ⚔ | split the hierarchy only when both halves genuinely vary | `bridge-in-rust.md` |
| Composite | trait-object tree open; recursive enum + match when closed | `composite-in-rust.md` |
| Decorator | std's own style: wrapping types re-implement the trait | `decorator-in-rust.md` |
| Facade | mostly eaten; modules/crates are the facade | `facade-in-rust.md` |
| Flyweight ⚔ | parochial: Rc-intern the shared part, only after profile | `flyweight-in-rust.md` |
| Proxy | the gate: same trait, decide, delegate; std ate lazy+lock | `proxy-in-rust.md` |

### GoF behavioral (11)

| Pattern | Verdict | Start at |
| --- | --- | --- |
| Chain of Responsibility ⚔ | live only where dispatch order is data | `chain-of-responsibility-in-rust.md` |
| Command | alive for undo, queues, replay: the action is a value | `command-in-rust.md` |
| Interpreter ⚔ | alive as problem, dead as scaffold: enum + eval match | `interpreter-in-rust.md` |
| Iterator | not a port: language trait, implement `next` alone | `iterator-in-rust.md` |
| Mediator | alive only inverted: mediator owns components, hands self | `mediator-in-rust.md` |
| Memento ⚔ | snapshot is a value; module-token when past stays opaque | `memento-in-rust.md` |
| Observer | event bus: closures in an event-keyed map, Weak detaches | `observer-in-rust.md` |
| State ⚔ | FSM is data: enum+match closed, dyn open, typestate | `state-in-rust.md` |
| Strategy ⚔ | most alive, least nameable: bound, stored fn, closure | `strategy-in-rust.md` |
| Template Method ⚔ | default trait method; composition-first often wins | `template-method-in-rust.md` |
| Visitor ⚔ | match beats `accept` dispatch; serde owns open sets | `visitor-in-rust.md` |

### Rust-native (13)

| Pattern | Verdict | Start at |
| --- | --- | --- |
| Typestate | ZST markers + consuming transitions: bad calls won't compile | `typestate-in-rust.md` |
| Newtype ⚔ | one-field tuple struct: zero-cost; Deref reach is the seam | `newtype-in-rust.md` |
| Parse, don't validate | boundary parsers return the checked type; validators dead | `parse-dont-validate-in-rust.md` |
| Sealed trait | three lines of privacy close the impl set: semver headroom | `sealed-trait-in-rust.md` |
| RAII guard | the language is the pattern: Drop + use-after-release err | `raii-guard-in-rust.md` |
| mem::take/replace | swap a cheap placeholder, carry the value out owned | `mem-take-replace-in-rust.md` |
| Interior-mutability ladder | all UnsafeCell + enforcement; pick the cheapest rung | `interior-mutability-ladder-in-rust.md` |
| On-stack dynamic dispatch ⚔ | one ascription buys the vtable, no heap | `on-stack-dynamic-dispatch-in-rust.md` |
| Pipeline composition | iterator chain not framework; box only runtime order | `pipeline-composition-in-rust.md` |
| Combinator idioms | Option/Result compose like values: map, and_then, collect | `combinator-idioms-in-rust.md` |
| Extension trait | your trait, their type, imported on demand; FooExt | `extension-trait-in-rust.md` |
| Modules as interfaces | visibility is the interface; pub use = flat vocabulary | `modules-as-interfaces-in-rust.md` |
| Contained mutability | share the service, hide the lock behind `&self` methods | `contained-mutability-in-rust.md` |

## Workflow

1. Name the problem in domain terms, not pattern terms.
2. Check the skip-GOF meta-verdict first: is `enum`, `Iterator`, `Drop`, a
   closure, `OnceLock`, a default trait method, or a wrapping type already
   doing this? If yes — stop; the pattern name stays in prose only.
3. Pick the row in the index above.
4. Read the note fully: origin (or "The problem in unidiomatic Rust"), the
   ASCII structure, the compiled Rust rendering, and both "When it earns
   its keep" / "When the language ate it" — the When NOT half is
   load-bearing.
5. The note's verdict decides. The em-dash clause in the index is only the
   TL;DR; never rule from this table alone.
6. On ⚔ rows: the note shows both positions — take the position the
   codebase you are in already follows; do not import a new fight.

## Cross-skill

- Idiom-level renderings of the live patterns:
  `../rust-review/references/idioms/` — the `render-*` slugs
  (render-strategy-as-trait-or-closure, render-adapter-over-local-target-trait,
  render-composite-as-trait-object-tree, render-decorator-as-wrapping-impl,
  render-command-objects-for-deferred-undo,
  render-observer-as-closure-or-trait-bus,
  render-template-method-as-default-trait-method).
- All write-time idioms: `../rust-review/references/idioms-moc.md`.
- One level up, application structure: `../rust-architecture`.
- Turning a pattern judgment into review output: `../rust-review`.

## No invented verdicts

Every row traces to a bullet in `references/patterns-moc.md`, and each
bullet to its note's citations. A verdict you cannot trace is an opinion —
drop it or go read the note.
