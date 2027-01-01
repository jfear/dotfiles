# Encode never-zero in the type, bound bounded quantities with clamp

> TL;DR: take a `NonZeroU32` instead of an integer you promise is not
> zero — one check at construction, division that cannot trap, a free
> `Option` via the zero-bit niche; keep bounded values inside
> `clamp`/`saturating_*` instead of hand-rolled `if` chains.

## Use when / avoid when

Use when:

- Zero is not a legal denominator, shift, or id:
  `NonZeroU32::new(n) -> Option<NonZeroU32>` moves the question to the
  boundary and downstream never re-checks. Wrapping ids in it is free:
  `Option<NonZeroU32>` reuses the zero bit-pattern, same size as the
  bare integer.
- A quantity is bounded by the problem (health ≥ 0, score ∈ [0, 100]):
  `x.clamp(lo, hi)` or `a.saturating_sub(b)` states the bound once.

Avoid when:

- Zero is meaningful data (a count legitimately reaches 0): the type
  would lie; keep the plain integer.
- Bounds arrive from user input: `clamp` panics when `min > max`, in
  release too, and float `clamp` propagates `NaN` — validate first.

## Idiomatic

```rust
use std::mem::size_of;
use std::num::NonZeroU32;

// Zero cannot pass the signature: no defensive checks downstream and
// the division can never trap.
fn divide(numerator: u32, denominator: NonZeroU32) -> u32 {
    numerator / denominator.get()
}

// Id 0 meant "unassigned" by convention; now it is unrepresentable,
// and Option<WidgetId> still costs 4 bytes (zero-bit niche).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
struct WidgetId(NonZeroU32);

impl WidgetId {
    fn new(id: u32) -> Option<Self> {
        NonZeroU32::new(id).map(Self)
    }

    fn get(self) -> u32 {
        self.0.get()
    }
}

fn apply_damage(health: u32, damage: u32) -> u32 {
    health.saturating_sub(damage) // stops at 0; no branch to mis-order
}

fn clamp_score(score: i64) -> i64 {
    score.clamp(0, 100)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn types_and_bounds_hold() {
        assert_eq!(size_of::<Option<NonZeroU32>>(), size_of::<u32>());
        assert!(WidgetId::new(0).is_none());
        assert_eq!(WidgetId::new(42).map(WidgetId::get), Some(42));
        assert_eq!(apply_damage(3, 100), 0);
        assert_eq!(clamp_score(150), 100);
    }
}
```

## Non-idiomatic

```rust
fn divide(numerator: u32, denominator: u32) -> u32 {
    assert!(denominator != 0, "denominator must not be zero");
    numerator / denominator
}

fn apply_damage(health: u32, damage: u32) -> u32 {
    let result = health - damage; // wraps modulo 2^32 in release
    if result < 0 {
        0 // never true on u32: the guard is dead code
    } else {
        result
    }
}
```

Worse: the assert turns a type question into a runtime crash every
caller must re-earn by reading docs, and the hand-rolled guard is
simultaneously wrong (`u32` subtraction wraps in release, panics in
debug) and unreachable, since unsigned is never `< 0`. Whether
out-of-range arithmetic wraps, saturates, or errors is the explicit
decision [name-overflow-behavior-explicitly](../idioms/name-overflow-behavior-explicitly.md)
demands; `saturating_*` and `clamp` are its readable spelling.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `num-nonzero`,
  `num-saturating-clamp` — https://github.com/leonardomso/rust-skills
- std `NonZero` — https://doc.rust-lang.org/std/num/struct.NonZero.html
