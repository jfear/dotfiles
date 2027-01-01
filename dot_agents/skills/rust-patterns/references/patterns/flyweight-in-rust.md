<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/flyweight-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Flyweight in Rust — genuine but parochial: `Rc`-intern the shared immutable part, and only after a profile asks *(contested)*

> TL;DR: Flyweight works in Rust exactly as the Gang of Four (GoF) describe — an
> opaque cache of canonical shared values (one copy per distinct value) behind a
> stable API — but the sources fall out over its standing: a pattern-book
> showcase with a measured 100,000-object win versus a language whose everyday
> sharing primitives (`Rc`, `Arc`, `Cow`, `'static`, `Copy` enums) make it a
> rare deliberate optimization rather than an architectural choice.

## The pattern (OOP origin)

### Intent

Use sharing to support large numbers of fine-grained objects efficiently.[^1]

### Motivation

A graphics program wants a tree per pixel-ish location in a forest: each tree
stores coordinates (small, unique) but also species, color, and texture data
(large, almost always one of a handful of kinds). Storing the big part per
object is waste; Flyweight splits state into *intrinsic* (shared, immutable,
stored once) and *extrinsic* (per-instance, passed in at use), with a factory
handing out the one canonical copy of each intrinsic value.[^1] [^2]

### Structure

```text
  +------------------+      asks for      +--------------------+
  |     Client       |------------------> | FlyweightFactory   |
  | (holds+passes    |                    | - pool of shared   |
  |  extrinsic       |                    +--------------------+
  |   state)         |                       ^ canonical one
  +------------------+                       | copy per kind
        | uses                               |
        v            +------------------+    |
  +------------------+   Concrete       |----+
  | extrinsic state  |   Flyweight      |  intrinsic state:
  |  (x, y)          |  + operation()   |  immutable, shared
  +------------------+  (extrinsic in)  |
                     +------------------+
```

### Consequences

Memory for N objects collapses to (per-instance state) + (number of *distinct*
shared kinds). The price: resolution cost per lookup, lifetimes of the shared
pool, and GoF's warning that savings only appear when objects are numerous, the
shared part is large, and deduplication overhead doesn't eat the gain — a
conditional GoF themselves spell out.[^1]

## The Rust rendering

Design-patterns-rust renders Flyweight as what it functionally is: a private
interning cache tucked behind a stable, facade-shaped public API.[^2] The cache
is a `HashSet<Rc<TreeKind>>` — the set guarantees one canonical copy per
distinct kind, the `Rc` lets each `Tree` hold a pointer instead of cloning the
payload — and the interning kind must derive `Eq`, `PartialEq`, and `Hash` to
enter the set.[^2] `Rc::clone` bumps a reference count rather than copying the
kind,[^3] and `Rc::ptr_eq` afterwards proves two trees really share. The public
`plant_tree` signature never changes: the pattern is invisible from outside,
which is the point — without a frozen signature, the honest advice is simply to
pass the common part down from the top.

Interning read-group metadata for a sequencing library — thousands of read
records, a handful of runs:

```rust,warn
use std::collections::HashSet;
use std::rc::Rc;

// The intrinsic part: heavy, immutable, few distinct values.
// Eq + Hash so the cache can deduplicate it.
#[derive(PartialEq, Eq, Hash)]
struct ReadGroup {
    name: String,
    platform: String,
    reference: String,
}

// The extrinsic part stays per-instance; the shared part is a pointer.
struct Read {
    id: u64,
    group: Rc<ReadGroup>,
}

#[derive(Default)]
struct Library {
    cache: HashSet<Rc<ReadGroup>>,
    reads: Vec<Read>,
}

impl Library {
    /// Public API stable across the optimization — the cache
    /// is an implementation detail behind this one method.
    fn add_read(&mut self, id: u64, group: ReadGroup) {
        let candidate = Rc::new(group);
        self.cache.insert(candidate.clone());
        let canonical = self.cache.get(&candidate).unwrap().clone();
        self.reads.push(Read { id, group: canonical });
    }

    fn cache_len(&self) -> usize {
        self.cache.len()
    }
}

fn main() {
    let mut lib = Library::default();
    for id in 0..500u64 {
        let group = ReadGroup {
            name: "run-A".into(),
            platform: "illumina".into(),
            reference: "GRCh38".into(),
        };
        lib.add_read(id, group);
    }
    lib.add_read(
        999,
        ReadGroup {
            name: "run-B".into(),
            platform: "nanopore".into(),
            reference: "GRCh38".into(),
        },
    );

    // 501 reads, two group objects — and the sharing is provable.
    assert_eq!(lib.cache_len(), 2);
    assert_eq!(lib.reads[500].id, 999);
    assert!(Rc::ptr_eq(&lib.reads[0].group, &lib.reads[499].group));
    assert!(!Rc::ptr_eq(&lib.reads[0].group, &lib.reads[500].group));
    println!("501 reads carry 2 ReadGroup allocations, not 501");
}
```

Why the rendering takes this shape: `Rc` is the pattern's "shared pointer" made
honest — the sharing is visible in the type and its refcount discipline rather
than hidden behind a factory returning raw references. The write-time rule,
including when *not* to intern, is [intern-shared-immutable-state-with-rc](../../../rust-review/references/idioms/intern-shared-immutable-state-with-rc.md).

