<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/iterator-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Iterator in Rust — not a pattern to port but a language trait: implement `Iterator` with `next` alone and the whole adapter stack arrives free

> TL;DR: the Gang of Four's (GoF) Iterator exists because their languages had no
> first-class traversal abstraction; Rust *is* that abstraction —
> `std::iter::Iterator` with one required method, `for`-loop desugaring, and
> lazy combinators — so the pattern reduces to `impl Iterator` for custom
> traversals, and inventing any private `Iterator` interface is the
> anti-pattern.

## The pattern (OOP origin)

### Intent

Provide a way to access the elements of an aggregate object sequentially without
exposing its underlying representation.[^1]

### Motivation

A collection may store its contents as a list, a tree, a hash table — clients
that merely want to walk it should not be welded to that choice. Put the
traversal in a separate Iterator object (position, `next_item`, `is_done`), give
each aggregate a creator for it, and the same client code walks any
structure.[^1] In C++ and Java the pattern became the language's own `for`; in
languages without one, teams wrote a fresh iterator interface per codebase.

### Structure

```text
   +-----------+  create  +--------------------+
   | Aggregate |--------->|      Iterator      |  abstract
   |           |          |  + first()         |
   |           |          |  + next()          |
   |           |          |  + is_done()       |
   +-----------+          |  + current_item()  |
        ^                 +--------------------+
        | implements             ^ implements
   +----------+                 |
   | Concrete |--------->+--------------------+
   | Aggregate|  creates | ConcreteIterator   |  holds position,
   +----------+          +--------------------+  knows the layout
```

### Consequences

Uniform traversal over heterogeneous collections, and varied traversals
(forward, filtered) over one collection. The cost GoF could not avoid: an
iterator interface per language ecosystem, hand-written, with no shared
combinator vocabulary — every codebase reinvents `hasNext`/`next`.[^1]

## The Rust rendering

Rust skipped the reinvention stage: `Iterator` is a standard-library trait with
an associated `Item` type and exactly one required method, `next`, returning
`Option<Item>` — `None` is the end of the sequence, so GoF's
`is_done()/current_item()` pair — the end sentinel and the value — collapses
into the return value.[^4] Implementing it grants the full lazy combinator
library (`map`, `filter`, `fold`, `zip`, …) for free, and `for` loops are syntax
for `IntoIterator::into_iter` plus `next`. Design-patterns-rust's verdict is
flat: the recommended way to define a custom iterator *is* the standard trait —
"the example doesn't contain a synthetic iterator interface" — with `iter` as
the de facto method name on the collection.[^2] Williams's calculator history
iterator (and its reverse twin) is the same `impl Iterator`, hand-indexed over a
slice.[^3]

A streaming FASTQ parser shows why the trait is the right shape for real
traversal: four-line records, lazily, no intermediate `Vec` of reads.

```rust,warn
// A FASTQ record is four lines: @name, sequence, +, quality.
// This iterator walks raw bytes, yielding one sequence per record, and
// stops cleanly at a malformed tail instead of panicking.
struct Records<'a> {
    raw: &'a [u8],
    pos: usize,
}

impl<'a> Records<'a> {
    fn new(raw: &'a [u8]) -> Self {
        Self { raw, pos: 0 }
    }

    fn line(&mut self) -> Option<&'a str> {
        let rest: &'a [u8] = &self.raw[self.pos..];
        let end = rest.iter().position(|byte| *byte == b'\n')?;
        self.pos += end + 1;
        std::str::from_utf8(&rest[..end]).ok()
    }
}

impl<'a> Iterator for Records<'a> {
    type Item = &'a str;

    fn next(&mut self) -> Option<Self::Item> {
        let name = self.line()?;
        if !name.starts_with('@') {
            return None;
        }
        let seq = self.line()?;
        let separator = self.line()?;
        if !separator.starts_with('+') {
            return None;
        }
        let quality = self.line()?;
        (quality.len() == seq.len()).then_some(seq)
    }
}

fn main() {
    let raw = b"@read1\nACGTNNAC\n+\nIIIIIIII\n\
                @read2\nACGTACGT\n+\nIIIIIIII\n\
                @truncated\nACG\n";

    // Laziness and combinators come with the trait, zero extra code:
    let total = Records::new(raw).count();
    let clean: Vec<&str> = Records::new(raw)
        .filter(|seq| !seq.contains('N'))
        .collect();

    assert_eq!(total, 2);
    assert_eq!(clean, ["ACGTACGT"]);
    println!("records streamed lazily; the truncated tail ended the iterator");
}
```

