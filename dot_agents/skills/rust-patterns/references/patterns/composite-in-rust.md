<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/composite-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Composite in Rust — alive as a trait-object tree; a recursive enum when the node set is closed

> TL;DR: Composite survives intact — leaves and composites behind one trait, the
> composite owning erased (`Box<dyn Trait>`) children — and Rust adds the fork
> the Gang of Four (GoF) could not offer: when your crate owns every node type,
> a recursive enum with `match` renders the same tree with no vtable (no runtime
> dispatch table) and exhaustiveness checking.

## The pattern (OOP origin)

### Intent

Compose objects into tree structures to represent part-whole hierarchies, and
let clients treat individual objects and compositions of objects uniformly.[^1]

### Motivation

File systems: files are leaves, folders hold files *and* folders, and operations
like "search everything below here" should be written once and apply to both.
Without a common interface the client needs one code path for a file and another
for a folder, and recursion means threading that split at every level. Composite
gives both a single `Component` interface; the leaf implements the operation
directly, the composite delegates to its children.[^1] [^2]

### Structure

```text
            +--------------------+
            |     Component      |
            |  + operation()     |  one interface for
            +--------------------+  leaves and trees
              ^            ^
              |            |
     +-------------+   +---------------------+
     |    Leaf     |   |      Composite      |
     |  (no        |   |  - children: list   |--------+
     |   children) |   |  + operation() {    |        | delegates
     +-------------+   |      for c in kids  |        v
                       |        c.operation()|   +----------+
                       |  }                  |   | children |
                       +---------------------+   | Component|
                                                 +----------+
```

### Consequences

Clients recurse through one interface — new component types drop in without
touching callers. The costs GoF list: the design "oversimplifies" the domain
(constraints like "a folder holds only files" need extra runtime checks), and
every operation change touches every component type — the expression-problem
trade the visitor exists to manage.[^1]

## The Rust rendering

The canonical rendering is design-patterns-rust's file-system shape: one
`trait Component`, `File` as leaf, `Folder` storing children as
`Vec<Box<dyn Component>>` and growing them with `add(impl Component + 'static)`
— the `'static` bound is just `Box<dyn Component>`'s default: the child holds no
non-`'static` borrows. Erased children are the load-bearing detail: a new node
type is another `impl`, never an edited `match` arm.[^2] Ownership settles GoF's
messiest corner — the `Component*` child pointers whose deletion semantics GoF
discuss at length — because the composite simply *owns* its children; cycles
can't form, and a shared or back-pointing subtree becomes a deliberate
`Rc`/`Weak` choice instead of a dangling-pointer default.

A read-collection tree — runs are leaves, sample groups are composites, and
"total reads" is the uniform operation:

```rust,warn
// One interface for the part-whole hierarchy: to a client,
// a run and a group of runs are the same kind of thing.
trait ReadSource {
    fn name(&self) -> &str;
    fn total_reads(&self) -> usize;
}

// Leaf: one sequencing run.
struct Run {
    name: String,
    reads: usize,
}

impl ReadSource for Run {
    fn name(&self) -> &str {
        &self.name
    }

    fn total_reads(&self) -> usize {
        self.reads
    }
}

// Composite: owns its children; erased storage keeps the node
// set open — no match arm to update when a type is added.
struct SampleGroup {
    name: String,
    children: Vec<Box<dyn ReadSource>>,
}

impl SampleGroup {
    fn new(name: &str) -> Self {
        Self {
            name: name.to_string(),
            children: Vec::new(),
        }
    }

    fn add(&mut self, child: impl ReadSource + 'static) {
        self.children.push(Box::new(child));
    }
}

impl ReadSource for SampleGroup {
    fn name(&self) -> &str {
        &self.name
    }

    // The uniform operation recurses through the children.
    fn total_reads(&self) -> usize {
        self.children.iter().map(|c| c.total_reads()).sum()
    }
}

// The client cannot tell a leaf from a tree — that is the pattern.
fn report(source: &dyn ReadSource) -> String {
    format!("{}: {} reads", source.name(), source.total_reads())
}

fn main() {
    let mut donors = SampleGroup::new("donors");
    donors.add(Run {
        name: "rna-001".into(),
        reads: 1_200_000,
    });
    donors.add(Run {
        name: "rna-002".into(),
        reads: 900_000,
    });

    let mut study = SampleGroup::new("study");
    study.add(Run {
        name: "rna-003".into(),
        reads: 1_000_000,
    });
    study.add(donors); // groups nest: same operation, same storage

    assert_eq!(study.total_reads(), 3_100_000);
    assert_eq!(report(&study), "study: 3100000 reads");
    assert_eq!(
        report(&Run {
            name: "solo".into(),
            reads: 7,
        }),
        "solo: 7 reads"
    );
    println!("one call site serves leaves and whole trees");
}
```

