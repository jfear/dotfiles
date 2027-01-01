<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/keep-lint-policy-out-of-crate-source.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Keep `#![deny(warnings)]` out of published crates: name the lints, put `-D warnings` in CI

> TL;DR: in library source deny only named lints (`#![deny(missing_docs, …)]`);
> the blanket "no warnings" rule is a build setting — `RUSTFLAGS="-D warnings"`
> in CI — because rustc adds lints every release and a source-level
> `deny(warnings)` turns a toolchain update into a build break for you and every
> downstream user.

## Use when / avoid when

Keep the policy out of source (name lints, deny in CI) when:

- You publish a crate: downstream compiles with a rustc you do not choose, and
  the source chapter's mechanism is relentless — new lints warn for a grace
  period before becoming errors (the `overlapping-inherent-impls` case), and
  APIs get deprecated, so "something changes" is a matter of when.
- You care about specific disciplines: name them. The chapter lists
  warn-by-default lints "(hopefully) safe to deny" plus allow-by-default ones
  worth denying (`missing_docs`, `trivial_casts`, …) — and pointedly excludes
  `deprecated`, "as it is fairly certain that there will be more deprecated APIs
  in the future". The list is frozen at rustc 1.48: three of its names
  (`const_err`, `no_mangle_generic_items`, `private_in_public`) now warn as
  removed on rustc 1.101, so re-derive it from `rustc -W help` on your toolchain
  rather than pasting it.
- A developer or your CI wants everything denied anyway:
  `RUSTFLAGS="-D warnings" cargo build` — decoupled from the code, so relaxing
  it when a new toolchain lands is a config edit, not a source change.

The counter-position — in-source `deny(warnings)` is defensible when:

- The crate is an application you build, pin the toolchain for, and never
  publish: there the annotation keeps its promise, tree-wide and per build, and
  it is widespread for that reason — the chapter itself opens with the archetype
  ("a well-intentioned crate author wants to ensure their code builds without
  warnings") rather than with a rare bird.
- You accept the downstream escape hatch: consumers can pass `--cap-lints=warn`
  to turn your denies back into warnings — which is the point of the rule, that
  a blanket deny makes *you* the one who has to be capped.

## Idiomatic

```rust
// The same mechanism `lib.rs` carries, shown in a bin so the block has a
// `main`: the crate root denies only NAMED lints. The blanket "no
// warnings at all" rule lives outside the source, in the build:
// `RUSTFLAGS="-D warnings" cargo build`.
//! Library policy stated explicitly: the lints this project owns, by name.
#![deny(missing_docs, unused_results, unused_qualifications, trivial_numeric_casts)]

/// A reading in hundredths of a degree.
#[derive(Debug)]
pub struct Temperature(i32);

impl Temperature {
    /// Build a reading from hundredths of a degree.
    pub const fn from_hundredths(value: i32) -> Self {
        Self(value)
    }

    /// Render with exactly two decimal places.
    pub fn display(&self) -> String {
        format!("{:.2}", self.0 as f64 / 100.0)
    }
}

fn main() {
    let temp = Temperature::from_hundredths(2175);
    assert_eq!(temp.display(), "21.75");
    println!("{temp:?}");
}
```

Named denies say which disciplines the project owns, and each one is stable
contract: `missing_docs` means the same thing in every future rustc, so denying
it cannot ambush anyone. The price is honest work — the lint applies to the
crate root that carries it, so every public item, fields excepted, needs a doc
comment or the deny fires; that is the point of naming it. A newly-written named
lint you did not deny still warns, and CI's `RUSTFLAGS="-D warnings"` catches it
for your builds, while downstream users on the same new toolchain still compile
cleanly.

## Non-idiomatic

```rust
#![deny(warnings)]

// "All is well" — until the toolchain changes. Everything here compiles
// warning-free today, which is exactly why the annotation is a time bomb
// rather than a type error.
pub struct Temperature(i32);

impl Temperature {
    pub fn new(value: i32) -> Self {
        Self(value)
    }

    pub fn value(&self) -> i32 {
        self.0
    }
}

fn main() {
    let temp = Temperature::new(2175);
    assert_eq!(temp.value(), 2175);
    println!("builds warning-clean on today's rustc: {}", temp.value());
}
```

Legal, and it compiles clean on the pinned day it is written — that is the trap.
"By disallowing the compiler to build with warnings, a crate author opts out of
Rust's famed stability": rustc grows lints each release, deprecations turn
previously-silent calls into warnings, and every such change converts a green
build into a red one — not just for the author, but for every consumer of the
published crate who cannot pin your toolchain and did not opt into anything.
Worse, blanket denies collide with lint tooling: crates that supply additional
lints (clippy) "can no longer be used unless the annotation is removed", with
`--cap-lints=warn` as the downstream salvage. Fair to the other camp, and the
chapter concedes it by describing the practice at the top: for an unpublished
application with a pinned toolchain, `deny(warnings)` does exactly what its
author wants — a tree that will not build a warning — and it is short. The
disagreement is about scope, not intent: the promise is only keepable by whoever
controls the compiler, so the rule carves the published crate out. (The patterns
book is this rule's only source; the counter-position is observed practice the
chapter itself acknowledges, not a second citation.)

## Related

- [forbid-unsafe-crate-wide](forbid-unsafe-crate-wide.md) — the other crate-root attribute policy, and the
  dividing line: `forbid(unsafe_code)` is a property of the code and belongs in
  source; warning policy is a property of the build and does not
- [annotate-must-use-on-discarded-returns](annotate-must-use-on-discarded-returns.md) — per-API marking whose warning
  only bites when your lint level (named deny, or CI's `-D warnings`) says so
- [derive-common-traits-on-data-types](derive-common-traits-on-data-types.md) — the convention a named
  `deny(missing_debug_implementations)` would enforce without the blanket rule's
  blast radius

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/anti_patterns/deny-warnings.md: the crate-root
  `#![deny(warnings)]` example ("All is well") and its short-and-stops-the-build
  advantage; the drawbacks (opting out of stability, warn-then-deny grace
  periods with the `overlapping-inherent-impls` example, deprecations, "break
  the build whenever something changes", clippy unusable without removal,
  `--cap-lints=warn`); the two alternatives (decouple the build setting via
  `RUSTFLAGS="-D warnings" cargo build`, CI-settable without a code change; deny
  named lints, with the "(hopefully) safe to deny" list as of rustc 1.48.0, the
  extra allow-by-default list worth denying, and the deliberate exclusion of
  `deprecated`)