Why the rendering takes this shape: the pattern's goal — traverse without
exposing the representation — is exactly what a trait object boundary or a
generic `I: Iterator` gives, and `Option<Item>` makes *exhaustion* part of the
type instead of a protocol the caller must remember. Because the language
standardized on one interface, a custom iterator is not a parallel hierarchy
(GoF's `Aggregate`/`Iterator` pair) but a single `impl` sitting next to the
collection.

## When it earns its keep

- Any custom traversal a slice index cannot express: streaming file records,
  tree walks, merge joins, generated data — `impl Iterator` over a cursor struct
  is the idiomatic rendering, exactly as design-patterns-rust's collection
  example.[^2] [^3]
- Combinator pipelines: once `next` exists, `fold`/`flat_map`/`take_while` are
  written once for all of Rust, including your type.
- Laziness with early exit: `find`, `any`, and `?`-style consumption stop at the
  first match; nothing materializes past it.

## When the language ate it

- The interface itself. GoF's `first/next/is_done/current_item` protocol is
  `next() -> Option<Item>`; a private `MyIterator` trait with `has_next` is a
  crate unto itself that composes with nothing — the one place this pattern's
  port is actively wrong. See [implement-std-iterator-trait](../../../rust-review/references/idioms/implement-std-iterator-trait.md).
- The Aggregate/Iterator pairing: a collection is "iterable" by implementing
  `IntoIterator` for `&C`, `&mut C`, and `C` behind the conventional
  `iter`/`iter_mut`/`into_iter` trio — the de facto naming standard
  design-patterns-rust also follows.[^2]

```rust,warn
struct ReadSet {
    ids: Vec<u32>,
}

impl ReadSet {
    fn new(ids: Vec<u32>) -> Self {
        Self { ids }
    }

    fn iter(&self) -> std::slice::Iter<'_, u32> {
        self.ids.iter()
    }

    fn iter_mut(&mut self) -> std::slice::IterMut<'_, u32> {
        self.ids.iter_mut()
    }
}

// The three `IntoIterator` impls make `for` work in all three moods.
impl<'a> IntoIterator for &'a ReadSet {
    type Item = &'a u32;
    type IntoIter = std::slice::Iter<'a, u32>;

    fn into_iter(self) -> Self::IntoIter {
        self.iter()
    }
}

impl<'a> IntoIterator for &'a mut ReadSet {
    type Item = &'a mut u32;
    type IntoIter = std::slice::IterMut<'a, u32>;

    fn into_iter(self) -> Self::IntoIter {
        self.iter_mut()
    }
}

impl IntoIterator for ReadSet {
    type Item = u32;
    type IntoIter = std::vec::IntoIter<u32>;

    fn into_iter(self) -> Self::IntoIter {
        self.ids.into_iter()
    }
}

fn main() {
    let mut reads = ReadSet::new(vec![7, 12, 3]);

    let sum_ref: u32 = reads.iter().sum();
    // `&mut ReadSet` drives `for` through its `IntoIterator` impl, which
    // delegates to the inherent `iter_mut`.
    for id in &mut reads {
        *id += 1;
    }
    let moved: Vec<u32> = reads.into_iter().collect();

    assert_eq!(sum_ref, 22);
    assert_eq!(moved, [8, 13, 4]);
    println!("&c, &mut c, and c all drive `for` — the trio, not a custom protocol");
}
```

- Traversal *operations* over closed tree shapes: when the type set is an enum
  you own, `match` (possibly folded into a `fold_*` trait) often beats an
  iterator object entirely.

## Related

- [implement-std-iterator-trait](../../../rust-review/references/idioms/implement-std-iterator-trait.md) — the write-time rule: one `impl Iterator`,
  never a private traversal interface

- [implement-iterator-trio-for-collections](../../../rust-review/references/idioms/implement-iterator-trio-for-collections.md) — `iter`/`iter_mut`/`into_iter`
  and the three `IntoIterator` impls

- [prefer-iterator-adapters-over-loops](../../../rust-review/references/idioms/prefer-iterator-adapters-over-loops.md) — how to *use* what the trait grants

- [treat-option-as-zero-or-one-iterator](../../../rust-review/references/idioms/treat-option-as-zero-or-one-iterator.md) — `Option` as an `IntoIterator`, the
  same unification taken further

- [visitor-in-rust](visitor-in-rust.md) — the other way to walk a structure: operations dispatched
  by node kind

- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — the cleanest case in the corpus:
  the language feature *is* the rendering

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, hide-the-representation motivation, Iterator/Aggregate structure,
    per-ecosystem hand-written interfaces as the historical cost.)

[^2]: RefactoringGuru/design-patterns-rust — `behavioral/iterator`: standard
    iterators over collections, a custom `UserCollection` whose `iter` naming
    follows Rust convention, and the statement that the recommended
    custom-iterator route *is* the standard `Iterator` trait with `next` as the
    only required method:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/behavioral/iterator>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch8 —
    `ch8/correct-calculator/src/iterator.rs`: forward and reverse history
    iterators over a slice of calculations, both plain `impl Iterator`. Repo
    (MIT), ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^4]: The Rust Standard Library — `Iterator` ("conversion traits"; a trait for
    iterators yielding successive values, where implementing `next` provides the
    rest of the trait's methods) and `IntoIterator` (the `for`-loop desugaring):
    <https://doc.rust-lang.org/std/iter/trait.Iterator.html>,
    <https://doc.rust-lang.org/std/iter/trait.IntoIterator.html>.
