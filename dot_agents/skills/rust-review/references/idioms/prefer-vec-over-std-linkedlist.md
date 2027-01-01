<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/prefer-vec-over-std-linkedlist.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Default to `Vec` (`VecDeque` at both ends); `std::LinkedList` only when O(1) splicing is proven necessary

> TL;DR: `Vec` is the default sequence and `VecDeque` the default double-ended
> queue — both contiguous; the std linked list earns its place only where
> constant-time joining of whole sequences is a measured requirement, not a
> complexity-table vibe.

## Use when / avoid when

Reach for `LinkedList` only when:

- You must join one whole sequence into another in constant time —
  `LinkedList::append` relinks the ends instead of moving elements, and the
  workload's profile (huge sequences, joins on the hot path) proves a memmove
  there is the bottleneck.
- You have benchmarked the alternative (see
  [benchmark-data-structure-choices](benchmark-data-structure-choices.md)) and the contiguous options demonstrably
  lose; "evidently must" means the measurement says so.

Default to `Vec` / `VecDeque` when:

- Anything sequential: `Vec` for append/index/iterate, `VecDeque` when you pop
  and push at both ends — a ring over one contiguous allocation, so the queue
  shape does not need nodes.
- The lure is "O(1) insertion in the middle": that bound assumes you already
  hold the position — reaching it costs an O(n) walk — and the cursor APIs
  (handles to a position in the list) that would exploit it are not even stable
  on current stable rustc.
- Elements are small or iteration dominates: the list's per-node heap allocation
  and pointer chasing are exactly what the cache pays for.

## Idiomatic

```rust
use std::collections::{LinkedList, VecDeque};

fn main() {
    // Default: Vec. One contiguous allocation; push is a bounds check plus
    // a write (amortized O(1)); iteration walks memory the CPU prefetches.
    let mut rows: Vec<u32> = (0..1_000).collect();
    rows.push(1_000);
    assert_eq!(rows.len(), 1_001);

    // Need both ends? Still no nodes: VecDeque is the same contiguity shaped
    // as a ring buffer.
    let mut queue: VecDeque<u32> = VecDeque::from(rows);
    assert_eq!(queue.pop_front(), Some(0));
    queue.push_front(9);
    assert_eq!(queue[0], 9);

    // The carve-out, and the only stable one: moving one whole sequence
    // onto the back of another. append relinks the two lists' end pointers —
    // constant time, elements never move.
    let mut front: LinkedList<u32> = (0..3).collect();
    let mut back: LinkedList<u32> = (100..103).collect();
    front.append(&mut back);
    let merged: Vec<u32> = front.iter().copied().collect();
    assert_eq!(merged, vec![0, 1, 2, 100, 101, 102]);
    assert!(back.is_empty());
}
```

## Non-idiomatic

```rust
use std::collections::LinkedList;

fn main() {
    // A plain build-then-scan workload wearing a linked list: append in
    // order, sum lengths, read one element by position.
    let mut log: LinkedList<String> = LinkedList::new();
    for n in 0..10_000u32 {
        log.push_back(format!("event {n}"));
    }
    let total: usize = log.iter().map(String::len).sum();
    assert_eq!(
        total,
        (0..10_000u32).map(|n| format!("event {n}").len()).sum::<usize>()
    );
    // `nth` walks node by node from the head; on a Vec this is `[5_000]`.
    let middle = log.iter().nth(5_000).cloned().unwrap();
    assert_eq!(middle, "event 5000");
    println!("every element a separate heap node, walked twice");
}
```

Worse: nothing here splices, so the list buys only costs — one heap allocation
per element (each node carries `prev`/`next` words on top of the payload), no
indexing (`nth` walks node by node from the head — std's list iterator does not
override `Iterator::nth`, so the default steps forward from wherever the
iteration stands, start to finish; only the `DoubleEndedIterator` side,
`next_back`/`nth_back`, approaches from the tail), and iteration that chases
pointers through the allocator's leftovers. The cheats-sheet's own verdict on
`LinkedList` is blunter than this note: flagged esoteric and bad — "Eats your
cache (just look at the thing!); don't use unless you evidently must" — beside
its layout diagram of heap-scattered nodes, while `Vec` is the "regular growable
array" and `VecDeque` the ring-buffer default. Read the exception narrowly:
constant time covers joining whole lists at their ends (the `append` above; std
docs price it O(1) exactly because nothing moves), splicing at an interior
position is cursor API and still unstable — `VecDeque::splice` and the list
cursors both fail to compile on current stable — and "insert in the middle is
O(1)" never counts the walk to the middle. If a real profile points at a memmove
in `Vec::insert` on huge sequences, that profile is also the right place to
re-test `VecDeque`, a rope (a tree of chunks), or an arena (pool-allocated
nodes) before reaching for std's one list.

## Related

- [benchmark-data-structure-choices](benchmark-data-structure-choices.md) — "proven necessary" is that note's
  method; folklore is what this rule cuts against
- [prefer-iterator-adapters-over-loops](prefer-iterator-adapters-over-loops.md) — iteration dominates sequence cost,
  which is precisely where contiguous wins
- [construct-empty-vec-with-new](construct-empty-vec-with-new.md) — the default-collection ergonomics this rule
  assumes you are using instead
- [implement-fromiterator-and-extend](implement-fromiterator-and-extend.md) — `collect`/`extend` build both sides of
  the splice demo; the traits are collection-agnostic, the cache cost is not

## Sources

Upstream: <https://github.com/ralfbiedert/cheats.rs>

- cheats.rs — content/\_index.md § Standard Library Types: `Vec<T, A>` as the
  "Regular growable array vector of single type"; `LinkedList<T>` flagged
  esoteric and bad with the node diagram (head/tail, per-node `prev`/`next` heap
  cells) and the verdict "Eats your cache (just look at the thing!); don't use
  unless you evidently must"; `VecDeque<T>` as the ring buffer whose content
  "may be non-contiguous" yet stays one allocation — the chapter names no splice
  API, so the exception above is the stable std surface itself
  (`LinkedList::append`, documented *O*(1) and implemented by relinking end
  pointers; cursor splices and `VecDeque::splice` confirmed unstable on rustc
  1.101)
- std — library/alloc/src/collections/linked_list.rs (1.101): `Iter`'s
  `Iterator` impl defines only `next`, `size_hint`, and `last` — no `nth` — so
  the default `Iterator::nth` advances one node at a time from the head;
  verified empirically on a 1M-node list (`nth(10)` ≈ 70 ns, `nth(999_990)` ≈
  3.4 ms, while `rev().nth(2)` ≈ 20 ns walks from the tail)
