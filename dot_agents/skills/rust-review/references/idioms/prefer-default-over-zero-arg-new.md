<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/prefer-default-over-zero-arg-new.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Prefer `Default` over a zero-arg `new()` when a sensible empty value exists

> TL;DR: an empty value deserves the trait, not a bespoke name — derive
> `Default` where you can and hand-write it where you cannot, instead of
> `fn new() -> T` that no generic code can call; the opposing camp keeps `new()`
> because callers expect it ([provide-new-associated-constructors](provide-new-associated-constructors.md)).

## Use when / avoid when

Use `Default` when:

- A constructor would take no arguments and the empty value is honest: every
  field is already `Default`, so rust-analyzer's GOOD example is literally
  `#[derive(Default)] struct Foo { bar: Option<Bar> }` where the BAD one is
  `impl Foo { fn new() -> Foo { Foo { bar: None } } }`.
- The empty value is real but `derive` cannot produce it (a non-zero starting
  capacity, a tuned size): rust-analyzer's guide says "Prefer `Default` even if
  it has to be implemented manually."
- You maintain a family of such types and want one construction vocabulary — the
  guide's rationale is "less typing in the common case, uniformity".

Avoid `Default` when:

- The type has no sensible empty value: "Avoid using 'dummy' states to implement
  a `Default`. If a type doesn't have a sensible default, empty value, don't
  hide it. Let the caller explicitly decide what the right initial state is."
  Make the constructor take arguments.
- The struct is a `Config` passed into a function — rust-analyzer's own
  companion rule: "Do not implement `Default` for the `Config` struct, the
  caller has more context to determine better defaults"
  ([config-struct-over-many-params](config-struct-over-many-params.md)).
- Zero-arg `new` carries established expectations: the same guide rules "Use
  `Vec::new` rather than `vec![]`", and the Community Patterns book argues users
  expect `new` to exist "even if it is functionally identical to default"
  ([provide-new-associated-constructors](provide-new-associated-constructors.md)).

## Idiomatic

```rust
// The common case: all fields default, so one attribute is the constructor.
#[derive(Default)]
struct Index {
    entries: Vec<String>,
    dirty: bool,
}

// The manual case: an honest empty value derive cannot spell.
struct Pool {
    capacity: usize,
}

impl Default for Pool {
    fn default() -> Self {
        Self { capacity: 64 }
    }
}

fn main() {
    let mut index = Index::default();
    index.entries.push("alpha".to_string());
    assert_eq!(index.entries.len(), 1);
    assert!(!index.dirty);
    assert_eq!(Pool::default().capacity, 64);
}
```

## Non-idiomatic

```rust
struct Pool {
    capacity: usize,
}

impl Pool {
    // The empty value exists, but its name lives outside the trait system:
    // a zero-arg `new` no generic code can ask for.
    fn new() -> Pool {
        Pool { capacity: 64 }
    }
}

fn main() {
    let pool = Pool::new();
    assert_eq!(pool.capacity, 64);
}
```

Worse: the empty value is spelled by a name only this one type answers to. For
the all-fields-default shape, `#[derive(Default)]` is one attribute and the
hand-written `fn new()` is a small maintenance contract — it must keep agreeing
with every other "give me an empty one" in the codebase, while `Default` gives
that concept a single, callable-by-trait spelling across the whole type family
("less typing in the common case, uniformity"). The trait is also the key that
opens generic contexts: even the patterns book, of the other camp here, grants
the hint that with `Default` "your type can now be used where a `Default`
implementation is required, most prominently, any of the `*or_default` functions
in the standard library" — the full composition payoff (`..Default::default()`,
`unwrap_or_default`, defaulting containers) is the subject of
[implement-default-for-composeable-types](implement-default-for-composeable-types.md), and a bare `fn new()` is invisible
to all of it. Note what this note is *not* claiming: rust-analyzer itself argues
only typing and uniformity, and its own section keeps `Vec::new`.

The other camp, fairly stated: the Community Patterns book's constructor note
says "it is common and expected for types to implement both `Default` and an
empty `new` constructor. `new` is the constructor convention in Rust, and users
expect it to exist, so if it is reasonable for the basic constructor to take no
arguments, then it should, even if it is functionally identical to default"
([provide-new-associated-constructors](provide-new-associated-constructors.md)). Its stake is caller muscle memory:
`Type::new()` should exist whether or not it duplicates `default()`.
rust-analyzer answers the same concern inside its own guide — it forbids
dummy-state defaults (so `Default` never lies about emptiness) and exempts
`Vec::new` (so the rule never churns established names). The disagreement is
only about the redundant zero-arg spelling on types you control; a crate that
wants both camps satisfied implements both and keeps their behaviour identical,
the mediation recorded at [provide-new-associated-constructors](provide-new-associated-constructors.md).

## Related

- [provide-new-associated-constructors](provide-new-associated-constructors.md) — the other side of the same dispute,
  and the api-guidelines mediation ("both, same behaviour")
- [implement-default-for-composeable-types](implement-default-for-composeable-types.md) — what choosing the trait buys:
  `..Default::default()` and `*_or_default` composition
- [config-struct-over-many-params](config-struct-over-many-params.md) — the guide's own no-`Default` carve-out: a
  config's defaults are the caller's policy
- [derive-common-traits-on-data-types](derive-common-traits-on-data-types.md) — `Default` in the eager derive batch,
  on the no-orphans argument
- [construct-empty-vec-with-new](construct-empty-vec-with-new.md) — the zero-arg `new` the same guide keeps

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer> ,
<https://github.com/rust-unofficial/patterns>

- rust-analyzer — docs/book/src/contributing/style.md, "Constructors": "Prefer
  `Default` to zero-argument `new` function" — GOOD
  `#[derive(Default)] struct Foo { bar: Option<Bar> }` vs BAD
  `impl Foo { fn new() -> Foo { Foo { bar: None } } }`; "Prefer `Default` even
  if it has to be implemented manually"; rationale "less typing in the common
  case, uniformity"; "Avoid using 'dummy' states to implement a `Default`… Let
  the caller explicitly decide what the right initial state is"; same section:
  "Use `Vec::new` rather than `vec![]`"
- rust-analyzer — docs/book/src/contributing/style.md, "Functions with many
  parameters": "Do not implement `Default` for the `Config` struct, the caller
  has more context to determine better defaults"
- patterns — src/idioms/ctor.md (counter-position, with one shared hint): both
  `Default` and an empty `new` are "common and expected"; "`new` is the
  constructor convention in Rust, and users expect it to exist, so if it is
  reasonable for the basic constructor to take no arguments, then it should,
  even if it is functionally identical to default"; the shared hint — with
  `Default` implemented, "your type can now be used where a `Default`
  implementation is required, most prominently, any of the `*or_default`
  functions in the standard library"
