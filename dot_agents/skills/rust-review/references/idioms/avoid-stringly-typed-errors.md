<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/avoid-stringly-typed-errors.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Do not use `String` or `()` as your error type; define a domain error enum

> TL;DR: each failure mode gets a variant of your own enum — a `String` error
> forces callers to match on text forever, and `()` carries nothing at all.

## Use when / avoid when

Avoid when:

- You type `Result<T, String>` or `Result<T, ()>`, even as scaffolding meant to
  be "firmed up later" — the book's `bad_calculator` skeleton is exactly this
  `Result<String, String>`.
- You catch a foreign error only to `Err(format!("cannot parse {token}"))`, or
  signal a bare condition with `Err(())` — downstream, that failure is now
  indistinguishable from every other failure of the same function.
- A caller starts deciding control flow with `err.contains("zero")` or string
  equality on an error message.

Use instead:

- A fallible function whose failure modes are enumerable, however few: one
  domain error enum, one variant per failure, payloads as typed as the cause.
- A genuinely unclassifiable failure inside that enum: a variant holding a
  message field — the enum still names the kind of failure even when the detail
  is text.

## Idiomatic

```rust
use std::fmt;

#[derive(Debug)]
enum CalcError {
    NotDivision,
    DivisionByZero,
    InvalidNumber(std::num::ParseFloatError),
}

impl fmt::Display for CalcError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::NotDivision => write!(f, "expected `<number>/<number>`"),
            Self::DivisionByZero => write!(f, "cannot divide by zero"),
            Self::InvalidNumber(err) => write!(f, "cannot parse number: {err}"),
        }
    }
}

impl std::error::Error for CalcError {}

impl From<std::num::ParseFloatError> for CalcError {
    fn from(err: std::num::ParseFloatError) -> Self {
        Self::InvalidNumber(err)
    }
}

fn divide(expression: &str) -> Result<f64, CalcError> {
    let (lhs, rhs) = expression.split_once('/').ok_or(CalcError::NotDivision)?;
    let lhs = lhs.trim().parse::<f64>()?;
    let rhs = rhs.trim().parse::<f64>()?;
    if rhs == 0.0 {
        return Err(CalcError::DivisionByZero);
    }
    Ok(lhs / rhs)
}

fn main() {
    assert_eq!(divide("7/2").expect("valid division"), 3.5);
    assert!(matches!(divide("7/0"), Err(CalcError::DivisionByZero)));
    assert!(matches!(divide("x/2"), Err(CalcError::InvalidNumber(_))));
    assert!(matches!(divide("7"), Err(CalcError::NotDivision)));
    println!("each failure is its own variant");
}
```

## Non-idiomatic

```rust
fn divide(expression: &str) -> Result<f64, String> {
    let (lhs, rhs) = match expression.split_once('/') {
        Some(pair) => pair,
        None => return Err(String::from("expected <number>/<number>")),
    };
    let lhs: f64 = lhs
        .trim()
        .parse()
        .map_err(|err| format!("cannot parse number: {err}"))?;
    let rhs: f64 = rhs
        .trim()
        .parse()
        .map_err(|err| format!("cannot parse number: {err}"))?;
    if rhs == 0.0 {
        return Err(String::from("cannot divide by zero"));
    }
    Ok(lhs / rhs)
}

fn set_precision(digits: u32) -> Result<(), ()> {
    if digits > 6 {
        return Err(());
    }
    Ok(())
}

fn main() {
    let err = divide("7/0").err().expect("division by zero fails");
    assert_eq!(err, "cannot divide by zero");
    assert!(err.contains("zero"));
    let opaque = set_precision(9).err().expect("digits > 6 rejected");
    println!("the () error prints as: {opaque:?}");
}
```

Worse in three ways. The message is now the API: a caller that wants to retry
only on division by zero compares strings, so every rewording is a semantic
break. `?` stops cooperating — there is no meaningful
`impl From<ParseFloatError> for String`, so each boundary needs a hand-written
`map_err(format!)`, and no downstream crate can sensibly implement `From` for
your error either; that last argument is the API guidelines' stated case against
`()`, and `String` inherits it (plus `()` gets neither `Error` nor `Display` at
all). And `Err(())` says nothing: a failed `unwrap()` prints the literal `()`,
leaving the user to write the error message for you.

## Related

- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — `?` converts through `impl From`,
  which a domain enum gets and `String`/`()` never meaningfully can
- [domain-error-enum-per-crate](domain-error-enum-per-crate.md) — where the fix enum belongs: one per crate,
  not one per module
- [error-types-implement-error-send-sync](error-types-implement-error-send-sync.md) — what the enum must implement to be
  a well-behaved error
- [error-source-field](error-source-field.md) — the `ParseFloatError` payload is a cause worth
  keeping typed instead of flattened into text
- [error-message-style](error-message-style.md) — how a variant's `Display` text should read once the
  failure is a variant

## Sources

Upstream:
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>
, <https://github.com/rust-lang/api-guidelines>

- Design-Patterns-and-Best-Practices-in-Rust — ch1/bad_calculator/src/main.rs:
  the calculator skeleton types every failure as `Result<String, String>`, so
  `main`'s error arm can only print the bare string
- api-guidelines — src/interoperability.md (C-GOOD-ERR): "Never use `()` as an
  error type" — `()` implements neither `Error` nor `Display`, has an unhelpful
  `Debug`, and no downstream `From<()>` would be meaningful; the fix is a
  meaningful type (unit struct `DoError` at minimum) with `Display` and `Error`
  impls
