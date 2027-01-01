<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/provide-new-associated-constructors.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Provide `new()` and named associated functions as constructors, enum variants included

> TL;DR: construction is a static inherent method on the type (an associated
> function, no `self`) — primary `new`, conversion `from_`, secondary `_with_`,
> per-variant factories on enums — so `Type::` and the type's rustdoc page list
> every way to build one; the zero-arg case is contested territory
> ([prefer-default-over-zero-arg-new](prefer-default-over-zero-arg-new.md)).

## Use when / avoid when

Use an associated constructor when:

- The type has private fields or an invariant and callers need a way in:
  `Second::new(42)` names the type at the call site, and combined with fully
  importing the type it gives "informative but concise construction" —
  `use example::Example; let ex = Example::new();`.
- There are several construction paths: the primary one is `new`; secondary
  constructors are suffixed `_with_foo` (api-guidelines' example
  `Mmap::open_with_offset`; the Design-Patterns-and-Best-Practices-in-Rust
  calculator's `Number::with_format`).
- You convert from another type and a `From` impl does not fit: the constructor
  takes extra arguments (`u64::from_str_radix`), is unsafe (`Box::from_raw`), or
  the source is a bag of bits whose meaning only the name identifies
  (`String::from_utf8`) — all three take the `from_` prefix.
- The type is an enum: name each variant as a factory function
  (`Token::number(value)`, `Token::variable(name: impl Into<String>)`) so call
  sites never assemble payloads by hand.

Avoid `new` when:

- The zero-argument case with a sensible empty value: rust-analyzer's camp wants
  `#[derive(Default)]` instead of `fn new() -> Foo`, "less typing in the common
  case, uniformity" ([prefer-default-over-zero-arg-new](prefer-default-over-zero-arg-new.md)).
- The type is an I/O resource and the domain already names creation:
  `File::open`, `TcpStream::connect`, `UdpSocket::bind` — names chosen "as
  appropriate for the domain", not `new`.
- A multiplicity of construction options has piled up: api-guidelines' C-CTOR
  sends you to the builder pattern ([use-builder-for-complex-construction](use-builder-for-complex-construction.md)).

## Idiomatic

```rust
/// A duration in whole seconds.
struct Second {
    value: u64,
}

impl Second {
    // Primary constructor: an associated function — no `self`.
    fn new(value: u64) -> Self {
        Self { value }
    }

    // Conversion constructor: `from_` prefix, because a bare `u64` is a bag
    // of numbers whose unit the name must identify — `From<u64>` could not.
    fn from_minutes(minutes: u64) -> Self {
        Self { value: minutes * 60 }
    }

    fn value(&self) -> u64 {
        self.value
    }
}

// The same convention on an enum: one factory function per variant, so the
// payload shuffling lives with the type, not at every call site.
enum Token {
    Number(u32),
    Name(String),
}

impl Token {
    fn number(value: u32) -> Self {
        Self::Number(value)
    }

    fn name(text: impl Into<String>) -> Self {
        Self::Name(text.into())
    }

    fn describe(&self) -> String {
        match self {
            Self::Number(v) => format!("number {v}"),
            Self::Name(n) => n.clone(),
        }
    }
}

fn main() {
    let s = Second::new(42);
    assert_eq!(s.value(), 42);
    assert_eq!(Second::from_minutes(2).value(), 120);
    assert_eq!(Token::number(7).describe(), "number 7");
    assert_eq!(Token::name("alpha").describe(), "alpha");
}
```

## Non-idiomatic

```rust
struct Second {
    value: u64,
}

// Legal, but the "constructors" are loose functions; C-CTOR wants static
// inherent methods on the type they construct.
fn new_second(value: u64) -> Second {
    Second { value }
}

fn second_from_minutes(minutes: u64) -> Second {
    Second { value: minutes * 60 }
}

fn main() {
    let s = new_second(42);
    let m = second_from_minutes(2);
    assert_eq!(s.value + m.value, 162);
}
```

Worse: same behaviour, lost convention. Importing `Second` gives the type but no
way to build one — each loose constructor must be imported or qualified on its
own, so `use example::Example; Example::new()` becomes
`use example::{new_second, second_from_minutes, Second};`. The rustdoc page of
`Second` no longer answers "how do I make one", the same discoverability
api-guidelines' C-METHOD sells ([prefer-methods-over-free-functions](prefer-methods-over-free-functions.md)). And the
names drift by hand: this file says `second_from_minutes`; the next says
`make_second` or `build_second`, where C-CTOR's spellings — `new` for the
primary path, `from_` for conversions, `_with_foo` for secondaries — exist
precisely to stop that drift. On enums the cost repeats: without `Token::number`
every call site constructs `Token::Number(..)` itself and learns the payload
shape.

The other camp, fairly stated: rust-analyzer opposes the *zero-argument* case
specifically — "Prefer `Default` to zero-argument `new` function… less typing in
the common case, uniformity" — and the patterns book answers that `new` is "the
constructor convention in Rust, and users expect it to exist, so if it is
reasonable for the basic constructor to take no arguments, then it should, even
if it is functionally identical to default"
([prefer-default-over-zero-arg-new](prefer-default-over-zero-arg-new.md)). api-guidelines mediates in the middle:
"It is common and expected for types to implement both `Default` and a `new`
constructor. For types that have both, they should have the same behavior." The
dispute is confined to one shape — the argument-less primary constructor; for
constructors that take arguments, or types where a "default" would be a dummy
state, both camps keep `new`. Note also rust-analyzer's own carve-out in the
same section, "Use `Vec::new` rather than `vec![]`": even the Default camp
retains zero-arg `new` where the ecosystem has standardised on it.

## Related

- [prefer-default-over-zero-arg-new](prefer-default-over-zero-arg-new.md) — the other side of the same dispute:
  when a sensible empty value exists, rust-analyzer wants only `Default`
- [use-builder-for-complex-construction](use-builder-for-complex-construction.md) — C-CTOR's own exit ramp once
  `_with_foo` secondaries multiply
- [implement-from-and-tryfrom-not-into](implement-from-and-tryfrom-not-into.md) — the `From` trait these `from_`
  constructors defer to when the source type alone fixes the meaning
- [hide-builder-constructor-behind-type-builder](hide-builder-constructor-behind-type-builder.md) — the case where the type's
  visible constructor is `builder()`, not the builder's `new`
- [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) — when *which* product to
  build is runtime data, the constructor becomes a plain function again
- [construct-empty-vec-with-new](construct-empty-vec-with-new.md) — zero-arg `new` that survives the dispute:
  `Vec::new` over `vec![]`

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/rust-lang/api-guidelines> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>
, <https://github.com/rust-lang/rust-analyzer>

- patterns — src/idioms/ctor.md: Rust has no language constructors, the
  convention is the associated function `new` ("no `self`"); "it is common and
  expected for types to implement both `Default` and an empty `new` constructor…
  users expect it to exist… even if it is functionally identical to default"
- design-patterns-rust — creational/static-creation-method/README.md:
  constructors are "thrown away" for the static creation method — an associated
  function returning a new instance; `default()` for no-parameter construction,
  handwritten `new(width, length)` for parameterised
- api-guidelines — src/predictability.md (C-CTOR): constructors are static,
  inherent methods; `new` is the primary instantiation; domain names for
  resource types (`File::open`, `TcpStream::connect`); secondary constructors
  suffixed `_with_foo` (`Mmap::open_with_offset`) with the builder as the exit
  for a multiplicity of options; `from_` conversion constructors and their three
  distinctions from `From` (unsafe allowed, extra arguments, bag-of-bits
  source); both `Default` and `new` expected, same behaviour, either may
  delegate to the other
- Design-Patterns-and-Best-Practices-in-Rust —
  ch5/correct-calculator/src/token.rs: enum factory methods `Token::number`,
  `Token::scientific_number`, `Token::operator`,
  `Token::variable(impl Into<String>)`, plus `Number::new`/`Number::with_format`
  as primary and secondary constructors
- rust-analyzer — docs/book/src/contributing/style.md, "Constructors"
  (counter-position): "Prefer `Default` to zero-argument `new` function",
  rationale "less typing in the common case, uniformity"; same section keeps
  "Use `Vec::new` rather than `vec![]`"
