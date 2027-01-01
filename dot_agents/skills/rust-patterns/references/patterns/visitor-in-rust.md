<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/visitor-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Visitor in Rust — `match` beats it for every type set you own; the visitor earns its keep on open or foreign node sets, which is why serde's data model is the pattern's most-used implementation *(contested)*

> TL;DR: for an enum AST (syntax tree), `match` *is* the visitor — variants are
> element types, arms are `visit_` methods, and exhaustiveness checking turns
> the Gang of Four's (GoF) maintenance trade-off — a new node type must update
> every visitor — into a compile error; the trait-and-`accept` form survives
> exactly where the node set is not yours — open extension or foreign types —
> and serde runs that shape over nearly every Rust program on earth.

## The pattern (OOP origin)

### Intent

Represent an operation to be performed on the elements of an object structure,
so a new operation can be defined without changing the classes it operates
on.[^1]

### Motivation

A stable class hierarchy (a syntax tree's nodes) with operations that keep
changing (type-check, pretty-print, optimize). Adding each operation as a method
pollutes every class; free functions cannot dispatch on the runtime type. Double
dispatch fixes it: each element's `accept(visitor)` calls the visitor's `visit`
overload for that element's concrete type.[^1]

### Structure

```text
   +----------------+  accept()   +--------------------+
   |  Element tree  |------------>|      Visitor       |  abstract:
   |  (nodes)       |  double     |  + visit(A)        |  one visit per
   |                |  dispatch   |  + visit(B)        |  element type
   +----------------+             +--------------------+
        ^  ^                          ^        ^
   +----+--+----+               +-----+--+  +--+-----+
   | A    B  C  |               | Op1    |  | Op2    |   new operation =
   | node types |               |Visitor |  |Visitor |   new visitor,
   +------------+               +--------+  +--------+   nodes untouched
```

### Consequences

New operations without touching the hierarchy; behavior grouped per operation
instead of scattered across node classes. The flip side GoF stated plainly:
adding a *node class* means updating every visitor, and double dispatch hides
what actually runs.[^1]

## The Rust rendering

Rust enums collapse the closed-set half of this pattern into the language. A
syntax tree is a recursive enum; an "operation" is a method whose `match` arms
are precisely the `visit_NumberNode`, `visit_AddNode`, … family; adding an
operation is adding a method. And GoF's dreaded direction gets *checked*: add a
variant and the compiler lists every `match` that must handle it — the
exhaustiveness checker performs the "update all visitors" chore GoF left to
discipline. The Community book's own example shows the point structurally: its
`Visitor<T>` trait walks an `ast` module whose nodes — `Stmt`, `Expr` — are
themselves enums whose arms `match` recursively anyway.[^2]

The closed-set rendering — a recursive enum, each operation one method over
`match`:

```rust,warn
enum AbundanceNode {
    Taxon { name: String, frac: f64 },
    Clade { children: Vec<AbundanceNode> },
}

// Closed node set: every "visit_ method" is a match arm, every "operation"
// a method. Adding an operation touches one place; adding a variant makes
// the compiler list every operation that must grow an arm.
impl AbundanceNode {
    fn total(&self) -> f64 {
        match self {
            Self::Taxon { frac, .. } => *frac,
            Self::Clade { children } => children.iter().map(Self::total).sum(),
        }
    }

    fn names(&self, out: &mut Vec<String>) {
        match self {
            Self::Taxon { name, .. } => out.push(name.clone()),
            Self::Clade { children } => {
                for child in children {
                    child.names(out);
                }
            }
        }
    }
}

fn main() {
    let tree = AbundanceNode::Clade {
        children: vec![
            AbundanceNode::Taxon {
                name: "bacillus".to_string(),
                frac: 0.3,
            },
            AbundanceNode::Clade {
                children: vec![
                    AbundanceNode::Taxon {
                        name: "phage".to_string(),
                        frac: 0.5,
                    },
                    AbundanceNode::Taxon {
                        name: "plasmid".to_string(),
                        frac: 0.1,
                    },
                ],
            },
        ],
    };

    assert!((tree.total() - 0.9).abs() < 1e-9);
    let mut names = Vec::new();
    tree.names(&mut names);
    assert_eq!(names, ["bacillus", "phage", "plasmid"]);
    println!("two operations, no visitor classes, arms checked exhaustively");
}
```

The trait-and-`accept` form still has its territory, and both Rust sources walk
into it. When the node set is *open* — downstream crates add node types — a
`match` over your own enum cannot see them, and the double-dispatch pair
returns: Williams's expression visitor is
`Visitable::accept(&mut dyn ExpressionVisitor)` with
`visit_number`/`visit_variable`/`visit_binary_op`/ `visit_function_call`, and it
shows the friction the pattern earns in Rust — `Visitable` must also expose
`as_any` downcasting because trait objects are opaque values, machinery GoF
never needed.[^3] When the nodes are *foreign* — types you may not modify — an
external visit trait is the only way to hang operations on them.[^2]

And the pattern's most consequential modern implementation is neither:
design-patterns-rust picks serde's deserialization model as its real-world
Visitor — a type to be deserialized implements the `Visitor` trait, and the
`Deserializer` (the "element") accepts and *drives* that visitor, calling its
`visit_*` methods to construct the value.[^4] The inversion is the textbook
shape; the payoff is that every `#[derive(Deserialize)]` in the ecosystem is a
generated visitor.

*(contested)* **Position one — the visitor survives where `match` cannot
reach.** Open sets: if others implement the node trait, no enum variant list can
hold them, and accept-dispatch is the price of that openness.[^3] Foreign sets:
an external `Visitor<T>` is how you attach checked, grouped operations to types
you do not own.[^2] And the serde data model — the visitor inverted, driven by
the deserializer — is the load-bearing design of Rust's serialization layer.[^4]
On this reading the pattern is not merely alive; it is running right now,
billions of times a day, in every program that parses JSON.

**Position two — `match` wins everywhere the nodes are yours, which is almost
everywhere.** For owned enums: one operation is one method with one `match`, no
visitor object threading state through calls; adding a variant does *not*
require silently-missing visitor updates because the compiler enumerates the
fixes; traversal can stay in the data (recursive methods) or be factored into a
`fold_*` trait (see [rebuild-structures-with-fold-trait](../../../rust-review/references/idioms/rebuild-structures-with-fold-trait.md)) without a second
type hierarchy.[^2] The OO port's own awkwardness argues the case — Williams
needs `Send + Sync` bounds (values safe to move and share across threads) and
`as_any` downcasts just to make double dispatch workable on trait objects.[^3]
The write-time rule draws the line the same way: visitor only for open or
foreign type sets. [use-visitor-only-for-open-type-sets](../../../rust-review/references/idioms/use-visitor-only-for-open-type-sets.md)

## When it earns its keep

- Open node sets: the node type is a trait others implement; a `match` cannot
  dispatch on variants it cannot see.[^3]
- Foreign types: operations over someone else's hierarchy, attached outside it
  via a visit trait.[^2]
- Data-driven traversal of *serialized or streamed* shapes: the serde data model
  — implement `Visitor`, let the deserializer drive — is the canonical Rust
  instance.[^4]
- One generic operation object that must be passed around with its own
  accumulated state, to code that only knows the element trait.[^1] [^3]

## When the language ate it

- Enum-owned node sets (ASTs, expression trees, UI node trees): methods over
  `match` — exhaustive, allocation-free, and the update chore is compiler-
  enforced, which GoF could only prescribe.[^1] [^2]
- The `accept` double-dispatch plumbing on closed data: pure ceremony; the
  vtable hop (a trait object's runtime dispatch-table lookup) is already in
  `match`'s jump table for free.
- Generic tree walking over your own recursive enums: a `fold_*` trait with
  default traversal — [rebuild-structures-with-fold-trait](../../../rust-review/references/idioms/rebuild-structures-with-fold-trait.md) — gives the
  "traversal once, operations as callbacks" benefit without the visitor class
  family.

## Related

- [use-visitor-only-for-open-type-sets](../../../rust-review/references/idioms/use-visitor-only-for-open-type-sets.md) — the write-time rule: `match` on
  owned enums, visitor for open/foreign sets

- [composite-in-rust](composite-in-rust.md) — trait-object trees are exactly the open node set where
  `accept`-style dispatch re-enters

- [iterator-in-rust](iterator-in-rust.md) — traversal decoupled from operation, the pull-shaped
  rendering

- [rebuild-structures-with-fold-trait](../../../rust-review/references/idioms/rebuild-structures-with-fold-trait.md) — the fold rendering for trees you own

- [state-in-rust](state-in-rust.md) — the same closed-vs-open dispatch decision, third
  appearance

- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — enum plus `match` is the
  language's own answer for every closed type set

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, stable-hierarchy/changing-operations motivation, double-dispatch
    structure, the add-elements-vs-add-operations trade-off.)

[^2]: rust-unofficial. *Patterns* (Community Patterns Idea Book) — *Visitor*:
    algorithms over heterogeneous collections without modifying the data,
    traversal separated from operations, and the `Visitor<T>` trait example over
    an AST whose nodes are Rust enums:
    <https://github.com/rust-unofficial/patterns/blob/main/src/patterns/behavioural/visitor.md>
    — attributed paraphrase (MPL-2.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch8 —
    `ch8/correct-calculator/src/visitor.rs`: the
    `Visitable::accept(&mut dyn ExpressionVisitor)` pair with per-node `visit_*`
    methods, the `as_any` downcast escape hatch, and optimization/validation
    visitors. Repo (MIT), ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^4]: RefactoringGuru/design-patterns-rust — `behavioral/visitor`: the note that
    serde's deserialization model is a real-world Visitor — the deserializable
    type implements `Visitor`, the `Deserializer` accepts and drives it —
    reproduced in the chapter's example, with links to the Serde data model:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/behavioral/visitor>,
    <https://serde.rs/data-model.html> — ideas paraphrased only (CC BY-NC-ND
    4.0).
