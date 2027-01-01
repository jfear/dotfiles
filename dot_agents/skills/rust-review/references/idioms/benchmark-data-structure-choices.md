<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/benchmark-data-structure-choices.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Benchmark data-structure and API choices at real sizes instead of guessing

> TL;DR: when two structures or APIs plausibly fit, decide with a bench harness
> — one candidate per bench, identical workload, production-size inputs, and the
> measured result actually consumed — not with a big-O table or a hunch.

## Use when / avoid when

Measure when:

- Two candidates tie on complexity class (Vec vs `HashSet` vs `BTreeMap` for
  your lookup mix) and the winner will hide behind a public signature or a hot
  loop.
- Folklore is driving the choice — "linked lists are for insertion", "hash maps
  are always fast" — the idiomatic-rust-book chapter's answer is a `#[bench]`
  (libtest's nightly benchmark attribute), not an argument.
- A refactor claims a speedup: without a before/after number it is a style
  change that might be a pessimization.

Skip the bench when:

- The complexity classes differ at your actual input size (O(n²) vs O(n) at n =
  10⁶) — the measurement only confirms what the model already knows.
- The code is setup or a cold path; hours spent benching a non-hotspot buy
  nothing.
- You are about to trust one hand-timed run: a single `Instant` pair is the
  shape of a measurement, not a result — a real harness controls iteration
  count, warmup, and outliers.

## Idiomatic

```rust
use std::collections::HashSet;
use std::hint::black_box;
use std::time::Instant;

fn find_in_vec(nums: &[u32], n: u32) -> bool {
    nums.contains(&n)
}

fn find_in_set(set: &HashSet<u32>, n: u32) -> bool {
    set.contains(&n)
}

fn main() {
    // One variable changed, everything else identical: same elements, same
    // probes, same operation. This N is a toy so the demo runs instantly;
    // the method only means something at your real input size.
    let nums: Vec<u32> = (0..20_000).collect();
    let set: HashSet<u32> = nums.iter().copied().collect();
    let probes: Vec<u32> = (0..20u32).map(|k| k * 997).collect();

    // The candidates must do the same work before their times are comparable.
    for &p in &probes {
        assert_eq!(find_in_vec(&nums, p), find_in_set(&set, p));
    }

    // Hand-written stand-in for `b.iter`: the result is consumed via the
    // assert and fed through `black_box`, so neither the optimizer nor the
    // compiler can hoist the work out of the timed region.
    let start = Instant::now();
    for _ in 0..10 {
        for &p in &probes {
            assert!(find_in_vec(black_box(&nums), black_box(p)));
        }
    }
    let vec_time = start.elapsed();

    let start = Instant::now();
    for _ in 0..10 {
        for &p in &probes {
            assert!(find_in_set(black_box(&set), black_box(p)));
        }
    }
    let set_time = start.elapsed();

    // The numbers are printed, not asserted: which one wins is a fact about
    // this machine and size, not a property to pin in a test.
    println!("vec find: {vec_time:?}");
    println!("set find: {set_time:?}");
}
```

## Non-idiomatic

```rust
use std::collections::LinkedList;

// "We append a lot and scan occasionally — linked list, obviously."
// Chosen from a complexity table remembered from school; never measured.
pub struct Log {
    entries: LinkedList<String>,
}

impl Log {
    pub fn new() -> Self {
        Self {
            entries: LinkedList::new(),
        }
    }

    pub fn record(&mut self, line: String) {
        self.entries.push_back(line);
    }

    pub fn contains(&self, needle: &str) -> bool {
        self.entries.iter().any(|line| line.contains(needle))
    }
}

fn main() {
    let mut log = Log::new();
    for n in 0..10_000u32 {
        log.record(format!("event {n}"));
    }
    assert!(log.contains("event 9999"));
    println!("picked by folklore, never measured");
}
```

Worse, and legal — which is the problem: nothing in the type system or the
asymptotic table will challenge the choice, so the guess ships. The
idiomatic-rust-book chapter exists because the guesses are systematically wrong:
it benches `Vec`, `LinkedList`, and `HashSet` on the *same three operations* —
find, append, remove — at inputs of a million elements, because per-element
costs (one heap allocation and two pointers per `LinkedList` node vs a bump of
`Vec`'s capacity) and cache behavior dominate at real sizes, and "O(1) insert"
quietly assumes you already hold the position. The book's shape is the
corrective: one `#[bench]` per candidate (vec_find / list_find / set_find), a
realistic corpus built once per bench, and the loop body consuming the result
(`assert_eq!(nums.iter().find(..), Some(&n))` inside `b.iter`) so the timed work
cannot be elided — the concern `black_box` makes explicit. Note what the
Idiomatic block is *not*: a harness. The hand-rolled `Instant` pair is a
compile-able sketch of that shape. For anything you will act on, use the harness
— libtest's `b.iter` as the book does, or the `criterion` crate in newer
projects — which calibrates iterations, warms up, and flags outliers, none of
which a single pair of `elapsed()` calls does.

## Related

- [prefer-vec-over-std-linkedlist](prefer-vec-over-std-linkedlist.md) — the default the measurements endorse; its
  exception says *proven* necessary, meaning benched
- [avoid-clone-to-satisfy-borrow-checker](avoid-clone-to-satisfy-borrow-checker.md) — another cost folklore gets wrong:
  measure before cloning or restructuring around the borrow checker
- [avoid-intermediate-collections](avoid-intermediate-collections.md) — the same discipline applied in code: skip
  the allocation you can see, without pretending to have measured
- [implement-std-iterator-trait](implement-std-iterator-trait.md) — what makes a lazy candidate pipeline
  benchable at all: nothing runs until the iterator is consumed

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch10/vec-benchmark/src/lib.rs: nightly `#[bench]`s
  pitting `Vec`, `LinkedList`, and `HashSet` against the same find / append /
  remove operations, with one million elements for find and append, 100 000 for
  remove, random probes per iteration, and each `b.iter` body consuming its
  result via `assert_eq!`
- idiomatic-rust-book — ch10/basic-bench/src/lib.rs: the minimal harness — a
  single `#[bench]` whose work sits inside `b.iter`, showing that the bench, not
  the clock, is the unit of measurement
