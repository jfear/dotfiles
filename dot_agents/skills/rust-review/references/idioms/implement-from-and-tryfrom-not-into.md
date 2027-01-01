<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/implement-from-and-tryfrom-not-into.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Implement `From` and `TryFrom` — never `Into` — on the more specific type

> TL;DR: write `From` (infallible) or `TryFrom` (fallible) on whichever of the
> two types is more specific, and let the blanket impls (std's generic impls
> covering every matching type) hand out `Into` / `TryInto`; a hand-written
> `Into` impl is a landmine one `From` away from a conflicting-impl error
> (E0119).

## Use when / avoid when

Use when:

- You are wiring a conversion between two types: ask which one is *more
  specific* — carries an interpretation or invariant the other lacks — and put
  the impl there, the way `str` (not `&[u8]`) hosts `as_bytes` and `from_utf8`.
- The conversion always succeeds and the source type alone determines the
  meaning: `From` (std: `From<u16> for u32`, `From<Ipv6Addr> for IpAddr`).
- The conversion can fail: `TryFrom` with a real `Error` type (std:
  `TryFrom<u32> for u16`), and see [use-tryfrom-for-fallible-conversions](use-tryfrom-for-fallible-conversions.md) for
  the failure-side rule.
- The conversion hands back a cheap borrowed view of a value the caller still
  owns (`PathBuf` → `&Path`, `String` → `&str`): that is `AsRef` (`AsMut` for
  the mutable counterpart). C-CONV-TRAITS lists all four conversion traits
  "where it makes sense" but does not say when; std's docs supply the rule —
  `AsRef` is a "cheap reference-to-reference conversion" that "must not fail",
  and "if you need to do a costly conversion it is better to implement `From` …
  or write a custom function". Anything that allocates or can fail is
  `From`/`TryFrom`, never `AsRef`.

Avoid when:

- Tempted to write `impl Into<…>` or `impl TryInto<…>`: never — both have
  blanket impls keyed off `From`/`TryFrom`, so writing one by hand sits on the
  wrong side of that blanket: `From`-bounded code cannot see it, and the day a
  `From` appears it is a conflicting-implementation error.
- The source is a bag of bits or the conversion needs extra arguments or is
  `unsafe`: then it is a named constructor (`from_be`, `from_str_radix`,
  `Box::from_raw`), not `From` — `From` promises the source type alone pins the
  interpretation.
- The right home for the impl is a foreign type: orphan rules block it (neither
  the trait nor the target type is local to your crate) — propose it upstream or
  newtype the specific side ([use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md)).

## Idiomatic

```rust,run
// `Celsius` is more specific than `i32`: it adds the interpretation the bare
// number lacks, so the conversion lives on `Celsius`.
#[derive(Debug, PartialEq)]
struct Celsius(i32);

impl From<i32> for Celsius {
    fn from(value: i32) -> Self {
        Self(value)
    }
}

// The fallible sibling: `Even` holds an invariant `i32` cannot express.
#[derive(Debug, PartialEq)]
struct Even(i32);

#[derive(Debug, PartialEq)]
struct NotEven;

impl TryFrom<i32> for Even {
    type Error = NotEven;
    fn try_from(value: i32) -> Result<Self, Self::Error> {
        if value % 2 == 0 {
            Ok(Self(value))
        } else {
            Err(NotEven)
        }
    }
}

fn announce(temperature: impl Into<Celsius>) {
    println!("{:?}", temperature.into());
}

fn main() {
    // `Into<Celsius> for i32` was never written; the blanket impl provides it.
    assert_eq!(Celsius::from(100), Celsius(100));
    let warm: Celsius = 21.into();
    assert_eq!(warm, Celsius(21));
    announce(37);
    // Same story for the fallible pair: writing TryFrom buys TryInto.
    assert_eq!(Even::try_from(4), Ok(Even(4)));
    assert_eq!(Even::try_from(3), Err(NotEven));
    let four: Even = 4.try_into().unwrap();
    assert_eq!(four, Even(4));
}
```

## Non-idiomatic

```rust
#[derive(Debug, PartialEq)]
struct Celsius(i32);

// Legal, and exactly what C-CONV-TRAITS says never to do: `Into` is the
// wrong side of the blanket impl to write by hand.
impl Into<Celsius> for i32 {
    fn into(self) -> Celsius {
        Celsius(self)
    }
}

fn main() {
    let c: Celsius = 21.into();
    assert_eq!(c, Celsius(21));
    println!("{c:?}");
}
```

Worse: `Celsius::from(21)` does not exist. The nameable constructor is gone, and
every piece of generic code bounded on `From` — `?`-style error conversion,
`impl From<_>` plumbing in other crates — cannot see this conversion at all,
because it keyed itself to the wrong trait. It is also a landmine: `Into`
already has the blanket `impl<T, U: From<T>> Into<U> for T`, so the moment any
`impl From<i32> for Celsius` appears — added, say, to obey C-CONV-TRAITS — the
crate stops compiling with E0119 (conflicting implementations). And notice where
the impl sits: on `i32`, polluting a foreign type with one crate's domain
conversion, the exact opposite of C-CONV-SPECIFIC's rule that conversions "live
with the more specific of the involved types" so concrete types are not sprayed
"with endless conversion methods".

## Related

- [use-tryfrom-for-fallible-conversions](use-tryfrom-for-fallible-conversions.md) — the fallible half of this rule:
  when in doubt, `TryFrom` beats a `From` that asserts
- [derive-common-traits-on-data-types](derive-common-traits-on-data-types.md) — conversion traits belong to the same
  eager batch, for the same orphan-rule reason
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — the specific type that
  hosts the conversion is usually the newtype
- [validate-newtypes-at-construction](validate-newtypes-at-construction.md) — `TryFrom` is the validating
  constructor for a type whose invariant the source cannot carry
- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — the same `From` trait powers `?`:
  foreign errors convert by the impl you wrote for your error type

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines> ,
<https://doc.rust-lang.org/std/convert/trait.AsRef.html>

- api-guidelines — src/interoperability.md (C-CONV-TRAITS): implement
  `From`/`TryFrom`/`AsRef`/`AsMut` where it makes sense; `Into`/`TryInto`
  "should never be implemented" (blanket impls); std examples
  `From<u16> for u32` vs `TryFrom<u32> for u16`
- api-guidelines — src/predictability.md (C-CONV-SPECIFIC): conversions live on
  the most specific type; `str` hosts `as_bytes`/`from_utf8` rather than
  polluting `&[u8]`
- api-guidelines — src/predictability.md (C-CTOR): `From` is only appropriate
  when the source type suffices to determine the output's encoding; unsafe or
  extra-argument conversions take `from_` names
- std — convert::AsRef docs: "Used to do a cheap reference-to-reference
  conversion"; costly conversions should be `From` with type `&T` or a custom
  function; "Note: This trait must not fail"; canonical views `String` → `&str`,
  `PathBuf` → `&Path`
