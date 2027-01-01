<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/avoid-intermediate-collections.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Keep iterators flowing; collect only where the result is consumed

> TL;DR: an iterator chain that is consumed element-wise never needs a `Vec` in
> the middle; where a fixed shape is required, land the two items in a tuple
> instead of materializing and indexing a collection.

## Use when / avoid when

Keep flowing when:

- A pipeline's output is immediately summed, counted, searched, or matched:
  `.map(..).sum()`, `.any(..)`, `.find(..)` consume lazily, and any `Vec` in
  between is a paid-for warehouse the goods never enter.
- You need exactly N items ("the header is two fields"): pull N `next()`s into a
  tuple and check for overflow, instead of collecting everything to measure it.
- Input size is data-dependent — files, streams, query results — where a collect
  turns linear cost into memory-bound cost.

Collect when:

- The result is traversed more than once, needs random access, or must outlive
  the borrow its items came from — laziness is the wrong trade, and a `Vec`
  owned at the right level is the honest answer.
- The chain is shared: `Iterator` is single-pass, so reuse means materializing
  (or `VecDeque`/caching as its own decision).
- Debuggability demands it: rust-analyzer's style guide — the one that bans
  needless `Vec`s — says extra variables earn their keep when you must print
  intermediate results.

## Idiomatic

```rust
// The adapters consume lazily: nothing between the split and the use
// allocates, and each element is touched exactly once.
fn longest_word_len(text: &str) -> usize {
    text.split_ascii_whitespace().map(str::len).max().unwrap_or(0)
}

// The guide's "exactly two fields" check: upstream writes it with
// itertools' `collect_tuple()`; in std the pair destructures straight off
// the iterator, so the whole text is never materialized as a collection.
fn split_pair(text: &str) -> Option<(&str, &str)> {
    let mut words = text.split_ascii_whitespace();
    let (first, second) = (words.next()?, words.next()?);
    if words.next().is_some() {
        return None;
    }
    Some((first, second))
}

fn main() {
    assert_eq!(longest_word_len("keep iterators flowing"), 9);
    assert_eq!(longest_word_len(""), 0);
    assert_eq!(split_pair("two words"), Some(("two", "words")));
    assert_eq!(split_pair("not three words"), None);
    assert_eq!(split_pair("one"), None);
}
```

## Non-idiomatic

```rust
fn longest_word_len(text: &str) -> usize {
    // Two collections stand between the text and one usize.
    let words: Vec<&str> = text.split_ascii_whitespace().collect();
    let lengths: Vec<usize> = words.iter().map(|w| w.len()).collect();
    lengths.iter().max().copied().unwrap_or(0)
}

fn split_pair(text: &str) -> Option<(&str, &str)> {
    // The guide's BAD example: split every word into a heap Vec just to
    // learn there are exactly two.
    let words: Vec<&str> = text.split_ascii_whitespace().collect();
    if words.len() != 2 {
        return None;
    }
    Some((words[0], words[1]))
}

fn main() {
    assert_eq!(longest_word_len("keep iterators flowing"), 9);
    assert_eq!(longest_word_len(""), 0);
    assert_eq!(split_pair("two words"), Some(("two", "words")));
    assert_eq!(split_pair("not three words"), None);
    assert_eq!(split_pair("one"), None);
}
```

Worse: each block allocates, grows, and frees a heap `Vec` whose entire contents
are then consumed in a single left-to-right pass — the guide's rationale is one
sentence, "not allocating is almost always faster", and the cost is not only the
allocation but the lost laziness: the pair check splits the whole text before it
is allowed to reject a long input, and a rejection path pays the full split it
could have skipped. This is general advice, not a compliance rule — the source
is rust-analyzer's internal style guide, a specimen of large-codebase discipline
rather than an authority — but its balance is right: when you *do* collect, make
it legible (write the result type up front, `let words: Vec<&str> = ..`, so the
chain's destination is readable) and when a fixed count is what you're checking,
destructure the tuple instead of collecting and indexing.

## Related

- [prefer-iterator-adapters-over-loops](prefer-iterator-adapters-over-loops.md) — the flow this rule protects:
  adapters compose lazily, a `collect` restarts the pipeline as data
- [implement-std-iterator-trait](implement-std-iterator-trait.md) — the laziness being spent here: an iterator
  yields on demand, a `Vec` pre-pays the whole traversal
- [reuse-accumulator-in-recursion](reuse-accumulator-in-recursion.md) — the adjacent rule in the same guide: when
  recursion builds the collection, share one accumulator down the stack
- [destructure-tuples-not-index](destructure-tuples-not-index.md) — the pair lands as `(first, second)`, not
  `words[0]`, `words[1]`
- [let-callers-own-allocations](let-callers-own-allocations.md) — when collecting is right, the same note
  decides *who* pays for the allocation
- [prefer-format-macro-over-string-push](prefer-format-macro-over-string-push.md) — the mirror trade on `String`s:
  clarity first, allocation tricks only where they earn their keep

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer>

- rust-analyzer — docs/book/src/contributing/style.md § Avoid Allocations
  ("Premature Pessimization"): "Don't allocate a `Vec` where an iterator would
  do, don't allocate strings needlessly"; the GOOD/BAD pair of
  `split_ascii_whitespace().collect_tuple()` versus `collect::<Vec<_>>()` plus a
  length check; rationale "not allocating is almost always faster"
- rust-analyzer — docs/book/src/contributing/style.md § Turbofish: when a
  collect does happen, ascribe the result type up front ("having the result type
  specified up-front helps with understanding what a chain of iterator methods
  is doing") — the guide targets gratuitous collections, not collections as such
- rust-analyzer — docs/book/src/contributing/style.md § Helper Variables: "Extra
  variables help during debugging, they make it easy to print/view important
  intermediate results" — the license the `Use when / avoid when` section quotes
