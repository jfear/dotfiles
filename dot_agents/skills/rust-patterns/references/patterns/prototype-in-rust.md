<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/prototype-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Prototype in Rust — absorbed into the language: `Clone` is the derived prototype, and what is left is a depth question

> TL;DR: Prototype stops being a design decision the moment the compiler derives
> it — `#[derive(Clone)]` gives any struct a copy-me operation — so the
> remaining Rust questions are what a clone shares (`Rc` clones shallow) and,
> for trees, whether to copy-and-modify or rebuild, which the local sources
> answer differently.

## The pattern (OOP origin)

### Intent

Specify the kinds of objects to create using prototypical instances, and create
new objects by copying the prototype.[^1]

### Motivation

Class hierarchies that exist only to instantiate a handful of configured
varieties are avoidable; instead keep a few fully-configured instances —
prototypes — register them, and hand out `clone()`s: clients add varieties at
runtime without a line of subclassing, and copying an already-built object
avoids repeating expensive initialization.[^1]

### Structure

```text
   +---------------------------+          +-------------------------+
   | Prototype  («abstract»)   |          |         Client          |
   +---------------------------+          +-------------------------+
   | + clone(): Prototype      |<·········| + makeObject():         |
   +---------------------------+          |     prototype.clone()   |
            ^                             +-------------------------+
    +-------+--------+                          · holds & requests
    |                |                          a prototype
+------------+  +------------+
| Concrete   |  | Concrete   |     cloning is polymorphic: the
| Prototype1 |  | Prototype2 |     Client never names a class
+------------+  +------------+
```

### Consequences

Runtime-configurable object kinds, no creation vocabulary in the class graph,
and per-subclass clone logic (subclassing `clone` to deep-copy internals). GoF
(Gang of Four) flags the trap in the same breath: defining `Clone` correctly is
the hard part — shallow copy silently aliases nested objects, deep copy silently
costs.[^1]

## The Rust rendering

Rust answers the pattern head-on: `Clone` is a language trait and
`#[derive(Clone)]` writes the clone hook for any struct whose fields are
`Clone`. Rendering.Guru's verdict for Prototype is exactly this — the standard
`Clone` implementation "makes Prototype easy and seamless to use", and the whole
example is `let mut circle2 = circle1.clone();` followed by a field tweak.[^2]
The pattern's *client* half — copy a configured instance, then specialize it —
is ordinary Rust; below, a base `Alignment` is cloned and its start position
lifted:

```rust,warn
#[derive(Clone, Debug, PartialEq)]
struct Alignment {
    reference: String,
    start: u64,
    mapq: u8,
}

fn main() {
    let base = Alignment {
        reference: String::from("chr1"),
        start: 1_000,
        mapq: 60,
    };

    // The pattern in one line: copy the prototype, specialize the copy.
    let mut lifted = base.clone();
    lifted.start = 2_050;

    assert_eq!(
        base,
        Alignment {
            reference: String::from("chr1"),
            start: 1_000,
            mapq: 60,
        }
    ); // the original is untouched
    assert_eq!(lifted.reference, base.reference); // copy kept every other field
    assert_eq!(lifted.start, 2_050);
    println!("base: {base:?} / lifted: {lifted:?}");
}
```

Two corners keep real GoF machinery alive. First, `Clone` is not object-safe —
it cannot be called on a `dyn` trait object, because `clone` returns `Self` — so
copying through one needs the pattern's own shape back: a `clone_box` hook on
the trait, each impl forwarding to its concrete `Clone`.[^6] That is GoF's
"polymorphic clone" diagram, drawn in `Box`:

```rust,warn
trait Locus {
    fn describe(&self) -> String;

    // Clone is not object-safe, so polymorphic copying needs its own
    // clone hook — GoF's Prototype structure, reassembled in Box.
    fn clone_box(&self) -> Box<dyn Locus>;
}

struct Exon {
    gene: String,
}

struct Promoter {
    gene: String,
}

impl Locus for Exon {
    fn describe(&self) -> String {
        format!("exon of {}", self.gene)
    }

    fn clone_box(&self) -> Box<dyn Locus> {
        Box::new(Exon {
            gene: self.gene.clone(),
        })
    }
}

impl Locus for Promoter {
    fn describe(&self) -> String {
        format!("promoter of {}", self.gene)
    }

    fn clone_box(&self) -> Box<dyn Locus> {
        Box::new(Promoter {
            gene: self.gene.clone(),
        })
    }
}

fn main() {
    let prototypes: Vec<Box<dyn Locus>> = vec![
        Box::new(Exon {
            gene: String::from("BRCA1"),
        }),
        Box::new(Promoter {
            gene: String::from("EGFR"),
        }),
    ];

    // Registry-and-clone, the GoF flow: hand out copies without naming a class.
    let catalog: Vec<Box<dyn Locus>> = prototypes.iter().map(|p| p.clone_box()).collect();
    assert_eq!(catalog.len(), 2);
    assert_eq!(catalog[1].describe(), "promoter of EGFR");
    println!("{} and {}", catalog[0].describe(), catalog[1].describe());
}
```

