<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/use-newtype-to-distinguish-same-shaped-values.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Wrap same-shaped values in newtypes when confusing them is a bug

> TL;DR: when two `u32`/`f64` values must never be interchanged, give each its
> own single-field tuple struct; a `type` alias is the same underlying type and
> catches nothing.

## Use when / avoid when

Use when:

- A parameter's unit or role is invisible in its type — distance in miles vs
  kilometers, bits vs bytes — and swapping two arguments yields a wrong number,
  not a compile error.
- A public API exposes a bare `String`/`f64` and you want to control the
  interface (e.g. a `Password(String)` whose `Display` redacts) or keep the
  implementation type swappable behind the wrapper.
- A `bool`/integer argument could mean several things at the call site
  (`Widget::new(true, false)`); a deliberate small type says what the argument
  means.

Avoid when:

- The two names describe the same value in the same interpretation — that is
  what a `type` alias is for; a wrapper would add pass-through methods and trait
  impls for every operation you want to expose, with no safety gain.
- The distinction you want is "which values are legal", not "which meaning" —
  that decision belongs to the constructor, see
  [validate-newtypes-at-construction](validate-newtypes-at-construction.md).

## Idiomatic

```rust,run
#[derive(Debug, PartialEq, Clone, Copy)]
struct Miles(u32);

#[derive(Debug, PartialEq, Clone, Copy)]
struct Kilometers(u32);

impl Kilometers {
    fn to_miles(self) -> Miles {
        Miles(self.0 * 10 / 16)
    }
}

fn are_we_there_yet(distance_travelled: Miles) -> bool {
    distance_travelled.0 >= 100
}

fn main() {
    let distance = Kilometers(161);
    // `are_we_there_yet(distance)` is a compile error: expected Miles, found
    // Kilometers — the compiler reminds you to convert.
    assert_eq!(distance.to_miles(), Miles(100));
    assert!(are_we_there_yet(distance.to_miles()));
    assert!(!are_we_there_yet(Kilometers(120).to_miles()));
    println!("161 km converts to Miles(100) before the call; arrived = true");
}
```

Two tuple structs, one field each, plus explicit conversion methods — the shape
the API guideline (C-NEWTYPE) and the Community Patterns book both give, and the
same construction the idiomatic-rust-book example uses for
`BitCount`/`ByteCount`. Wrapper and wrapped are *different types*, so the call
site cannot mix them; the wrapper is zero-cost (same layout, no runtime overhead
— `Copy` derives straight through), and a private field keeps raw values from
bypassing the conversion methods.

## Non-idiomatic

```rust,run
type Miles = u32;
type Kilometers = u32;

fn are_we_there_yet(distance_travelled: Miles) -> bool {
    distance_travelled >= 100
}

fn main() {
    let distance: Kilometers = 120;
    // Both aliases are u32; nothing forces a conversion.
    let arrived = are_we_there_yet(distance);
    // 120 km is about 74.5 miles, yet the probe reports itself past the mark.
    println!("120 km read as {distance} miles, arrived = {arrived}");
    assert!(arrived);
}
```

Worse: `type` creates only a synonym, so `Kilometers` *is* `u32` *is* `Miles` —
every value flows between the roles unchecked and the conversion step vanishes.
The failure is silent arithmetic, exactly the class of mixup (pound-seconds vs
newton-seconds) the API guidelines cite as having destroyed the Mars Climate
Orbiter. The wrapper pays a few lines of `impl`; the alias pays in wrong
results.

## Related

- [validate-newtypes-at-construction](validate-newtypes-at-construction.md) — the sister decision: once a wrapper
  exists, its constructor decides what values are legal
- [freeze-ownership-with-deref-only-newtype](freeze-ownership-with-deref-only-newtype.md) — the same tuple-struct wrapper
  pointed at a mutability contract instead of a meaning contract
- [reserve-deref-for-smart-pointers](reserve-deref-for-smart-pointers.md) — why the wrapper must *not* implement
  `Deref` to its inner value: coercion would re-open the confusion it closed

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://github.com/rust-lang/api-guidelines>

- patterns — src/patterns/behavioural/newtype.md: single-field tuple struct as
  opaque wrapper vs `type`; "wrapped and wrapper types are not type compatible …
  users will never 'confuse'" them; zero-cost claim; `Miles`/`Kilometres` as the
  units use-case; boilerplate disadvantage (pass-through method per exposed
  method, impl per trait)
- idiomatic-rust-book — ch05/newtypes/src/main.rs: `BitCount(u32)` and
  `ByteCount(u32)` with `to_bytes`/`to_bits` as the only conversion paths
- api-guidelines — src/type-safety.md §C-NEWTYPE: `Miles`/`Kilometers` newtypes
  and `are_we_there_yet(distance_travelled: Miles)` "cannot accidentally be
  called with a `Kilometers` value", citing the Mars Climate Orbiter;
  §C-CUSTOM-TYPE: arguments convey meaning through types, not `bool`
