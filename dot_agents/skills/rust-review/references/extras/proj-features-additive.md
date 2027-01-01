# Design Cargo features to be strictly additive

> TL;DR: Cargo unifies features across the dependency graph: if any
> crate in the build enables a feature on your crate, every other
> consumer gets it too. A feature that *removes* behavior can be
> switched on remotely by an unrelated dependency and silently break
> everyone. Features may only add — dependencies, impls, integrations;
> a `no_std` crate makes `std` a default feature, never `no-std` a
> subtraction feature.

## Use when / avoid when

Use when:

- Declaring any optional capability: `serialize = ["dep:serde"]` —
  `dep:` syntax also keeps the optional dependency's name out of the
  feature namespace.
- Shipping a `no_std`-capable crate: the baseline compiles without
  std, `default = ["std"]` opts the normal world in, and
  `#![cfg_attr(not(feature = "std"), no_std)]` follows the baseline.
- Two features are genuinely incompatible (backends linking
  conflicting C libraries): Cargo cannot enforce exclusion, so emit
  a `compile_error!` when both are set and document the limitation.

Avoid when:

- Writing subtraction features (`no-std`, `disable-x`, `no-default`):
  you cannot un-enable a feature another dependent turned on, so
  removal semantics are unsound by construction.
- Enforcing mutual exclusion through docs alone — the combination
  still resolves; only a compile-time tripwire makes it loud.

## Idiomatic

```toml
[features]
# The baseline is no_std; std ADDS capability, and shipping it in
# default keeps ordinary users on std without asking.
default = ["std"]
std = []

# Purely additive optional integration; dep: keeps the dependency
# name out of the feature namespace.
serialize = ["dep:serde"]

[dependencies]
serde = { version = "1", optional = true }
```

```rust
// lib.rs — every cfg adds capability; enabling a feature never
// removes a public item another feature or the baseline provided.
#![cfg_attr(not(feature = "std"), no_std)]

#[cfg(not(feature = "std"))]
extern crate alloc;

// Cargo cannot reject mutually exclusive features. When two are
// genuinely incompatible, make the illegal combination a loud
// compile error instead of a link-time mystery.
#[cfg(all(feature = "backend-a", feature = "backend-b"))]
compile_error!("features `backend-a` and `backend-b` are mutually exclusive");
```

## Non-idiomatic

```toml
[features]
# A subtraction feature: enabling no-std REMOVES behavior. Because
# Cargo unifies features across the graph, any dependent can turn it
# on and every other consumer silently loses std support.
no-std = []
```

```rust
// lib.rs — std is the baseline, gated away by a feature. One
// transitive edge enabling no-std drops std out from under code
// that still expects it; nothing in Cargo prevents that build.
#[cfg(not(feature = "no-std"))]
pub fn lookup(input: &str) -> std::collections::HashMap<String, usize> {
    let mut map = std::collections::HashMap::new();
    *map.entry(input.to_string()).or_insert(0) += 1;
    map
}
```

Worse: the breakage arrives without a version change you control —
some unrelated crate enables `no-std` in the graph, and two projects
depending on yours through different paths get two incompatible
builds of it. Additive features pass by construction: more features
always means more capability, never different behavior — the pattern
behind gating serde impls
([../idioms/gate-serde-impls-behind-feature.md](../idioms/gate-serde-impls-behind-feature.md)).

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `proj-feature-additive` — https://github.com/leonardomso/rust-skills
- The Cargo Book, features — https://doc.rust-lang.org/cargo/reference/features.html
