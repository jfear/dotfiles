<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/early-returns.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Return early from guard clauses; `return Err(err)`, never `Err(err)?`

> TL;DR: bail out of a function with an early `return` as soon as a case is
> decided; to throw a freshly built error use `return Err(err)` — `Err(err)?`
> looks like propagation but leaves the compiler blind.

## Use when / avoid when

Use when:

- A precondition fails at the top of a function — reject it there with
  `return None` / `return Err(...)`, and keep the happy path at one indentation
  level.
- You construct an error yourself and want out: that is a throw, and throws are
  `return`.
- The happy path computes its value on the last line — end with the plain tail
  expression (`Ok(value)`), not `return Ok(value)`; `return` is for leaving
  early, the tail is for arriving.

Avoid when:

- The call site can decide: pushing the check into the caller (the caller knows
  the precondition) beats a guard the callee performs — don't hide control flow
  inside a function that only you call.
- The value genuinely came from a fallible call — that is what `?` is for; this
  rule is about errors you built two lines above.

## Idiomatic

```rust
#[derive(Debug)]
enum ShippingError {
    Empty,
    TooHeavy { weight: u32, limit: u32 },
}

impl std::fmt::Display for ShippingError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Empty => write!(f, "cannot ship an empty order"),
            Self::TooHeavy { weight, limit } => {
                write!(f, "cannot ship {weight} kg over the {limit} kg limit")
            }
        }
    }
}

fn ship_cost(items: &[u32], limit_kg: u32) -> Result<u32, ShippingError> {
    if items.is_empty() {
        return Err(ShippingError::Empty);
    }
    let weight = items.iter().sum::<u32>();
    if weight > limit_kg {
        return Err(ShippingError::TooHeavy { weight, limit: limit_kg });
    }
    Ok(weight * 100)
}

fn main() {
    assert!(matches!(ship_cost(&[1, 2], 10), Ok(300)));
    assert!(matches!(ship_cost(&[], 10), Err(ShippingError::Empty)));
    assert!(matches!(
        ship_cost(&[8, 5], 10),
        Err(ShippingError::TooHeavy { weight: 13, limit: 10 })
    ));
    println!("guards bail early, happy path ends in a tail expression");
}
```

## Non-idiomatic

```rust
#[derive(Debug)]
enum ShippingError {
    Empty,
    TooHeavy { weight: u32, limit: u32 },
}

impl std::fmt::Display for ShippingError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Empty => write!(f, "cannot ship an empty order"),
            Self::TooHeavy { weight, limit } => {
                write!(f, "cannot ship {weight} kg over the {limit} kg limit")
            }
        }
    }
}

fn ship_cost(items: &[u32], limit_kg: u32) -> Result<u32, ShippingError> {
    if items.is_empty() {
        Err(ShippingError::Empty)?;
    }
    let weight = items.iter().sum::<u32>();
    if weight > limit_kg {
        Err(ShippingError::TooHeavy { weight, limit: limit_kg })?;
    }
    Ok(weight * 100)
}

fn main() {
    assert!(matches!(ship_cost(&[1, 2], 10), Ok(300)));
    assert!(matches!(ship_cost(&[], 10), Err(ShippingError::Empty)));
    assert!(matches!(
        ship_cost(&[8, 5], 10),
        Err(ShippingError::TooHeavy { weight: 13, limit: 10 })
    ));
    println!("behaviour survives, but the compiler stopped watching the throw site");
}
```

Worse: it behaves identically, but lies about intent — `?` announces "a fallible
call, propagate whatever comes", and here the only thing on the right of `?` is
an error built one line above. It also costs you the compiler: `return` has type
`!` (the never type), so code after a guard is flagged as dead; `Err(err)?`
evaluates to an unconstrained generic `T` (it settles to `()` by fallback),
looks like ordinary control flow, and nothing downstream is checked. The
mirror-image mistake is nesting: `if cond { work } else { return Err(...) }`
stacks the happy path inside conditions — "reduce cognitive stack usage" is the
whole point of the guard clause.

## Related

- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — `?` is for errors a call produced;
  this note is about errors you produced
- [return-ok-unit-explicitly](return-ok-unit-explicitly.md) — what the happy path ends with once the guards
  have returned
- [error-message-style](error-message-style.md) — lowercase, verb-first wording for the errors the
  guards throw

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer>

- rust-analyzer — docs/book/src/contributing/style.md: "Early Returns" — "Do use
  early returns" (rationale: reduce cognitive stack usage), and "Use
  `return Err(err)` to throw an error" (rationale: `return` has type `!`, which
  allows the compiler to flag dead code; `Err(...)?` is of unconstrained generic
  type `T`)
- rust-analyzer — docs/book/src/contributing/style.md: "Control Flow" — do not
  hide control flow inside functions, push it to the caller (the avoid-when
  boundary above)
