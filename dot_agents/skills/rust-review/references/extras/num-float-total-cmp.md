# Compare computed floats with a tolerance and order them with `total_cmp`

> TL;DR: `==` on computed floats almost always means "within some
> tolerance", so compare against an epsilon; for ordering and sort
> keys use `total_cmp`, never `partial_cmp().unwrap()` — `NaN` makes
> the latter panic, and swallowing the `None` breaks `sort`'s contract.

## Use when / avoid when

Use when:

- Asserting or testing a computed result: `(a - b).abs() <= epsilon`
  (absolute near unit scale; relative when values span magnitudes).
- Sorting or keying floats: `sort_by(|a, b| a.total_cmp(b))` is a
  strict total order (`-NaN < -inf < … < +inf < NaN`) that never
  returns `None`, so `sort` cannot fail with inconsistent order.
- Branching on untrusted floats: `is_nan`/`is_finite` first; float
  `clamp` propagates `NaN` by design.

Avoid when:

- Bit-exact identity is the intent (did this value change since the
  last write?) — `==` is right there, but comment it, because it
  reads like a bug.
- An exact representation exists: compare integers (cents, not `f64`
  dollars) instead of inventing an epsilon.

## Idiomatic

```rust
fn approx_eq(a: f64, b: f64, epsilon: f64) -> bool {
    (a - b).abs() <= epsilon
}

fn is_unit_length(x: f64, y: f64) -> bool {
    approx_eq((x * x + y * y).sqrt(), 1.0, 1e-9)
}

// total_cmp is a strict total order: NaN gets a defined seat (last)
// instead of poisoning the comparator.
fn sort_scores(scores: &mut [f64]) {
    scores.sort_by(|a, b| a.total_cmp(b));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn equality_is_exact_bits_only() {
        assert_ne!(0.1_f64 + 0.2, 0.3); // IEEE 754, not a Rust quirk
        assert!(approx_eq(0.1 + 0.2, 0.3, 1e-10));
        assert_ne!(f64::NAN, f64::NAN); // NaN != NaN by standard
    }

    #[test]
    fn sorting_survives_nan() {
        let mut scores = vec![3.0, f64::NAN, 1.0, 2.0];
        sort_scores(&mut scores);
        assert_eq!(&scores[..3], &[1.0, 2.0, 3.0]);
        assert!(scores[3].is_nan());
    }
}
```

## Non-idiomatic

```rust
fn is_unit_length(x: f64, y: f64) -> bool {
    (x * x + y * y).sqrt() == 1.0 // rounding: almost always false
}

fn sort_scores(scores: &mut [f64]) {
    // partial_cmp returns None exactly when a value is NaN: unwrap
    // panics mid-sort; returning Equal for that None instead would
    // hand sort an inexact order, also illegal.
    scores.sort_by(|a, b| a.partial_cmp(b).unwrap());
}
```

Worse: `0.1 + 0.2 != 0.3` is IEEE 754 binary representation and
`NaN != NaN` is the standard itself, so `==` fails twice over on
realistic data; one parsed `NaN` turns `unwrap()` into a production
panic. `total_cmp` solves both: total, antisymmetric, `NaN`-aware,
no panic.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `num-float-compare` — https://github.com/leonardomso/rust-skills
- std `f64::total_cmp` — https://doc.rust-lang.org/std/primitive.f64.html#method.total_cmp
