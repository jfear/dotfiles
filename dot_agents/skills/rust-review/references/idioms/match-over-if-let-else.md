<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/match-over-if-let-else.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Prefer `match` over `if let … {} else {}` when both branches do work

> TL;DR: when an `if let` grows an `else` that also computes a value, rewrite it
> as `match` — every arm is named, nothing falls into an anonymous `_`.

## Use when / avoid when

Use when:

- An `if let Some(x) = …` has an `else` branch doing real work: both cases
  produce a value, so write both patterns and let the compiler check coverage.
- The scrutinee (the value being matched) is a `Result` and the failure branch
  needs the error value — `Err(err) =>` names it; an `else` block cannot.
- The match gains guards (`if` conditions on arms) or more variants over time —
  arms stay precise, while an `else` silently absorbs each new case.

Avoid when:

- There is no `else` and you genuinely ignore the other cases — a single-armed
  `if let` states "one case matters" more honestly than `match` with `_ => {}`.
- One binding gates the rest of the body and the alternative diverges (`return`,
  `continue`, `panic`) — that is `let … else` (a binding with an early-exit
  `else`), not this shape.

## Idiomatic

```rust
use std::fmt;

#[derive(Debug)]
enum StoreError {
    Unknown(u32),
}

impl fmt::Display for StoreError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Unknown(id) => write!(f, "cannot find record `{id}`"),
        }
    }
}

fn load(id: u32) -> Result<String, StoreError> {
    match id {
        1 => Ok(String::from("alpha")),
        other => Err(StoreError::Unknown(other)),
    }
}

fn report(id: u32) -> String {
    match load(id) {
        Ok(value) => format!("loaded {value}"),
        Err(err) => format!("load failed: {err}"),
    }
}

fn main() {
    assert_eq!(report(1), "loaded alpha");
    assert_eq!(report(7), "load failed: cannot find record `7`");
    println!("{}", report(7));
}
```

## Non-idiomatic

```rust
use std::fmt;

#[derive(Debug)]
enum StoreError {
    Unknown(u32),
}

impl fmt::Display for StoreError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Unknown(id) => write!(f, "cannot find record `{id}`"),
        }
    }
}

fn load(id: u32) -> Result<String, StoreError> {
    match id {
        1 => Ok(String::from("alpha")),
        other => Err(StoreError::Unknown(other)),
    }
}

fn report(id: u32) -> String {
    if let Ok(value) = load(id) {
        format!("loaded {value}")
    } else {
        String::from("load failed")
    }
}

fn main() {
    assert_eq!(report(1), "loaded alpha");
    assert_eq!(report(7), "load failed");
    println!("{}", report(7));
}
```

Worse: the `else` branch is an anonymous `_` — it cannot bind the error, so the
cause vanishes from the message ("load failed", which failure?). Recover it and
you must call `load` a second time or restructure into `match` anyway. The shape
also nests: the happy value hides one level deeper than in the `match`, where it
sits flush with its pattern. `match` is almost always more compact here, and the
non-matched side gets a precise pattern (`None`, `Err(_)`) instead of a silent
wildcard.

## Related

- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — when the failure branch would just
  propagate, `?` beats both `match` and `if let`
- [early-returns](early-returns.md) — when the alternative branch diverges, guard with `return`
  (or `let … else`) instead of carrying an `else` block

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer>

- rust-analyzer — docs/book/src/contributing/style.md: "If-let" — "Avoid
  `if let ... { } else { }` construct, use `match` instead"; rationale: "`match`
  is almost always more compact. The `else` branch can get a more precise
  pattern: `None` or `Err(_)` instead of `_`" (the same guide uses single-armed
  `if let` without `else` in its own GOOD examples, e.g. under "Function
  Preconditions")
