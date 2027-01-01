<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/dereference-explicitly-in-patterns.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Dereference explicitly in patterns; don't match `&x` to extract `Copy` values

> TL;DR: bind the reference and copy with a visible `*` (`|x| *x`), instead of
> destructuring through the reference (`|&x| x`) so the copy is invisible.

## Use when / avoid when

Use when:

- A closure or `match` arm receives `&T` — from `.iter()`, `&self`, or a
  borrowed parameter — and needs the `Copy` value: write `*x` at the use.
- Reviewing code where some sites bind `|&x|` and others `|x| … *x`: pick the
  explicit-deref spelling so one notation means one thing across the crate.

Avoid when:

- The payload is not `Copy` — a `|&x|` pattern won't compile there anyway, and
  the honest code keeps the reference and borrows or clones at the use site;
  this rule is about the readability of the `Copy` case, not a workaround.
- Matching a reference to data that stays borrowed (e.g. `&(x, y)` destructured
  into `&`-bindings) — nothing is copied, so nothing needs a `*`.

## Idiomatic

```rust,run
fn sum_squares(values: &[u32]) -> u32 {
    values.iter().map(|v| *v * *v).sum()
}

fn main() {
    let values = [3u32, 4];
    let doubled: Vec<u32> = values.iter().map(|x| *x * 2).collect();
    assert_eq!(doubled, [6, 8]);
    assert_eq!(sum_squares(&values), 25);
    let mut total = 0;
    for v in &values {
        total += *v;
    }
    assert_eq!(total, 7);
    println!("copies visible at the use site: {doubled:?} {total}");
}
```

The pattern binds what the iterator actually yields (`&u32`); the `*` says out
loud where a value is taken. That keeps the reader's model simple — a pattern
matches structure, `*` copies values — and it is the spelling that also works
when the element type is not `Copy` (the binding survives; the `*` is added or
removed per use).

## Non-idiomatic

```rust,run
fn sum_squares(values: &[u32]) -> u32 {
    values.iter().map(|&v| v * v).sum()
}

fn main() {
    let values = [3u32, 4];
    let doubled: Vec<u32> = values.iter().map(|&x| x * 2).collect();
    assert_eq!(doubled, [6, 8]);
    assert_eq!(sum_squares(&values), 25);
    let mut total = 0;
    for &v in &values {
        total += v;
    }
    assert_eq!(total, 7);
    println!("same results; the copy hides in the pattern: {doubled:?}");
}
```

Worse: `|&x| x` matches the *reference* in order to pluck the value out of it.
It works only for `Copy` types, and it relocates the copy from the use site
(where `*x` would show it) into the argument pattern, where readers scanning
`x * 2` never learn that `x` was ever a `&u32`. The source calls the
reference-matching shorthand a readability loss and recommends "explicitly
dereference the reference we are given".

## Related

- [destructure-tuples-not-index](destructure-tuples-not-index.md) — same source, sibling discipline: bind the
  reference by pattern, name it well, deref visibly
- [store-values-borrow-at-use-site](store-values-borrow-at-use-site.md) — the matching storage rule; this note
  governs the use site's syntax
- [match-over-if-let-else](match-over-if-let-else.md) — where these `&`- or `*`-bound arms live

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — src/pattern-matching-discipline.md ("Don't pattern-match
  references"): `map(|x| *x)` is the do-this, `map(|&x| x)` the avoid-this;
  matching references to a `Copy` type "ultimately harms readability", because
  "it is clearer to explicitly dereference the reference we are given"
