<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/replace-bool-params-with-named-types.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Replace `bool`/`Option` parameters with deliberately-named enums or structs

> TL;DR: a `bool` parameter says "one of two unnamed things" — give the choice
> its own type so every call site names the alternative it picked.

## Use when / avoid when

Use when:

- You are writing a `fn` whose parameter selects between two (or more) modes and
  the parameter name is the only place the meaning lives: `new(true, false)`
  tells the reader nothing, `new(Small, Round)` tells them everything
  (api-guidelines C-CUSTOM-TYPE).
- The alternatives might grow past two: an `ExtraLarge` variant slots into an
  enum with no signature change, while a `bool` is permanently binary and every
  new mode becomes a new positional parameter.
- An `Option<T>` parameter is being used as a two-state switch rather than as "a
  value that may be absent" — the `None` really encodes "do it the other way",
  which an enum would name.

Avoid when:

- The caller genuinely composes *several* independent flags and any subset is
  meaningful — that is a flag set; see [model-flag-sets-with-bitflags](model-flag-sets-with-bitflags.md) rather
  than one enum per flag.
- The function is a private helper and *every* call site already passes a
  literal — then the parameter models nothing; split the function in two
  ([split-function-called-with-literal-bool](split-function-called-with-literal-bool.md)).
- The many parameters are mostly optional configuration churned together — pack
  them into a `Config` struct ([config-struct-over-many-params](config-struct-over-many-params.md)).

## Idiomatic

```rust
#[derive(Debug, PartialEq)]
enum Size {
    Small,
    Large,
}

#[derive(Debug, PartialEq)]
enum Shape {
    Round,
    Square,
}

#[derive(Debug)]
struct Widget {
    size: Size,
    shape: Shape,
}

impl Widget {
    // The api-guidelines shape: Widget::new(Small, Round).
    fn new(size: Size, shape: Shape) -> Widget {
        Widget { size, shape }
    }
}

fn main() {
    let small_round = Widget::new(Size::Small, Shape::Round);
    let large_square = Widget::new(Size::Large, Shape::Square);
    assert_eq!(small_round.size, Size::Small);
    assert_eq!(small_round.shape, Shape::Round);
    assert_eq!(large_square.size, Size::Large);
    // Expanding the option set later — a new variant, no signature change.
    println!("{small_round:?} / {large_square:?}");
}
```

## Non-idiomatic

```rust
#[derive(Debug)]
struct Widget {
    small: bool,
    round: bool,
}

impl Widget {
    // The same API with its meaning moved into the parameter names.
    fn new(small: bool, round: bool) -> Widget {
        Widget { small, round }
    }
}

fn main() {
    let w = Widget::new(true, false);
    // Legal, silent, and wrong-or-right by argument-order convention alone:
    let transposed = Widget::new(false, true);
    assert!(w.small && !w.round);
    assert!(!transposed.small && transposed.round);
    println!("{w:?} vs {transposed:?}");
}
```

Worse: the call site is a sequence of polarity-free literals.
`Widget::new(true, false)` requires looking the argument names up to know *what*
is small and *what* is round, and transposing the two compiles and silently
swaps the widget's shape — the type system cannot help because `bool` has "many
possible interpretations" (api-guidelines' phrase). A `bool` also caps the
option set at two: the day a third size appears, the signature itself must
change. A deliberate type — "whether enum, struct, or tuple" — carries the
interpretation and the invariants in the name, and a wrong-typed argument
becomes a compile error. For a single distinguishing value with no variants, the
same instinct is the newtype
([use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md)); the enum version is what a
*choice between alternatives* looks like, and matching on it stays exhaustive
([match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md)).

## Related

- [split-function-called-with-literal-bool](split-function-called-with-literal-bool.md) — the rival remedy when *no*
  caller ever varies the flag: delete the parameter, don't retype it
- [config-struct-over-many-params](config-struct-over-many-params.md) — when the parameters are many optional
  knobs rather than one choice, their names come back via struct-literal fields
- [model-flag-sets-with-bitflags](model-flag-sets-with-bitflags.md) — an enum requests exactly one choice; an
  any-subset input is a bitflags problem, not an enum problem
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — the one-alternative case:
  wrap the underlying type and rename it
- [model-optional-arguments-with-builders-or-options](model-optional-arguments-with-builders-or-options.md) — the same
  name-the-argument instinct for optional arguments generally
- [express-preconditions-in-signature](express-preconditions-in-signature.md) — the general principle: what the type
  permits, the code never has to check

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- api-guidelines — src/type-safety.md, C-CUSTOM-TYPE: "Arguments convey meaning
  through types, not `bool` or `Option`" — `Widget::new(Small, Round)` preferred
  over `Widget::new(true, false)`; core types have many possible
  interpretations; a deliberate type (enum, struct, or tuple) conveys
  interpretation and invariants and makes expanding options (an `ExtraLarge`
  variant) easy; cross-references C-NEWTYPE as the no-cost wrapper
