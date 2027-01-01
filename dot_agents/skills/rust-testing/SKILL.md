---
name: rust-testing
description: >-
  Rust testing discipline: red/green TDD with an anti-cheat check (verify tests were not altered to pass), integration and end-to-end tests over unit tests, test only our own functionality never third-party behaviour, and cargo-mutants mutation testing on core domain logic. Use when writing or reviewing Rust tests and test strategy.
---

# rust-testing

Tests are the executable specification: they earn their keep by failing for
the right reason, not by existing. The load-bearing principle: **a test you
never watched fail proves nothing**. A green suite of tests nobody saw fail
is decoration. Idiom notes cited below resolve under
`../rust-review/references/idioms/`.

## Test pyramid (policy)

1. Integration and e2e FIRST: exercise the crate's public API (`tests/` at the
   package root; in a workspace `crates/<crate>/tests/`) and the real binary's
   behaviour end to end.
2. Unit tests only for dense pure logic that integration cannot reach
   cheaply — parsers, validators, state transitions.
3. NEVER test third-party functionality. Do not assert serde serialises
   correctly; DO assert our types serialise to our agreed shape. Testing a
   dependency's contract wastes runtime and files false failures on upgrades.

## Red/green TDD workflow

1. Write the failing test FIRST, named for the behaviour. Integration goes
   under the package's `tests/` directory (the package root; in a workspace
   `crates/<crate>/tests/`); a `#[cfg(test)]` module only for pure units.
   Commit nothing yet.
2. Run it. WATCH it fail with the expected failure mode — read the assert
   output, not just the exit code. Record the failure line in your work log.
3. Implement the minimum to pass. Run again; green.
4. ANTI-CHEAT CHECK (owner policy): the test file must be unchanged between
   the red run and the green run. Verify with `git diff` — implementation
   changes only, never test changes. A genuine spec change gets its own
   red/green cycle with the reason stated. If you edited the test to make it
   pass, that is a BLOCK finding in self-review.
5. Refactor with tests green. Commit red+green together, quoting the
   recorded failure line in the commit message body.

## Layout

- `tests/` — integration and e2e at the package root (in a workspace,
  `crates/<crate>/tests/`); public API only, used as a consumer uses it.
- `#[cfg(test)] mod tests` — white-box units for pure logic.
- Names read as specifications: `what_happens_when...` or
  `domain_condition_expectation` — e.g. `expired_token_returns_auth_error`.
- Fixtures over shared mutable setup; each test builds its own world.
- No sleep-based synchronisation — channels, or polling with a timeout.
  `thread::sleep` in a test is a finding.
- `unwrap()` is sanctioned in tests: the panic trace is the diagnostics
  (`unwrap-in-tiny-scopes.md` — tests and examples are the authorised zone).
  That licence does not leak into production code.

## Commands

```
cargo test --workspace
cargo test --workspace -- --nocapture   # when diagnosing
cargo mutants -j 4                      # cargo-mutants; skip with a note if not installed
```

## Mutation testing on core domain logic

- When: pure decision logic — parsers, validators, state transitions,
  pricing rules, filters. Run cargo-mutants on these before calling a
  domain module done.
- What: it flips operators and boundaries (`<` → `<=`, `&&` → `||`). Every
  surviving mutant in core domain is a gap in your assertions: add the
  missing assertion, or document why the mutant is equivalent.
- Not for: I/O glue, FFI, `unsafe` blocks, generated code.

## What tests must assert

- Assert the shape/content the contract promises, not incidental
  formatting.
- Error tests assert the error VARIANT —
  `matches!(err, Error::NotFound { .. })` — never just `is_err()`. An
  `is_err()` test passes for the wrong reason: any unrelated failure keeps
  it green.
- Where rendered error text is asserted, the message shape follows
  `error-message-style.md` (lowercase, verb-first, no trailing punctuation);
  prefer matching the variant structurally and assert the message only when
  the message is the contract.
- Async tests use `#[tokio::test]`. A test that spawns tasks must terminate
  deterministically: await every join handle; no race between spawned work
  and assertions.
- One behaviour per test. Two behaviours in one test cannot tell you which
  one broke.

## Cross-skill pointers

- Test-quality findings during review (layering, missing red-run evidence,
  surviving mutants) → `../rust-review/SKILL.md`; cite this skill's rule
  plus the idiom slug where applicable, e.g.
  `../rust-testing: anti-cheat`, `../rust-review: unwrap-in-tiny-scopes`.
- Error design (anyhow vs thiserror, variant shape) →
  `../rust-crates/SKILL.md`.
- Public API surface under test → `../rust-review` idiom notes
  (`mark-public-types-non-exhaustive.md`, `concrete-error-types-not-erased.md`).

Owner policy in one screen: `references/taste.md`.
