<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/reuse-accumulator-in-recursion.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Pass an accumulator through recursion instead of concatenating fresh collections

> TL;DR: a recursive function that gathers results takes the collection as its
> first argument and writes into it; returning a fresh collection per call
> re-copies every element once per level of the stack.

## Use when / avoid when

Use an accumulator when:

- Recursion computes a set or list of things over a graph or tree — the
  rust-analyzer style guide's `reachable_nodes` — and every element ends in one
  output collection: the public function allocates it once, a private worker
  takes `&mut` to it first and recurses.
- The traversal may revisit nodes: the shared collection doubles as the visited
  guard (`set.insert(x)` answers "seen it"), which a per-call collection cannot
  provide.
- The recursion nests deep or the output is large — the copying and the
  per-level allocation scale with both.

Returning a fresh collection is fine when:

- Each level *transforms* what the children returned rather than just merging it
  (map/filter over a tree): there is nothing to thread through.
- The output is genuinely per-branch — the branches' results never merge — or
  the recursion is small and pure-return reads clearer; the rule is about cost
  you can see, not a ban on returning values.

## Idiomatic

```rust
use std::collections::HashSet;

// The guide's shape: the public fn owns the one allocation; the worker
// takes the accumulator first (context parameter) and writes each node
// exactly once. The insert-check makes revisits free and cycles safe.
pub fn reachable(graph: &[Vec<usize>], start: usize) -> HashSet<usize> {
    let mut seen = HashSet::new();
    go(&mut seen, graph, start);
    seen
}

fn go(seen: &mut HashSet<usize>, graph: &[Vec<usize>], node: usize) {
    if !seen.insert(node) {
        return;
    }
    for &next in &graph[node] {
        go(seen, graph, next);
    }
}

fn main() {
    // 0 -> 1, 2;  1 -> 3;  2 -> 4  (a tree)
    let graph = vec![vec![1, 2], vec![3], vec![4], vec![], vec![]];
    assert_eq!(reachable(&graph, 0), HashSet::from([0, 1, 2, 3, 4]));
    assert_eq!(reachable(&graph, 2), HashSet::from([2, 4]));
}
```

## Non-idiomatic

```rust
use std::collections::HashSet;

// The guide's BAD example: each call mints a fresh set, then copies every
// child's entire set upward into the parent's. Only terminates because the
// input is acyclic — a per-call set can serve as no one's visited guard.
pub fn reachable(graph: &[Vec<usize>], node: usize) -> HashSet<usize> {
    let mut res = HashSet::new();
    res.insert(node);
    for &child in &graph[node] {
        res.extend(reachable(graph, child));
    }
    res
}

fn main() {
    // 0 -> 1, 2;  1 -> 3;  2 -> 4  (a tree)
    let graph = vec![vec![1, 2], vec![3], vec![4], vec![], vec![]];
    assert_eq!(reachable(&graph, 0), HashSet::from([0, 1, 2, 3, 4]));
    assert_eq!(reachable(&graph, 2), HashSet::from([2, 4]));
}
```

Worse: every element is re-inserted into a new set once per ancestor between it
and the root — O(n · depth) element moves against the accumulator's O(n) — and
each level allocates and frees a whole collection just to hand its contents to
the caller for merging. Shared substructure compounds it: with a DAG the
children's subtrees are recomputed from scratch per parent, and a cycle makes
the fresh-set version recurse forever, because the set that could say "already
visited" is local to each call. The accumulator version is the same recursion
with the argument order the guide states flatly — "Accumulator goes first in the
list of arguments" — and its rationale just as flatly: "re-use allocations,
accumulator style is more concise for complex cases." This is a large-codebase
specimen speaking, not a standard, but the cost model is general; where
returning wins — pure transforms, non-merging branches, tiny trees — it is
listed above, and even a parallel recursion that returns per-branch vectors
merges once at the join instead of once per level.

## Related

- [avoid-intermediate-collections](avoid-intermediate-collections.md) — the sibling rule in the same guide:
  outside recursion, don't materialize what an iterator can consume
- [prefer-iterator-adapters-over-loops](prefer-iterator-adapters-over-loops.md) — the same "write once, flow through"
  economy on the non-recursive side of the codebase
- [context-parameters-first](context-parameters-first.md) — the argument convention this rule instantiates:
  what is threaded unchanged goes first
- [implement-fromiterator-and-extend](implement-fromiterator-and-extend.md) — `extend` is the merging vocabulary the
  BAD shape overuses; this note decides how often merging runs at all

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer>

- rust-analyzer — docs/book/src/contributing/style.md § Avoid Intermediate
  Collections: "When writing a recursive function to compute a sets of things,
  use an accumulator parameter instead of returning a fresh collection.
  Accumulator goes first in the list of arguments."; GOOD `reachable_nodes` with
  `go(&mut res, node)` versus BAD `res.extend(reachable_nodes(n))`; rationale
  "re-use allocations, accumulator style is more concise for complex cases"
