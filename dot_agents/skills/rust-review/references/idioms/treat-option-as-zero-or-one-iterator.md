<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/treat-option-as-zero-or-one-iterator.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Use `Option` as a 0-or-1 iterator for `extend`/`chain` glue; prefer `if let` and `iter::once` elsewhere

> TL;DR: `Option` implements `IntoIterator`, so `extend(opt)` and `chain(opt)`
> append zero-or-one element without a branch — but the same source that sells
> this view tells you to write `if let` for plain branching and `iter::once`
> when the value is certainly `Some`.

## Use when / avoid when

Use the container view when:

- You are gluing into an iterator API: `Vec::extend` takes an `Option` directly,
  and `chain` tacks a 0-or-1 tail onto a pipeline, so a `None` silently
  contributes zero iterations instead of costing an `if`.
- Generic code demands `IntoIterator`: `Option<T>` satisfies it, so container
  algorithms accept it as-is.

Avoid it (write the plain form) when:

- You only want to branch on one value: `for x in opt` is an `if let` in
  disguise — the book itself says it is "equivalent to matching it with
  `if let Some(..)`, and in most cases you should prefer the latter".
- The `Option` is always `Some`: the book calls `std::iter::once` "a more
  readable alternative to `Some(foo).into_iter()`".
- Extracting `Some` values mid-pipeline: `filter_map` is the pointed tool the
  same page points at, not a loop over an `Option`.

The position is contested inside a single file: the patterns book endorses the
0-or-1 view for `extend`/`chain` glue, then carves out both alternatives above.
Honest reading: the container view is *glue for generic iterator APIs*, never a
replacement for case analysis on one value.

## Idiomatic

```rust,run
use std::iter;

fn main() {
    // extend: append zero-or-one element to a collection, no branch written.
    let turing = Some("Turing");
    let mut logicians = vec!["Curry", "Kleene", "Markov"];
    logicians.extend(turing);
    assert_eq!(logicians, ["Curry", "Kleene", "Markov", "Turing"]);

    // None contributes nothing; the container view handles both cases alike.
    logicians.extend(None::<&str>);
    assert_eq!(logicians.len(), 4);

    // chain: tack a zero-or-one tail onto an existing iterator.
    let names = vec!["Curry", "Kleene", "Markov"];
    let line: Vec<&str> = names.iter().copied().chain(turing).collect();
    assert_eq!(line, ["Curry", "Kleene", "Markov", "Turing"]);

    // Known-Some carve-out: the book prefers iter::once over Some(x).into_iter().
    let same: Vec<&str> = names.iter().copied().chain(iter::once("Turing")).collect();
    assert_eq!(same, line);
    println!("{line:?}");
}
```

## Non-idiomatic

```rust
fn main() {
    let turing = Some("Turing");

    // A "loop" over a single value: control flow wearing a container costume.
    let mut found = String::new();
    for logician in turing {
        found = format!("{logician} is a logician");
    }

    // Known-Some forced into an iterator anyway.
    let one = Some("Turing").into_iter().collect::<Vec<_>>();

    assert_eq!(found, "Turing is a logician");
    assert_eq!(one, ["Turing"]);
    println!("{found}");
}
```

Worse, by the book's own carve-out: a `for` over an `Option` reads as "iterate a
container" when there is no container — the reader must first discover the body
runs at most once, which is exactly the work `if let Some(x)` states for free.
Likewise `Some(x).into_iter()` obscures a value that is never absent;
`iter::once(x)` says "one element" directly. Both counter-positions come from
the same page as the endorsement above, so treat the `extend`/`chain` shape as
the narrow, load-bearing use.

## Related

- [implement-std-iterator-trait](implement-std-iterator-trait.md) — `next` returning `None` is the same 0-or-1
  notion closing any iterator; `Option`'s own `IntoIterator` makes it a
  container too
- [prefer-iterator-adapters-over-loops](prefer-iterator-adapters-over-loops.md) — the payoff of the container view is
  `extend`/`chain`; where no adapter fits, the same book falls back to `if let`

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/idioms/option-iter.md: `Option` as a zero-or-one container
  implementing `IntoIterator`; `logicians.extend(turing)` stated as equivalent
  to the `if let` push; the `.chain()` example; the counter-position in the same
  file — "if the `Option` is always `Some`, then it is more idiomatic to use
  `std::iter::once`", and iterating with `for` is "equivalent to matching it
  with `if let Some(..)`, and in most cases you should prefer the latter"; See
  also names `iter::once` "a more readable alternative to
  `Some(foo).into_iter()`" and points at `filter_map`
