# Suppress a lint with `#[expect(lint, reason = "...")]`, never a bare `#[allow]`

> TL;DR: `#[allow]` silences a lint forever — including after the code it
> excused is fixed, deleted, or rewritten. `#[expect]` (stable since
> Rust 1.81) silences the same lint but warns when it no longer fires
> (`unfulfilled_lint_expectations`), so suppressions expire on their own;
> `reason = "..."` records why the deal exists. Keep the narrowest scope
> that works.

## Use when / avoid when

Use when:

- One known item trips a lint and the suppression is a temporary deal:
  the `reason` names the condition that ends it ("used by the importer
  landing next release"), and the compiler nags when it has ended.
- Scoping a suppression: put the attribute on the item — the `fn`, the
  `impl` — not the module, and never the crate root, so everything else
  in sight stays linted.
- Keeping the *blanket* rule out of source: no `#![deny(warnings)]` in
  a library — a future rustc must not break you or downstream; deny in
  CI instead and name lints individually
  ([keep-lint-policy-out-of-crate-source](../idioms/keep-lint-policy-out-of-crate-source.md)).
  `build.warnings = "deny"` (since Rust 1.97) denies warnings from your
  own workspace packages only — unlike `RUSTFLAGS="-D warnings"`, it
  leaves dependencies and their caches untouched.

Avoid when:

- Generated or macro-expanded code, where the lint fires in some
  expansions and not others: an `#[expect]` there flickers with
  unfulfilled-expectation warnings — `#[allow]` is the honest tool for
  output nobody hand-writes.
- Moving a whole file's policy: that belongs in `[lints]` in
  `Cargo.toml` — see [lint-cfg-check-and-missing-docs](lint-cfg-check-and-missing-docs.md).

## Idiomatic

```rust
/// The suppression self-destructs the day the importer lands: an
/// unfulfilled `expect` is itself a warning.
#[expect(dead_code, reason = "wired up by the importer landing next release")]
fn prepare_import() {}

/// Narrowest scope: the attribute sits on this `fn` only, so every
/// other item in the module keeps the lint.
#[expect(clippy::unused_async, reason = "async fixed by the handler trait")]
pub async fn ping() {}

/// No suppression at all is the baseline: most items deserve the lint
/// running on them.
pub fn checksum(bytes: &[u8]) -> u8 {
    bytes.iter().fold(0, |acc, b| acc ^ b)
}
```

## Non-idiomatic

```rust
// Crate-wide sledgehammer first: every lint rustc has not invented yet
// becomes a build break for this library and for anyone compiling it
// with a newer toolchain than the last release was cut on.
#![deny(warnings)]

// Permanent silence, too: when the importer ships, this `allow`
// outlives its excuse, and later edits hide behind a waiver nobody
// re-reads.
#[allow(dead_code)]
fn prepare_import() {}

#[allow(clippy::unused_async)]
pub async fn ping() {}

pub fn checksum(bytes: &[u8]) -> u8 {
    bytes.iter().fold(0, |acc, b| acc ^ b)
}
```

The asymmetry is the whole rule: `allow` fails silently when stale,
`expect` fails loudly when unnecessary — suppressions should rot in the
light. What `expect` does *not* do: shrink the scope of a crate-level
lint, or document itself — a `reason` should name a condition, not a
mood.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `lint-expect-over-allow`, `lint-build-warnings` — https://github.com/leonardomso/rust-skills
- Rust reference, `expect` and `reason` in the lints attributes — https://doc.rust-lang.org/reference/attributes/lints.html
