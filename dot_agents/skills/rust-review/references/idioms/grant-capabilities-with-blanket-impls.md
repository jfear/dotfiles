<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/grant-capabilities-with-blanket-impls.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Give every type meeting bounds a capability via blanket `impl<T: …> Trait for T`

> TL;DR: when a behavior is mechanical from existing traits, implement it once
> for all `T` satisfying those bounds — every type meeting them, including ones
> written later, gets the capability with no per-type wiring.

## Use when / avoid when

Use when:

- A capability is expressible entirely through other traits — a "shout" that is
  just `Display` formatting — so the impl body is identical for every
  implementor.
- You are designing std-style bridges: std's own machinery is blanket impls,
  `impl<T: Display> ToString for T` and `impl<T, U: From<T>> Into<U> for T` —
  the second is exactly why you implement `From` and never `Into` by hand.
- You want the capability to cover types you will never enumerate: yours, std's,
  and downstream crates' types, automatically, by satisfying the bound.

Avoid when:

- Users are meant to implement the trait themselves: a blanket impl reserves
  *every* impl of that trait — by coherence (impls of a trait must not overlap),
  no downstream crate (and not even you, later) can implement it for any type,
  specialized or not.
- Exceptions or per-type overrides may be needed; there is no stable
  specialization (the nightly-only feature for overriding a blanket impl with a
  more specific one) to carve them out of a blanket.
- The capability is not uniform for all bound-satisfying types — then it is a
  real design decision per type, and per-type impls say so.

## Idiomatic

```rust
use std::fmt::Display;

trait Shout {
    fn shout(&self) -> String;
}

// One impl: every `Display` type — u8, &str, String, and anything written
// later, here or downstream — gets `.shout()` for free.
impl<T: Display> Shout for T {
    fn shout(&self) -> String {
        format!("{self}!")
    }
}

fn main() {
    assert_eq!(7u8.shout(), "7!");
    assert_eq!("rust".shout(), "rust!");
}
```

## Non-idiomatic

```rust
trait Shout {
    fn shout(&self) -> String;
}

impl Shout for u8 {
    fn shout(&self) -> String {
        format!("{self}!")
    }
}

impl Shout for String {
    fn shout(&self) -> String {
        format!("{self}!")
    }
}

impl Shout for f64 {
    fn shout(&self) -> String {
        format!("{self}!")
    }
}

fn main() {
    assert_eq!(7u8.shout(), "7!");
    assert_eq!("rust".to_string().shout(), "rust!");
    assert_eq!(1.5f64.shout(), "1.5!");
}
```

Worse: the same body copy-pasted once per type, and the list is never finished.
Every type that later wants the capability needs another hand-written block
edited into the crate that defines the trait, every forgotten std type is a
silent hole, and a downstream crate's own types cannot be included at all
without the trait author's source. The blanket version states the rule once —
"`Display` is what it takes to shout" — and the compiler applies it to the whole
type universe, present and future. The chapter shows both blanket shapes: the
bare marker `trait Blanket {}` with `impl<T> Blanket for T {}`, and
`impl<T: Default + Copy, const LENGTH: usize> From<Vec<T>> for Buffer<T, LENGTH>`
— one impl granting the `Vec`→`Buffer` conversion to *every* element type
meeting the bounds. The chapter uses it for `&str`, and it is equally available
to `i32`. The cost to know before reaching for the pattern: taking the blanket
claims the trait for everyone, so it must be a capability, not an extension
point.

## Related

- [implement-from-and-tryfrom-not-into](implement-from-and-tryfrom-not-into.md) — std's flagship blanket (`Into` for
  every `T` where `U: From<T>`) is why you implement only `From`
- [extend-foreign-types-via-extension-traits](extend-foreign-types-via-extension-traits.md) — sibling mechanism: the
  extension trait is often handed out by a blanket impl over a bound
- [seal-traits-for-controlled-extension](seal-traits-for-controlled-extension.md) — the same machinery inverted: a
  private supertrait confines impls to your crate instead of handing the trait
  to everyone
- [bundle-bounds-behind-named-traits](bundle-bounds-behind-named-traits.md) — naming a bound list is itself done
  with `impl<T: Fn + Send + …> NamedTrait for T`

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch07/blanket-trait/src/main.rs: the marker shape
  `trait Blanket {}` / `impl<T> Blanket for T {}`, and the bounded blanket
  `impl<T: Default + Copy, const LENGTH: usize> From<Vec<T>> for Buffer<T, LENGTH>`
  that grants the `Vec`→`Buffer` conversion to every element type meeting the
  bounds (the chapter converts `Vec<&str>`; `i32` works from the same impl)
