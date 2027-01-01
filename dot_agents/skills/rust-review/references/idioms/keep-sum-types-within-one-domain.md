<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/keep-sum-types-within-one-domain.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Keep each enum within one domain family; split god-enums

> TL;DR: an enum's variants should be alternatives *within one domain* — when
> numbers, strings, and timestamps share one `Operand`-style type, invalid
> combinations become constructible and every `match` needs a wildcard.

## Use when / avoid when

Avoid when:

- One enum piles up variants from unrelated families — a calculator's `Operand`
  holding `NumericValue(f64)`, `StringValue(String)`, `RangeValue`,
  `InstantValue` — so `Add` on a text value is a value you can build and only a
  runtime check can reject.
- Every `match` on the type ends in `_ => Err(...)` not as future-proofing but
  because half the variant pairs are meaningless for the operation at hand.
- The same union doubles as another role — the source's `evaluate_expression`
  returns `Result<Operand, Operand>`, so even failures are reported in the
  god-type.

Use instead:

- One enum per domain family, whose operations consume and return only that
  family's values — arithmetic computes on `f64`, text on `String`.
- When callers need a single entry point, keep a thin dispatcher enum whose
  variants each hold a *domain enum* (the source's
  `Operator::Arithmetic(ArithmeticOperator)` layer is right); the mistake is one
  of its lower enums sharing the cross-domain `Operand`.

## Idiomatic

```rust,run
#[derive(Debug, PartialEq)]
enum Arithmetic {
    Add { lhs: f64, rhs: f64 },
    Sub { lhs: f64, rhs: f64 },
}

impl Arithmetic {
    fn apply(self) -> f64 {
        match self {
            Self::Add { lhs, rhs } => lhs + rhs,
            Self::Sub { lhs, rhs } => lhs - rhs,
        }
    }
}

#[derive(Debug, PartialEq)]
enum TextOp {
    Concat { lhs: String, rhs: String },
    Upper { operand: String },
}

impl TextOp {
    fn apply(self) -> String {
        match self {
            Self::Concat { lhs, rhs } => format!("{lhs}{rhs}"),
            Self::Upper { operand } => operand.to_uppercase(),
        }
    }
}

fn main() {
    let total = Arithmetic::Add { lhs: 2.5, rhs: 4.0 }.apply();
    let diff = Arithmetic::Sub { lhs: total, rhs: 0.5 }.apply();
    let label = TextOp::Concat {
        lhs: "sum".to_string(),
        rhs: "=6.5".to_string(),
    }
    .apply();
    let shout = TextOp::Upper {
        operand: "typed".to_string(),
    }
    .apply();
    assert_eq!(total, 6.5);
    assert_eq!(diff, 6.0);
    assert_eq!(label, "sum=6.5");
    assert_eq!(shout, "TYPED");
    println!("each enum answers only its own domain: {total} / {label} {shout}");
}
```

Each `apply` is total: its `match` needs no wildcard because every variant of
its own enum is a case the operation actually implements, and there are no
foreign variants to defend against. `Add` over strings is not a runtime error to
handle — it is a value that cannot be written. Adding a date family later means
a third enum; none of the existing matches changes. Exhaustiveness checking (the
compiler confirming every variant is matched) only pays once an enum means one
thing — which the source's own per-domain
`ArithmeticOperator`/`TextOperator`/`DateOperator` split attempts, then
undercuts by giving those enums fields of the shared `Operand`.

## Non-idiomatic

```rust,run
use std::ops::Range;
use std::time::Instant;

#[derive(Debug)]
enum Operand {
    NumericValue(f64),
    StringValue(String),
    RangeValue(Range<usize>),
    InstantValue(Instant),
}

fn add(lhs: Operand, rhs: Operand) -> Result<Operand, String> {
    match (lhs, rhs) {
        (Operand::NumericValue(a), Operand::NumericValue(b)) => {
            Ok(Operand::NumericValue(a + b))
        }
        _ => Err("addition is not defined for these operands".to_string()),
    }
}

fn upper(operand: Operand) -> Result<Operand, String> {
    match operand {
        Operand::StringValue(s) => Ok(Operand::StringValue(s.to_uppercase())),
        _ => Err("upper() is not defined for this operand".to_string()),
    }
}

fn main() {
    let ok = add(
        Operand::NumericValue(2.5),
        Operand::NumericValue(4.0),
    );
    assert!(matches!(ok, Ok(Operand::NumericValue(v)) if v == 6.5));
    let mixed = add(
        Operand::NumericValue(2.5),
        Operand::StringValue("four".to_string()),
    );
    let nonsense = upper(Operand::RangeValue(0..2));
    assert!(mixed.is_err() && nonsense.is_err());
    println!("runtime now adjudicates what types could have settled: {mixed:?} | {nonsense:?}");
}
```

Worse (this is the source's `Operand` almost verbatim, minus its unfinished
`DurartionValue` variant): the union admits every domain, so legality is no
longer a type question. Each operation grows a `_` arm whose only job is to
announce at runtime that `2.5 + "four"` was constructible in the first place;
new variants silently route into those wildcards instead of lighting up
non-exhaustive matches; and arithmetic-only code that consumes an `Operand` must
still `match` on instants and ranges it will never see. One error type per
domain and per-domain value types make the whole defensive layer unnecessary.

## Related

- [match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md) — the payoff this rule protects:
  exhaustiveness only means something once an enum spans one domain
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — the same boundary-drawing
  instinct for single values instead of alternatives
- [avoid-stringly-typed-errors](avoid-stringly-typed-errors.md) — the source's `Result<Operand, Operand>` is
  the same erasure pointed at the error channel

## Sources

Upstream:
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- Design-Patterns-and-Best-Practices-in-Rust — ch2/worse_calculator/src/main.rs:
  the `Operand` enum mixing `NumericValue(f64)`, `StringValue(String)`,
  `RangeValue(Range<usize>)`, `InstantValue(Instant)` (plus a stray
  `DurartionValue`); every domain operator (`ArithmeticOperator`,
  `TextOperator`, `DateOperator`) nonetheless stores
  `lhs: Operand, rhs: Operand`, and `evaluate_expression` returns
  `Result<Operand, Operand>`