Why this shape: the erased `Vec<Box<dyn ReadSource>>` is what openness costs and
buys — one allocation plus a vtable hop per node[^3] — and the freedom to add
node types from anywhere in the crate without recompiling callers' `match` arms
(see [use-dyn-for-heterogeneous-collections](../../../rust-review/references/idioms/use-dyn-for-heterogeneous-collections.md)). The rule-level version is
[render-composite-as-trait-object-tree](../../../rust-review/references/idioms/render-composite-as-trait-object-tree.md).

## When it earns its keep

- Part-whole operations that must not branch on node kind: totals, searches,
  renders, byte sizes over directory-shaped data.[^2]
- The node set is open: plugins, downstream crates, or a growing taxonomy add
  leaf or composite types without touching the tree code.
- Children grow after construction — take `impl Component + 'static` and box it
  into the vector, exactly as `Folder::add` does.[^2]

## When the language ate it

Nothing structural — but Rust offers a second rendering GoF's class-only world
lacked. Sum types are native, so when your crate owns every node type (the set
is closed), the tree is an enum and the uniform operation is a recursive
`match`: no `Box` per node, no vtable, and the compiler enforces that every
operation covers every node type — the constraint GoF say Composite makes
awkward to express. This is the same fork as
[express-problems-as-mini-language](../../../rust-review/references/idioms/express-problems-as-mini-language.md) for mini-languages, and the reason
[use-visitor-only-for-open-type-sets](../../../rust-review/references/idioms/use-visitor-only-for-open-type-sets.md) keeps visitors for the open case only:

```rust
// Closed node set: a recursive enum, the same pattern with no vtable
// and compile-time exhaustiveness on every operation.
enum QcNode {
    Run(usize),
    Group(Vec<QcNode>),
}

impl QcNode {
    fn total_reads(&self) -> usize {
        match self {
            QcNode::Run(reads) => *reads,
            QcNode::Group(children) => children.iter().map(QcNode::total_reads).sum(),
        }
    }
}

fn main() {
    let study = QcNode::Group(vec![
        QcNode::Run(1_200_000),
        QcNode::Group(vec![QcNode::Run(900_000)]),
    ]);
    assert_eq!(study.total_reads(), 2_100_000);
    println!("closed node set: the sum type beats the trait object");
}
```

Pick by one question — can a node type appear without editing the tree code?
Yes: trait-object tree. No: enum.

## Related

- [render-composite-as-trait-object-tree](../../../rust-review/references/idioms/render-composite-as-trait-object-tree.md) — the write-time rule: shared trait,
  erased child storage on the composite only
- [express-problems-as-mini-language](../../../rust-review/references/idioms/express-problems-as-mini-language.md) — enum trees as the closed-set default
  for expression-shaped data
- [use-visitor-only-for-open-type-sets](../../../rust-review/references/idioms/use-visitor-only-for-open-type-sets.md) — the visitor exists to fix the
  operation-side of the enum/dyn fork
- [decorator-in-rust](decorator-in-rust.md) — also stores `Box<dyn Trait>` and delegates, but wraps
  one child to add behavior, not many to form a tree
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — ownership eats the child-pointer
  bookkeeping; the pattern itself survives

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, file-system motivation, uniform-treatment consequences and
    over-generalization caveats.)

[^2]: RefactoringGuru/design-patterns-rust — `structural/composite`: `File` and
    `Folder` behind one `trait Component` with a `search` method, the folder's
    children as `Vec<Box<dyn Component>>` grown through
    `add(impl Component + 'static)`:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/structural/composite>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: The Rust Book, ch 17.2 — trait objects: dynamic dispatch behind a shared
    reference, and heterogeneous collections through `Box<dyn Trait>`:
    <https://doc.rust-lang.org/book/ch17-02-trait-objects.html>.
