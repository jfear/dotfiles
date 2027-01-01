<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/show-mutation-in-self-receiver.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Encode state change in the receiver: `&mut self` changes, `&self` does not

> TL;DR: a method that changes state takes `&mut self`; hiding mutation behind
> `&self` and interior mutability (mutation through a shared reference) turns
> the receiver — the caller's only machine-checked signal — into a lie.

## Use when / avoid when

Use when:

- Designing a method API over a stateful struct: every state-changing operation
  gets `&mut self`, every read gets `&self`, so the signature says what the docs
  would and the compiler backs it up.
- Callers need long-lived read access to the state: with plain fields, a
  read-only view (`&[T]`, or a `HistoryView<'a>` struct wrapping the slice) is
  implementable behind `&self`.

Avoid when:

- You reach for `RefCell` so methods can mutate behind `&self` and avoid
  threading `mut` through the call chain — that is the ownership-avoidance shape
  of this anti-pattern; plumb `&mut` instead.
- The mutation is genuine interior state — a memo cache, instrumentation — where
  the type's *logical* value does not change; there `&self` plus interior
  mutability is the honest receiver, not the lie.

## Idiomatic

```rust,run
struct CalculationResult {
    expression: String,
    result: f64,
}

struct Calculator {
    history: Vec<CalculationResult>,
}

impl Calculator {
    fn new() -> Self {
        Self {
            history: Vec::new(),
        }
    }

    fn view_history(&self) -> &[CalculationResult] {
        &self.history
    }

    fn get_last_result(&self) -> Option<f64> {
        self.history.last().map(|r| r.result)
    }

    fn evaluate(&mut self, expression: &str) -> Result<f64, String> {
        let result = match expression.trim() {
            "1+1" => 2.0,
            "2+2" => 4.0,
            _ => return Err(String::from("Unknown expression")),
        };
        self.history.push(CalculationResult {
            expression: expression.to_string(),
            result,
        });
        Ok(result)
    }
}

fn main() {
    let mut calc = Calculator::new();
    assert_eq!(calc.evaluate("1+1"), Ok(2.0));
    assert_eq!(calc.evaluate("2+2"), Ok(4.0));
    assert_eq!(calc.view_history()[0].expression, "1+1");
    assert_eq!(calc.get_last_result(), Some(4.0));
    println!("reads are &self, writes are &mut self: {} entries",
        calc.view_history().len());
}
```

The book's "better approach": `evaluate` and `add_to_history` take `&mut self`
because they push history; `view_history` and `get_last_result` take `&self`
because they don't. Because the field is a plain `Vec`, `view_history` can hand
out `&[CalculationResult]` directly, and callers can hold that read view for as
long as no `&mut` borrow is live — the receiver discipline is what makes the
aliasing story expressible.

## Non-idiomatic

```rust,run
use std::cell::RefCell;

struct CalculationResult {
    expression: String,
    result: f64,
}

struct BadCalculator {
    history: RefCell<Vec<CalculationResult>>,
}

impl BadCalculator {
    fn new() -> Self {
        Self {
            history: RefCell::new(Vec::new()),
        }
    }

    fn get_last_result(&self) -> Option<f64> {
        self.history.borrow().last().map(|r| r.result)
    }

    fn evaluate(&self, expression: &str) -> Result<f64, String> {
        let result = match expression.trim() {
            "1+1" => 2.0,
            "2+2" => 4.0,
            _ => return Err(String::from("Unknown expression")),
        };
        self.history.borrow_mut().push(CalculationResult {
            expression: expression.to_string(),
            result,
        });
        Ok(result)
    }
}

fn main() {
    let calc = BadCalculator::new();
    assert_eq!(calc.evaluate("1+1"), Ok(2.0));
    assert_eq!(calc.evaluate("2+2"), Ok(4.0));
    println!("no `mut` binding, yet history changed: {:?}", calc.get_last_result());
}
```

Worse: `evaluate(&self)` promises no state change and then pushes history — the
demo runs the whole program with no `mut` binding anywhere, so the signature has
stopped carrying information. The cost is structural, not just stylistic: with
the field in a `RefCell` there is no way to return a borrowed view
(`&self.history.borrow()` hands out a reference into a temporary guard), which
is why the book's `BadCalculator::view_history` is stubbed with
`unimplemented!("This can't work correctly with RefCell")`; meanwhile every
access pays runtime borrow-flag bookkeeping and a clash that was a compile error
in the good version becomes a `borrow_mut` panic.

## Related

- [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md) — the companion rule at value level:
  thread `&mut` through the call chain instead of reaching for shared mutability
- [interior-mutability-ladder-in-rust](../../../rust-patterns/references/patterns/interior-mutability-ladder-in-rust.md) — the shared-mutation menu (`Cell`,
  `RefCell`, atomics, locks) and what each costs: what to pick when the interior
  state is genuine
- [wrap-shared-mutability-at-boundary](wrap-shared-mutability-at-boundary.md) — when shared mutability truly is
  required, confine it so receivers elsewhere keep telling the truth
- [freeze-ownership-with-deref-only-newtype](freeze-ownership-with-deref-only-newtype.md) — hardening the other direction:
  after setup, make mutation unobtainable even for the owner
- [scope-mut-to-construction](scope-mut-to-construction.md) — keep the `mut` window short instead of
  removing it from the signature

## Sources

Upstream:
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- Design-Patterns-and-Best-Practices-in-Rust — ch3/bad-calculator/src/
  ownership_concerns.rs: "Avoiding Ownership Concerns" — `BadCalculator` with
  `RefCell` fields and `evaluate(&self)` mutating history, versus `Calculator`
  where "methods that only need to read use `&self`" and "methods that need to
  modify use `&mut self`"; the unimplementable
  `view_history(&self) -> &[CalculationResult]` over a `RefCell`;
  `HistoryView<'a>` as the shared read-only view