Second, GoF's shallow/deep trap migrated intact: `Rc`/`Arc` implement `Clone` by
bumping a reference count, so cloning a value that holds them copies the shell
and **shares the interior** — the aliased-nested-object bug GoF warns about is a
language property here, not a `clone()`-authoring mistake.[^3]

### Copy-and-modify vs rebuild *(contested)*

For tree-shaped data the local sources split on whether clone-based prototyping
is the right "copy then specialize" mechanism at all. One position is
Rendering.Guru's: `Clone` makes Prototype seamless, so the pattern is simply
available everywhere.[^2] The Community book instead recommends rebuilding — a
`fold_*` trait whose traversal constructs a **new** tree, because the functional
style suits Rust's "preference for immutability", and because `Box` nodes that a
fold does not change can be reused rather than copied wholesale.[^4] The
disagreement is real but bounded: for flat values `clone` is the prototype with
no downside; for large owned trees, fold-rebuilding avoids duplicating untouched
subtrees, and [rebuild-structures-with-fold-trait](../../../rust-review/references/idioms/rebuild-structures-with-fold-trait.md) keeps that flag planted.

## When it earns its keep

- Configured templates: a default request, row, or layout that gets cloned and
  tweaked per use — cheaper to read than re-spelling every field.
- Snapshot-before-mutate: `let backup = state.clone();` is prototype doing
  memento's job until serialization is needed
  ([snapshot-state-with-serialize](../../../rust-review/references/idioms/snapshot-state-with-serialize.md)).
- Polymorphic collections of objects that must be handed out as copies: the
  `clone_box` shape above is the only way through `dyn`.
- Hot loops that rebuild the same-shaped value: `Clone::clone_from` reuses the
  destination's allocations instead of reallocating on every copy.[^5]

## When the language ate it

The pattern's creation-vocabulary half — runtime prototype registries, cloning
by erased type, "specify kinds by instances instead of classes" — dissolves in a
language where the compiler already knows every type: you clone concrete values,
and generic code gets copying with the `Clone` bound, not with a registry.
Configured-but-not-cloned construction goes through `Default` and struct-update
syntax instead. What no language feature eats is the *depth* question: whether
`clone` copies or shares (with `Rc`/`Arc` internals) stays a design decision —
see [intern-shared-immutable-state-with-rc](../../../rust-review/references/idioms/intern-shared-immutable-state-with-rc.md) for choosing sharing on purpose.

## Related

- [rebuild-structures-with-fold-trait](../../../rust-review/references/idioms/rebuild-structures-with-fold-trait.md) — the other position: rebuild trees
  instead of cloning-and-modifying
- [intern-shared-immutable-state-with-rc](../../../rust-review/references/idioms/intern-shared-immutable-state-with-rc.md) — when to share rather than
  prototype-copy
- [use-visitor-only-for-open-type-sets](../../../rust-review/references/idioms/use-visitor-only-for-open-type-sets.md) — the walk that neither copies nor
  rebuilds
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — the purest absorption case: the
  feature *is* the pattern
- [singleton-in-rust](singleton-in-rust.md) — another creational pattern whose "one true instance"
  framing Rust redirects

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, prototype-registry motivation, shallow-vs-deep warning.)

[^2]: RefactoringGuru/design-patterns-rust — `creational/prototype` README and
    `main.rs`: the standard `Clone` implementation makes Prototype "easy and
    seamless to use"; the worked example is a `#[derive(Clone)]` circle copied
    and tweaked:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/creational/prototype>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Rust std docs — `Rc<T>`: cloning an `Rc` "creates another pointer to the
    same allocation, increasing the strong reference count" rather than
    deep-copying the data, so clones share the interior:
    <https://doc.rust-lang.org/std/rc/struct.Rc.html>.

[^4]: rust-unofficial. *Patterns* — "Fold": rebuild a new data structure by
    folding; the functional approach is "common in Rust, mostly due to the
    preference for immutability", and `Box` folding reuses unchanged nodes:
    <https://rust-unofficial.github.io/patterns/patterns/creational/fold.html>
    (MPL-2.0).

[^5]: Rust std docs — `Clone::clone_from`: "performs copy-assignment from
    `source`", the reuse-allocations fast path of `clone` followed by
    assignment:
    <https://doc.rust-lang.org/std/clone/trait.Clone.html#tymethod.clone_from>.

[^6]: Rust std docs — `Clone` is not dyn-compatible ("object-safe") because
    `clone` returns `Self`, so trait objects cannot carry it directly:
    <https://doc.rust-lang.org/std/clone/trait.Clone.html>.
