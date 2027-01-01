<!-- Vendored from the pkm vault: notes/rust-design-patterns-moc.md (vault 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note, never this copy. -->

# MOC: Rust design patterns — Map of Content

> TL;DR: detailed human-readable reference notes built by the
> `rust-design-patterns` project — 23 Gang of Four (GoF) patterns (their OOP
> origin: intent, motivation, ASCII structure, consequences) and 13 Rust-native
> techniques, each with its Rust rendering and a cited verdict. All seven
> writing waves are complete (closed 2026-12-31); the frozen record of every
> row: `rust-design-patterns-ledger`.

Every note follows `rust-design-patterns-recipe`:
`## The pattern (OOP origin)` first — intent, motivation, structure,
consequences — then `## The Rust rendering` with compile-verified snippets, then
when the pattern earns its keep and when the language ate it. The 13 Rust-native
notes swap that origin section for `## The problem in unidiomatic Rust`. The
title's em-dash clause is the verdict. The agent-facing rule layer lives in the
"Rendering GoF patterns" sections of [rust-idioms-moc](../../rust-review/references/idioms-moc.md); the notes link to
those atomics and never restate them. The meta-verdict behind every note — check
whether the language already covers the scaffold — is
[skip-gof-patterns-rust-features-cover](../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md).

## Creational (wave 1 — written)

- [abstract-factory-in-rust](patterns/abstract-factory-in-rust.md) — product families as one trait with associated
  types; mixing families fails to compile, `dyn` only for runtime families
- [builder-in-rust](patterns/builder-in-rust.md) — the consuming builder with a validating `build(self)`:
  Rust's answer to named and optional arguments
- [factory-method-in-rust](patterns/factory-method-in-rust.md) — a required creation hook under a default
  algorithm; plain functions and enums eat the rest
- [prototype-in-rust](patterns/prototype-in-rust.md) — absorbed by `#[derive(Clone)]`; what remains is clone
  depth and the copy-vs-rebuild question *(contested; note shows both
  positions)*
- [singleton-in-rust](patterns/singleton-in-rust.md) — repudiated as architecture, exact as mechanism: inject
  the value, `OnceLock` as last resort *(contested; note shows both positions)*

## Structural (wave 2 — written)

- [adapter-in-rust](patterns/adapter-in-rust.md) — alive and nearly trivial: own the foreign value,
  implement your trait over it; coherence (the local-trait rule) eats the
  wrapper when the trait is local
- [bridge-in-rust](patterns/bridge-in-rust.md) — split the hierarchy in two only when both halves
  genuinely vary *(contested; note shows both positions)*
- [composite-in-rust](patterns/composite-in-rust.md) — trait-object tree for open node sets; recursive enum +
  `match` when the set is closed
- [decorator-in-rust](patterns/decorator-in-rust.md) — not a port but std's own style: wrapping types that
  re-implement the trait (`BufReader`, iterator adapters)
- [facade-in-rust](patterns/facade-in-rust.md) — mostly eaten by the language: modules and crates are the
  facade; the object stays only where orchestration carries state
- [flyweight-in-rust](patterns/flyweight-in-rust.md) — genuine but parochial: `Rc`-intern the shared
  immutable part, and only after a profile asks *(contested; note shows both
  positions)*
- [proxy-in-rust](patterns/proxy-in-rust.md) — alive as the gate: same trait as the service, decide then
  delegate; std ate the virtual proxy (`LazyLock`) and the protection proxy
  (lock guards)

## Behavioral (wave 3 — written)

- [chain-of-responsibility-in-rust](patterns/chain-of-responsibility-in-rust.md) — a live shape only where dispatch order
  is data; fixed pipelines want plain sequencing *(contested; note shows both
  positions)*
- [command-in-rust](patterns/command-in-rust.md) — alive for undo, queues, replay: the action is a value
  taking its context as `execute`'s argument
- [interpreter-in-rust](patterns/interpreter-in-rust.md) — alive as a problem, dead as a scaffold: recursive
  enum + `eval` match; the parse half is plain recursive-descent functions
  *(contested; note shows both positions)*
- [iterator-in-rust](patterns/iterator-in-rust.md) — not a port but a language trait: `impl Iterator` with
  `next` alone; a private iterator interface is the anti-pattern
- [mediator-in-rust](patterns/mediator-in-rust.md) — alive only inverted: the mediator owns the components
  and hands itself to them per call
- [memento-in-rust](patterns/memento-in-rust.md) — the snapshot is a value (`Clone`, serde); when the past
  must stay opaque (storable, not readable), the module-token form survives
  *(contested; note shows both positions)*
- [observer-in-rust](patterns/observer-in-rust.md) — alive as the event bus: closures in an event-keyed map;
  `Weak` handles replace the detach discipline
- [state-in-rust](patterns/state-in-rust.md) — the FSM is data: enum + `match` for closed sets,
  `dyn State` for open ones, typestate for compile-time protocols *(contested;
  note shows both positions)*
- [strategy-in-rust](patterns/strategy-in-rust.md) — the most alive and least nameable: a generic bound, a
  stored `fn`, or a closure; the class family is dead *(contested; note shows
  both positions)*
- [template-method-in-rust](patterns/template-method-in-rust.md) — the default trait method calling required steps;
  Rust has no super-call (an override cannot call the default it replaces), so
  composition-first often wins *(contested; note shows both positions)*
- [visitor-in-rust](patterns/visitor-in-rust.md) — `match` beats it for owned enums; `accept` dispatch and
  serde's data model own the open/foreign sets *(contested; note shows both
  positions)*