*(contested)* **Position one — a real structural pattern with real, measured
wins.** Design-patterns-rust's forest is the evidence pitch: 100,000 `Tree`s of
2 kinds cost about 1.7 MB against roughly 4.5 MB unshared, with the cache a
swappable implementation detail (hash set, FIFO, vector) behind an API that
callers cannot see.[^2]

**Position two — Rust makes it rarely worth naming.** The language's default
vocabulary already *is* sharing: `Rc`/`Arc` for shared ownership, `Cow` for
clone-only-on-write, `'static` tables, and data-less `Copy` enums — so the GoF
scenario ("huge numbers of fine-grained objects each carrying a fat tail")
mostly dissolves before a factory is needed. Where the shape genuinely appears
in the ecosystem it hides inside implementations rather than in architecture:
one long-running community assessment of pattern relevance in Rust singles out
exactly this internal role — "the standard library utilizes the Private
Implementation (PIMPL/Flyweight) pattern extensively, for hiding OS-specific
details in otherwise cross-platform abstractions such as `Path`".[^4] On this
reading Flyweight is a profiling result — apply `Rc` after the profile blames
duplicated payload, per the avoid-list in
[intern-shared-immutable-state-with-rc](../../../rust-review/references/idioms/intern-shared-immutable-state-with-rc.md) — not a diagram you reach for up
front.

## When it earns its keep

- Bulk identical heavy state across many instances — tree kinds, glyph
  definitions, parsed headers, reference metadata — and the per-instance part is
  small compared to it.[^1] [^2]
- The memory layout must change without changing a frozen public API: the cache
  is precisely the part callers never see.[^2]
- You want pointer identity as a feature: after interning, `Rc::ptr_eq` is a
  constant-time equality test on the shared kind.

## When the language ate it

The factory ceremony mostly. If the shared part has no per-instance data to
begin with, there is nothing to manage: `Copy` enums are canonical values by
construction, and a `static` table is one copy everyone reads. And when only
*some* instances share, `Cow` defers the decision until a write actually happens
([use-cow-to-clone-only-on-write](../../../rust-review/references/idioms/use-cow-to-clone-only-on-write.md)). The everyday shapes:

```rust
// No factory needed for values that carry no per-instance data:
// every Base value is, trivially, the canonical Base value.
#[derive(Clone, Copy, PartialEq, Eq)]
enum Base {
    A,
    C,
    G,
    T,
    N,
}

// And one shared table beats one copy per reader.
static QUAL_BINS: [u8; 4] = [10, 20, 30, 40];

fn bin(q: u8) -> usize {
    QUAL_BINS.iter().position(|&edge| q < edge).unwrap_or(QUAL_BINS.len())
}

fn main() {
    let read = [Base::A, Base::G, Base::N, Base::N];
    assert_eq!(read.iter().filter(|&&b| b == Base::N).count(), 2);
    assert_eq!(bin(5), 0);
    assert_eq!(bin(25), 2);
    assert_eq!(bin(99), 4);
    println!("share-by-construction: no flyweight machinery required");
}
```

The residue GoF would still recognize — huge N, fat shared tail, frozen API — is
the `Rc`-cache above, single-threaded as written; cross-thread sharing swaps
`Rc` for `Arc`, and the unbounded cache is yours to bound.[^2]

## Related

- [intern-shared-immutable-state-with-rc](../../../rust-review/references/idioms/intern-shared-immutable-state-with-rc.md) — the write-time rule: intern bulk
  immutable state behind an `Rc` cache, with the avoid-list
- [use-cow-to-clone-only-on-write](../../../rust-review/references/idioms/use-cow-to-clone-only-on-write.md) — the lazy middle path: share until the
  first mutation, then copy
- [facade-in-rust](facade-in-rust.md) — the flyweight's cache is hidden behind a facade-shaped
  API by construction[^2]
- [composite-in-rust](composite-in-rust.md) — the same forest-shaped data, viewed as a tree pattern
  instead of a memory pattern
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — the sharing primitives are the
  language features eating this pattern's territory

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, intrinsic/extrinsic state split, forest-graphics motivation and the
    savings-are-conditional consequences.)

[^2]: RefactoringGuru/design-patterns-rust — `structural/flyweight`: forest
    rendering with `cache: HashSet<Rc<TreeKind>>`, the ~1.7 MB vs ~4.5 MB memory
    comparison at 100,000 trees, `Eq`/`Hash` requirement for cache keys, the
    cache swappable and hidden behind the public `plant_tree` API:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/structural/flyweight>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Rust std docs — `Rc`: cloning a `Rc<T>` increments a reference count
    rather than cloning the underlying value:
    <https://doc.rust-lang.org/std/rc/struct.Rc.html>.

[^4]: users.rust-lang.org, "Which Design Patterns are relevant to Rust" (post by
    H2CO3): the standard library uses the PIMPL/Flyweight approach internally to
    hide OS-specific details behind cross-platform abstractions such as `Path`:
    <https://users.rust-lang.org/t/which-design-patterns-are-relevant-to-rust/74752>.
