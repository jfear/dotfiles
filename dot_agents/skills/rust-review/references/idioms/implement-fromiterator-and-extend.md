<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/implement-fromiterator-and-extend.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Implement `FromIterator` and `Extend` on collection-like types

> TL;DR: a custom collection that implements `FromIterator` (build from an
> iterator) and `Extend` (grow from an iterator) plugs into `collect`,
> `partition`, and `unzip` (the latter two also want `Default`); without them,
> every caller rewrites your constructor as a loop.

## Use when / avoid when

Use when:

- Your type stores many items behind its own semantics — a wrapper over
  `Vec`/`HashMap`, a ring buffer, an arena, a tree — and callers will naturally
  want to build it from or feed iterators to it.
- You want the std method trio `collect`, `partition`, and `unzip` (split an
  iterator of pairs into two collections) to accept it: `collect` is written
  against `FromIterator`, while `partition` and `unzip` need `Default + Extend`.
- Generic sink code takes `&mut impl Extend<Item>` — with the impls, your
  collection slots in exactly where `Vec` does.

Avoid when:

- The type is not a collection — a config struct, a handle, one value wearing a
  wrapper: `FromIterator` advertises collection semantics it cannot keep.
- Growth is not a plain sequence of appends (costly rebuild, dedup, ordering
  invariants): you can still implement the traits, but route them through the
  same maintained `push` path, or leave the traits off and say "insert via
  `push`, deliberately" — a `collect` that quietly breaks an invariant is worse
  than no `collect`.
- You already are an `Iterator`, not a destination: what you owe callers is
  [implement-std-iterator-trait](implement-std-iterator-trait.md), not this pair.

## Idiomatic

```rust,run
#[derive(Debug, Default, PartialEq)]
struct Log {
    lines: Vec<String>,
}

// Build a new collection from an iterator: `collect::<Log>()` now compiles.
impl FromIterator<String> for Log {
    fn from_iter<I: IntoIterator<Item = String>>(iter: I) -> Self {
        Self {
            lines: iter.into_iter().collect(),
        }
    }
}

// Grow an existing collection from an iterator.
impl Extend<String> for Log {
    fn extend<I: IntoIterator<Item = String>>(&mut self, iter: I) {
        self.lines.extend(iter);
    }
}

fn main() {
    let mut log: Log = ["boot ok".to_string()].into_iter().collect();
    log.extend(["ERROR disk".to_string(), "shutdown".to_string()]);
    assert_eq!(log.lines.len(), 3);

    // `partition` needed nothing beyond `Default` plus the `Extend` above.
    let (errors, rest): (Log, Log) = log
        .lines
        .into_iter()
        .partition(|line| line.starts_with("ERROR"));
    assert_eq!(errors.lines, ["ERROR disk".to_string()]);
    assert_eq!(rest.lines.len(), 2);
    println!("{} error lines: {:?}", errors.lines.len(), errors);
}
```

## Non-idiomatic

```rust
#[derive(Debug)]
struct Log {
    lines: Vec<String>,
}

impl Log {
    fn new() -> Self {
        Self { lines: Vec::new() }
    }
    fn push(&mut self, line: String) {
        self.lines.push(line);
    }
}

fn main() {
    // Construction from an iterator is now every caller's hand-written loop.
    let source = ["boot ok".to_string(), "ERROR disk".to_string()];
    let mut log = Log::new();
    for line in source {
        log.push(line);
    }
    assert_eq!(log.lines.len(), 2);

    // Splitting means duplicating the loop with two arms.
    let mut errors = Log::new();
    let mut rest = Log::new();
    for line in log.lines {
        if line.starts_with("ERROR") {
            errors.push(line);
        } else {
            rest.push(line);
        }
    }
    assert_eq!(errors.lines.len(), 1);
    println!("{} error lines", errors.lines.len());
}
```

Worse: `source.into_iter().collect::<Log>()` will not compile — `Log` does not
satisfy `FromIterator<String>` — so building and merging are hand-written loops
at every call site, and the two-armed split loop above is what one `partition`
call would have said. The std methods C-COLLECT names — `collect`, `partition`,
`unzip` — are each written once against these traits, so skipping the impls
silently exiles the type from all three, along with the ecosystem sinks and
adapters that follow std's vocabulary. `Vec` implements both traits; anything
callers can do with a `Vec` behind your wrapper, they cannot do with your
wrapper. The duplicated loops also drift: one caller drops the `else` arm,
another changes the predicate, and the split rule silently diverges per call
site.

## Related

- [implement-iterator-trio-for-collections](implement-iterator-trio-for-collections.md) — the other half of the collection
  handshake: `IntoIterator` over `&`, `&mut`, and owned
- [implement-std-iterator-trait](implement-std-iterator-trait.md) — a custom iterator is what feeds `collect`
  into these impls
- [treat-option-as-zero-or-one-iterator](treat-option-as-zero-or-one-iterator.md) — `Option` as a 0-or-1 iterator only
  lands inside your type through `Extend`
- [derive-common-traits-on-data-types](derive-common-traits-on-data-types.md) — the same eager-impls argument:
  `partition` quietly requires `Default` alongside `Extend`

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- api-guidelines — src/interoperability.md (C-COLLECT): `FromIterator` creates a
  new collection from an iterator, `Extend` adds items onto an existing one;
  together they enable `collect`, `partition`, and `unzip`; `Vec<T>` implements
  both