## Rust-native: type system (wave 5 — written)

- [typestate-in-rust](patterns/typestate-in-rust.md) — the protocol held by zero-sized type (ZST) markers and
  consuming transitions: out-of-protocol calls fail to compile, not at runtime
- [newtype-in-rust](patterns/newtype-in-rust.md) — the one-field tuple struct: zero-cost type distinction
  std itself is built from; how far `Deref` may reach is the contested seam
  *(contested; note shows both positions)*
- [parse-dont-validate-in-rust](patterns/parse-dont-validate-in-rust.md) — validators returning nothing are dead
  weight; the boundary is parsers returning the checked type (`FromStr`, serde,
  smart constructors)
- [sealed-trait-in-rust](patterns/sealed-trait-in-rust.md) — three lines of privacy close a trait's
  implementation set: semver headroom for traits users call and bound on, never
  implement

## Rust-native: runtime & state (wave 6 — written)

- [raii-guard-in-rust](patterns/raii-guard-in-rust.md) — the language is already the pattern: `Drop` releases
  at scope end, and the guard type makes use-after-release a compile error;
  `commit(self)` guards undo by default
- [mem-take-replace-in-rust](patterns/mem-take-replace-in-rust.md) — swap a cheap placeholder into the borrow and
  carry the value out owned; setup-only `mut` closes with a nested block or a
  rebind
- [interior-mutability-ladder-in-rust](patterns/interior-mutability-ladder-in-rust.md) — every shared-mutability type is an
  `UnsafeCell` plus an enforcement mechanism; pick the cheapest rung your access
  shape and thread boundary allow
- [on-stack-dynamic-dispatch-in-rust](patterns/on-stack-dynamic-dispatch-in-rust.md) — `let r: &mut dyn Trait = if … else …`:
  one ascription buys the vtable (dispatch table), no heap; erase-vs-generic is
  the contested seam *(contested; note shows both positions)*

## Rust-native: composition & modules (wave 7 — written)

- [pipeline-composition-in-rust](patterns/pipeline-composition-in-rust.md) — the pipeline is an iterator chain, not a
  framework: lazy combinators fuse stages, boxed stages only when order is
  runtime data; generics split the API per variant, type-class style
- [combinator-idioms-in-rust](patterns/combinator-idioms-in-rust.md) — `Option`/`Result` compose like values: map
  transforms, `and_then`/`or_else` sequence, defaults are lazy, `collect` hands
  back the first error
- [extension-trait-in-rust](patterns/extension-trait-in-rust.md) — your trait, their type, imported on demand:
  `FooExt` by convention, blanket-able over a bound; inherent methods always win
  lookup, so shadowing is the hazard
- [modules-as-interfaces-in-rust](patterns/modules-as-interfaces-in-rust.md) — visibility is the interface: private
  modules, `pub use` re-exports a flat vocabulary, dependency arrows point down
- [contained-mutability-in-rust](patterns/contained-mutability-in-rust.md) — share the service, hide the lock: private
  fields plus interior mutability behind `&self` methods police invariants at
  one choke point

## Related

- `rust-design-patterns` — the project these notes serve
- `rust-design-patterns-ledger` — the backlog; status of every row
- `rust-design-patterns-recipe` — the contract each note's shape follows
- [rust-idioms-moc](../../rust-review/references/idioms-moc.md) — the sibling corpus: atomic write-time rules, the agent
  layer these exposition notes link to
- [software-architecture-moc](../../rust-architecture/references/architecture-moc.md) — the corpus one level up: these notes render
  object-level scaffolds; that one picks the application structure the whole
  program lives in, one note per architecture with a consult table

## References

Not a research note — no external claims of its own; every factual claim lives
in a linked note with its `## References` citations.
