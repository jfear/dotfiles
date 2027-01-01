<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/implement-std-iterator-trait.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Implement `std::iter::Iterator` (just `next`) for custom traversal; never invent a private Iterator interface

> TL;DR: a custom iterator is one `impl Iterator` — `type Item` plus `next`;
> `for`, every adapter, and every function taking `impl Iterator` follow for
> free. Hand-rolled `has_next`/`get_next` interfaces buy isolation from all of
> it.

## Use when / avoid when

Use when:

- A data structure must expose traversal without exposing internals — a
  calculation history, a tree walk, a socket stream — the Gang of Four (GoF)
  Iterator pattern, which in Rust spells out as the std trait.
- The traversal needs state the stock adapters can't express: chunking,
  striding, merging sources, walking backwards through something that only grows
  forwards. Keep that state in your iterator struct, implement `next`.
- You are about to write `has_next()`/`get_next()` from another language: the
  RefactoringGuru book deliberately ships *no* synthetic iterator interface
  "because it is really recommended to use the idiomatic Rust way".
- You want project-specific pipeline steps: add them as an extension trait on
  `Iterator` (custom combinators over the std trait), not as a new interface.

Avoid when:

- The traversal is a standard adapter over an existing iterator — return that
  iterator (or `impl Iterator`) instead of hand-wrapping one in a struct whose
  `next` only forwards.
- The type is a collection callers will loop over in all three ownership
  positions — then the trait alone isn't the whole job; see
  [implement-iterator-trio-for-collections](implement-iterator-trio-for-collections.md).

## Idiomatic

```rust,run
/// Yields non-overlapping windows of a step log: the batching state lives in
/// the iterator, and `next` is the only trait method implemented.
struct Batches<'a> {
    steps: &'a [u32],
    position: usize,
    size: usize,
}

impl<'a> Batches<'a> {
    fn new(steps: &'a [u32], size: usize) -> Self {
        assert!(size > 0, "batch size must be positive");
        Self {
            steps,
            position: 0,
            size,
        }
    }
}

impl<'a> Iterator for Batches<'a> {
    type Item = &'a [u32];

    fn next(&mut self) -> Option<Self::Item> {
        if self.position >= self.steps.len() {
            return None;
        }
        let end = (self.position + self.size).min(self.steps.len());
        let batch = &self.steps[self.position..end];
        self.position = end;
        Some(batch)
    }
}

fn main() {
    let steps = [1, 1, 2, 3, 5, 8, 13];
    let mut batches = Batches::new(&steps, 3);
    assert_eq!(batches.next(), Some(&[1, 1, 2][..]));
    assert_eq!(batches.next(), Some(&[3, 5, 8][..]));
    assert_eq!(batches.next(), Some(&[13][..]));
    assert_eq!(batches.next(), None);

    // Zero extra code: the adapters arrive with the trait.
    let count = Batches::new(&steps, 2).count();
    let longest = Batches::new(&steps, 3).map(|batch| batch.len()).max();
    assert_eq!(count, 4);
    assert_eq!(longest, Some(3));
    println!("one `next` method bought count, map and max for free");
}
```

`next` is the only mandatory method; implementing it "makes accessible a huge
range of standard methods, e.g. `fold`, `map`, `for_each`"
(design-patterns-rust). The shape above is the samsa book's `BatchIterator` —
pull up to *N* elements, `None` when drained — and the same book layers domain
steps (`filter`, batch, count-by-topic) as extension traits *on* `Iterator`,
keeping std's interface as the only interface.

## Non-idiomatic

```rust,run
struct HistoryWalk<'a> {
    history: &'a [String],
    position: usize,
}

impl<'a> HistoryWalk<'a> {
    fn new(history: &'a [String]) -> Self {
        Self {
            history,
            position: 0,
        }
    }

    fn has_next(&self) -> bool {
        self.position < self.history.len()
    }

    fn get_next(&mut self) -> Option<&'a String> {
        if !self.has_next() {
            return None;
        }
        let item = &self.history[self.position];
        self.position += 1;
        Some(item)
    }
}

fn main() {
    let history = vec![
        String::from("1 + 2"),
        String::from("3 * 4"),
        String::from("12 - 1"),
    ];
    let mut walk = HistoryWalk::new(&history);
    let mut last = String::new();
    while let Some(entry) = walk.get_next() {
        println!("step: {entry}");
        last = entry.clone();
    }
    assert_eq!(last, "12 - 1");
    println!("traversal works — and reaches none of the ecosystem");
}
```

Worse: the traversal is perfectly legal and reaches none of the ecosystem.
`for entry in walk` will not compile — `HistoryWalk` implements neither
`Iterator` nor `IntoIterator` — and neither will `walk.get_next().count()` or
any function expecting `impl Iterator`, so every consumer re-implements the
accumulation the trait gives for free. The two-method protocol also keeps two
methods in sync where std keeps one: `has_next` is a second truth about state
that `next` alone already tests. This is the GoF interface transcribed from
Java; the pattern books refuse to write it — RefactoringGuru's Iterator chapter
ships only the `impl Iterator` form, and the calculator book's history and
reverse walkers are both plain `Iterator` impls over a position index.

## Related

- [implement-iterator-trio-for-collections](implement-iterator-trio-for-collections.md) — for a collection type, the trait
  is half the job: expose it through `iter`/`iter_mut`/`into_iter`
- [prefer-iterator-adapters-over-loops](prefer-iterator-adapters-over-loops.md) — what implementing `next` buys: the
  adapter vocabulary becomes available on your type
- [treat-option-as-zero-or-one-iterator](treat-option-as-zero-or-one-iterator.md) — the `Option` that `next` returns is
  itself a 0-or-1 iterator

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- design-patterns-rust — behavioral/iterator/README.md and users.rs: the
  standard `Iterator` trait is "the recommended way to define your custom
  iterator"; `next` is the only mandatory method and unlocks `fold`/`map`/
  `for_each`; no synthetic iterator interface ships, by design; `UserIterator`
  walks a private array with an index (and notes `iter` as the de facto naming
  standard)
- Design-Patterns-and-Best-Practices-in-Rust — ch8/correct-calculator/src/
  iterator.rs: `HistoryIterator` and `ReverseHistoryIterator` expose forward and
  backward traversal of calculations without exposing internals, each a position
  index plus `next`
- Design-Patterns-and-Best-Practices-in-Rust — ch11/samsa/src/pipeline.rs:
  `BatchIterator::next` pulls up to N events per step; `SubscriptionProcessing`
  and `EventTransformation` add custom combinators as extension traits over
  `Iterator` rather than inventing a parallel interface
