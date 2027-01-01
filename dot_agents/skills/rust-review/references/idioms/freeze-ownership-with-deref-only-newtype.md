<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/freeze-ownership-with-deref-only-newtype.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Wrap a finalized object in a `Deref`-only newtype to deny mutation

> TL;DR: after the build phase, move the value into a newtype with a private
> inner field that implements `Deref` but not `DerefMut` — everyone, including
> the owner, gets read access and no way to mutate.

## Use when / avoid when

Use when:

- A value has a construction/configuration phase and then a "finalized" phase
  where changing it would corrupt derived state or shared expectations — a
  config, a compiled plan, a validated snapshot.
- The finalized value is handed around, cloned, or stored in `mut` bindings, and
  "please don't change this" is too weak a contract: with only `Deref`,
  `frozen.field = x` cannot compile because it would need `&mut` to the inner
  value, and nothing can obtain one.
- A read-only view is genuinely a view *of the wrapped value* — that keeps the
  `Deref` honest (a smart-pointer-shaped relationship).

Avoid when:

- Readers also need to mutate sometimes — then don't freeze; keep the plain type
  and encode phases in the API instead (e.g. consume-`self` builders).
- The wrapper would also need `DerefMut` "just for one place": re-adding it
  erases the guarantee; the frozen type is the point.

## Idiomatic

```rust,run
mod config {
    #[derive(Debug, PartialEq)]
    pub struct Immutable<T>(T);

    impl<T> std::ops::Deref for Immutable<T> {
        type Target = T;

        fn deref(&self) -> &T {
            &self.0
        }
    }

    #[derive(Debug, PartialEq)]
    pub struct Config {
        pub a: usize,
        pub b: String,
    }

    impl Config {
        pub fn build(self) -> Immutable<Config> {
            Immutable(self)
        }
    }
}

use config::Config;

fn main() {
    let mut building = Config {
        a: 5,
        b: String::from("beta"),
    };
    building.a = 6;
    let frozen = building.build();
    // `frozen.a = 7` is a compile error: no DerefMut, so no &mut Config exists
    assert_eq!(frozen.a, 6);
    assert_eq!(frozen.b, "beta");
    println!("frozen config reads through Deref: a = {}", frozen.a);
}
```

This is the elements-of-rust "Deactivating Mutability" pattern: `Config` is
mutable while under construction, `build(self)` consumes it into
`Immutable(Config)`, and the newtype's only access path is `Deref` to a `&T`.
Field reads and `&Config` coercion still work everywhere; mutation is impossible
for every holder, because `DerefMut` deliberately does not exist.

## Non-idiomatic

```rust,run
struct Config {
    a: usize,
    b: String,
}

struct Finalized {
    config: Config,
}

fn main() {
    let building = Config {
        a: 5,
        b: String::from("beta"),
    };
    let mut done = Finalized { config: building };
    done.config.a = 99;
    println!(
        "finalized config rewritten by its owner: a = {}, b = {}",
        done.config.a, done.config.b
    );
}
```

Worse: `Finalized` *looks* like a freeze but leaks the inner value as a plain
field, so any owner with `&mut` rewrites the "final" config at will — finality
is convention, and the compiler enforces nothing. A `Deref`-only newtype moves
that promise into the type: the same mutation attempt under the idiomatic
wrapper is E0594 ("cannot assign to data in dereference of
`Immutable<Config>`"), because nothing can produce `&mut Config` through
`deref`.

## Related

- [implement-deref-to-expose-borrowed-view](implement-deref-to-expose-borrowed-view.md) — same mechanism pointed the other
  way: `Deref` exposing the borrowed view of an owning collection
- [reserve-deref-for-smart-pointers](reserve-deref-for-smart-pointers.md) — why this use is legal: the wrapper
  really is a pointer to the value it froze, not a fake base class
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — the general newtype move;
  this note specializes the wrapper for mutability rather than typing
- [shadow-mut-as-immutable-after-setup](shadow-mut-as-immutable-after-setup.md) — the lighter sibling: rebind `mut` to
  immutable to end a setup phase within one scope

## Sources

Upstream: <https://github.com/ferrous-systems/elements-of-rust>

- elements-of-rust — README.md §Deactivating Mutability: "a pattern for
  disabling mutability for 'finalized' objects, even in mutable owned copies …
  wrapping it in a newtype with a private inner value that implements Deref but
  not DerefMut" — `Immutable<T>(T)`, its `Deref` impl, and
  `Config::build(self) -> Immutable<Config>` as the finalize step
