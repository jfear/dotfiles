<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/gate-serde-impls-behind-feature.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Feature-gate `Serialize`/`Deserialize` impls behind a `serde` feature

> TL;DR: when your library's data types offer serde support but the crate itself
> does not need serde, gate the impls behind a Cargo feature named exactly
> `serde` — one `cfg_attr` line keeps serde out of downstream builds until
> someone opts in.

## Use when / avoid when

Use when:

- You publish a crate whose types are data structures others may want to
  serialize (config files, IPC payloads), but your own code never calls serde:
  with the gate, downstream "only need to pay the cost of compiling Serde if
  they need those impls to exist".
- You add serde support to an already-published crate: serde becomes an optional
  dependency, so consumers who never opt in keep their old build graph.
- You pick the feature name: always `serde` — never `serde_impls` or
  `serde_serialization` — because consumers write `features = ["serde"]`.

Avoid when:

- The crate already depends on serde for other reasons: derive unconditionally;
  a gate nobody can turn off is decoration.
- The crate is a binary or otherwise private: there is no downstream compile
  cost to defend.
- The type is not a data structure at all: C-SERDE draws a continuum — `IpAddr`
  and `LinkedHashMap` yes, byteorder's zero-sized `LittleEndian` (which can
  never exist at runtime) no. No impls, nothing to gate.

## Idiomatic

```rust
// Snippet artifact: a real crate declares `serde` as an optional feature in
// Cargo.toml; this build never enables it, so the cfg lint must be silenced.
#![allow(unexpected_cfgs)]

// The gate line is the whole idiom: feature off derives nothing, feature on
// ships the serde impls.
#[cfg_attr(
    feature = "serde",
    derive(serde_derive::Serialize, serde_derive::Deserialize)
)]
pub struct Widget {
    pub name: String,
    pub count: u32,
}

fn main() {
    // Feature off: the type still works; the gated impls are simply inert.
    let widget = Widget { name: String::from("bolt"), count: 3 };
    assert_eq!(widget.count, 3);
}
```

With the derive form the companion manifest lines are
`serde = { version = "1.0", optional = true, features = ["derive"] }` (here in
the snippet's `deps:`, serde and serde_derive are declared directly); the
hand-written alternative gates identically —
`#[cfg(feature = "serde")] impl Serialize for Widget { … }` over the same
optional dependency. The feature-on build is what publish ships; the feature off
build above passing is the proof that the gate line is the only thing tying the
type to serde.

## Non-idiomatic

```rust
// Serde support is unconditional: every consumer pays for it.
#[derive(serde_derive::Serialize, serde_derive::Deserialize)]
pub struct Widget {
    pub name: String,
    pub count: u32,
}

fn main() {
    let widget = Widget { name: String::from("bolt"), count: 3 };
    assert_eq!(widget.count, 3);
}
```

Worse: serde and its proc-macro machinery now sit in every consumer's build
graph whether anyone serializes a `Widget` or not, and the dependency must be a
plain non-optional line in Cargo.toml. Consumers who only want a struct with two
fields inherit your serialization choice and its compile time. The mirror-image
mistake — gating, but under a clever name like `serde_impls` — is equally
hostile: it compiles, yet the ecosystem-standard `features = ["serde"]` request
silently resolves to nothing.

## Related

- [keep-serde-types-local](keep-serde-types-local.md) — the companion serde rule: this note decides who
  pays for the impls, that one decides which types may carry them at all
- [derive-common-traits-on-data-types](derive-common-traits-on-data-types.md) — same eager-derive habit, tiered: the
  std common traits stay unconditional, serde goes behind the flag
- [mark-public-types-non-exhaustive](mark-public-types-non-exhaustive.md) — the same publish-time cost and
  compatibility thinking applied to field lists instead of dependencies

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- deps: serde = "1", serde_derive = "1"
- api-guidelines — src/interoperability.md (C-SERDE): data structures implement
  `Serialize`/`Deserialize`; a crate that does not already depend on serde "may
  wish to gate Serde impls behind a Cargo cfg" so downstream pays only when
  needed; the cfg name "should be simply `serde`"; the canonical
  `#[cfg_attr(feature = "serde", derive(Serialize, Deserialize))]` and
  gated-manual-impl forms; the data-structure continuum
  (`LinkedHashMap`/`IpAddr` vs `LittleEndian`)
