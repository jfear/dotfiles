---
name: rust-review
description: >-
  Heavy Rust code review: run clippy pedantic, rustfmt, cargo-machete and cargo-audit, then walk the diff against a 161-note compile-verified idiom corpus and report findings cited by rule slug. Use when reviewing Rust changes or before committing Rust code.
---

# rust-review

Clippy catches lints; it cannot judge design. This skill reviews **taste**:
whether every decision in the diff — error type, borrow shape, signature,
dispatch, construction, naming — is the one you would defend in front of the
corpus. Run it as a subagent over the diff, not over the whole repo. Every
finding must cite the slug of a corpus note you actually read, so a human can
open the note and check the finding in one click. Uncited findings are
opinions; delete them.

## Workflow

### 1. Toolchain gate

```
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --all-features -- -W clippy::pedantic -D warnings
cargo test --workspace
cargo machete            # unused deps; skip with a note if not installed
cargo audit              # vulnerable deps; ditto
```

`-W clippy::pedantic` promotes the group and `-D warnings` denies it, so
pedantic findings fail the gate (verified against clippy, any flag order).
Any command that fails is an automatic BLOCK finding in the report — no
judgement, no severity debate. Do not review style on a tree that will not
build clean. Personal policy: clippy pedantic is NOT optional; a review that
skipped it is invalid (enforcement details: `references/taste.md`).

### 2. Map the diff to the corpus

For each hunk, list the decisions it makes: error handling, borrowing,
function signatures, dispatch (dyn vs generics), construction, mutability,
naming, unsafe, async, imports. Then open
`references/idioms-moc.md` — its groups are named by the decision you are
making — and read EVERY matching note under `references/idioms/` in full.
Never cite a rule from its slug alone; obey the note's Use when / avoid when,
not its title. Topics the idioms corpus never covered — async tasks and
cancellation, channels, low-level concurrency, perf/memory habits, numeric
correctness, serde wire formats, observability, unsafe deep-dives, rustdoc
contracts, naming, lint policy, Cargo layout — are reviewed against
`references/extras/` (its README indexes all notes).

29 notes are marked contested and show both positions. If a contested note
applies, name the position the surrounding codebase already follows, state
which position your finding takes, and why the diff's context picks it. A rule
you expected but cannot find: check `references/dropped-rules.md` — each row
records why the rule was cut. A row marked **reopened** has a replacement note
in `references/extras/` (currently `doc-section-headings-panics-errors` →
`references/extras/rustdoc-error-panic-safety-sections.md`); otherwise the cut is settled
and do not invent the rule.

### 3. Escalate beyond idioms

Some findings live above the idiom level. Do not re-derive those corpora
here; cite the sibling skill and its slug instead:

- Dependency direction, crate split, layering → `../rust-architecture`.
- A diff implementing a GoF pattern → `../rust-patterns`, starting from
  `skip-gof-patterns-rust-features-cover` (check the language already ate it).
- `Cargo.toml` additions or version bumps → `../rust-crates`.
- Test-quality findings (layering, TDD evidence, mutation) →
  `../rust-testing`.

Name the skill in the finding line, e.g.
`../rust-patterns: skip-gof-patterns-rust-features-cover`.

### 4. Report

```
## Findings
- BLOCK  src/store.rs:118  avoid-clone-to-satisfy-borrow-checker
  why: <one sentence naming the design error>; fix: <the corrected shape>.
- SHOULD src/api.rs:12  annotate-must-use-on-discarded-returns
  why: <...>; fix: <...>.
- NIT    src/lib.rs:3  no-glob-imports
  why: <...>; fix: <...>.
(toolchain-gate failures appear here as BLOCK, citing the failed command)

## Verdict
BLOCK | APPROVE

## Ledger
rules opened: N — applied X, skipped Y (one clause of reason per skip)
```

Done-when: every opened rule is either applied to the diff or explicitly
skipped for a stated reason; a single BLOCK finding ⇒ verdict BLOCK. "rules
opened: N" counts corpus notes you read to the end, not notes the MOC listed.

## Diff smells — quick list

Entry points into the corpus, not substitutes for it: spot the smell, then
read the note before writing the finding.

- panic reachable from bad input instead of only programmer error ->
  `panic-only-unrecoverable`
- `unwrap()` with no tiny, visible guarantee scope -> `unwrap-in-tiny-scopes`
- clone added to appease the borrow checker ->
  `avoid-clone-to-satisfy-borrow-checker`
- error type is `String` / `()` / a bare message ->
  `avoid-stringly-typed-errors`
- `anyhow` / `Box<dyn Error>` erased in a library's public API ->
  `concrete-error-types-not-erased` (the concrete vocabulary it wants:
  `domain-error-enum-per-crate`)
- `match` that only propagates an error the arm never handles ->
  `propagate-errors-with-question-mark`
- `use foo::*` glob import -> `no-glob-imports`
- discarding the return value would be a bug, no `#[must_use]` ->
  `annotate-must-use-on-discarded-returns`
- bool parameter that reads as a mystery at the call site ->
  `replace-bool-params-with-named-types`; every call site passes a literal,
  same or different -> `split-function-called-with-literal-bool`
- dyn over a closed set, or generics where the set is open ->
  `prefer-static-dispatch-trait-objects-when-open`; heterogeneous collection
  built generically -> `use-dyn-for-heterogeneous-collections`
- public type where adding a field/variant must stay non-breaking, no
  `#[non_exhaustive]` -> `mark-public-types-non-exhaustive`
- `Option` parameter that lets a caller silently skip a precondition ->
  `express-preconditions-in-signature`
- signature takes `String` / `Vec<T>` where a borrow works ->
  `accept-borrowed-types-in-signatures`
- `unsafe` block without a `// SAFETY:` contract ->
  `document-unsafe-preconditions`; `unsafe` scattered instead of contained ->
  `contain-unsafe-in-minimal-module`
- blocking work, or a `!Send` value held, across `.await` ->
  `keep-await-points-clean`
- `_` wildcard arm on an internal enum ->
  `match-exhaustively-on-internal-enums`

Rule text lives in the notes; this file only points. If a bullet here ever
disagrees with its note, the note wins — and fix the bullet.
