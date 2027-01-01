<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/render-composite-as-trait-object-tree.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Render Composite as a `Vec<Box<dyn Component>>` tree, with child storage on the composite only

> TL;DR: leaves and composites share one `Component` trait; the composite stores
> erased children (`Vec<Box<dyn Component>>` — each child's concrete type is
> forgotten) and grows them through `add(impl Component + 'static)` — leaves
> never carry a child list.

## Use when / avoid when

Use when:

- You build a tree where a leaf and a node must be handled by the same call —
  design-patterns-rust's file system searches `File` and `Folder` through one
  `trait Component`, and Design Patterns and Best Practices in Rust (DPBP) ch6's
  calculator evaluates numbers and binary operations through one `Expression`
  trait.
- The set of node types is open: a new leaf or composite should drop into the
  tree without a `match` arm to edit — the reason the collection is erased
  ([prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md),
  [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md)).
- A node's children must grow after construction: take
  `impl Component + 'static` and `Box::new` it into the vector, exactly as
  design-patterns-rust's `Folder::add` does.

Avoid when:

- The tree is an AST you fully own and the node set is closed — an enum with
  `match` is leaner and keeps exhaustiveness (see
  [express-problems-as-mini-language](express-problems-as-mini-language.md)); `Box<dyn …>` here only buys openness
  you do not spend.
- Every operation is known up front and static dispatch suffices — a generic
  tree pays no vtable (the runtime method-dispatch table).

## Idiomatic

```rust
trait Component {
    fn search(&self, keyword: &str) -> usize;
}

struct File {
    body: &'static str,
}

impl Component for File {
    fn search(&self, keyword: &str) -> usize {
        usize::from(self.body.contains(keyword))
    }
}

struct Directory {
    children: Vec<Box<dyn Component>>,
}

impl Directory {
    fn new() -> Self {
        Self { children: Vec::new() }
    }
    // The composite is the only type that can grow children.
    fn add(&mut self, component: impl Component + 'static) {
        self.children.push(Box::new(component));
    }
}

impl Component for Directory {
    fn search(&self, keyword: &str) -> usize {
        self.children.iter().map(|child| child.search(keyword)).sum()
    }
}

fn main() {
    let mut sub = Directory::new();
    sub.add(File { body: "tulip bed" });
    sub.add(File { body: "rose bush" });

    let mut root = Directory::new();
    root.add(File { body: "rose garden" });
    root.add(sub);

    assert_eq!(root.search("rose"), 2);
    assert_eq!(root.search("tulip"), 1);
    assert_eq!(root.search("daisy"), 0);
    println!("one `search` walks a tree of erased children");
}
```

Leaf and node implement the same `Component`; the vector's element type is
`Box<dyn Component>`, which is what forces the `Box` — the tree is a recursive
type with an erased child ([box-recursive-types](box-recursive-types.md),
[keep-public-traits-object-safe](keep-public-traits-object-safe.md)). `add(impl Component + 'static)` erases each
concrete child at the boundary — `'static` just matches the default bound inside
`Box<dyn Component>`: the child holds no non-`'static` borrows (its own data, or
`'static` data) — so the caller passes a `File` or a whole `Directory` and
neither the collection nor `search` learns which.

## Non-idiomatic

```rust
// GoF's "transparent" Composite: child ops sit on the shared Component type so
// the client can call `add` through any node. Leaves therefore carry storage
// and a mutator they cannot honour.
trait Component {
    fn add(&mut self, child: Box<dyn Component>);
    fn search(&self, keyword: &str) -> usize;
}

struct File {
    body: &'static str,
    children: Vec<Box<dyn Component>>, // a leaf has no use for this
}

impl Component for File {
    fn add(&mut self, child: Box<dyn Component>) {
        self.children.push(child); // accepted, then ignored by search
    }
    fn search(&self, keyword: &str) -> usize {
        usize::from(self.body.contains(keyword))
    }
}

struct Directory {
    children: Vec<Box<dyn Component>>,
}

impl Component for Directory {
    fn add(&mut self, child: Box<dyn Component>) {
        self.children.push(child);
    }
    fn search(&self, keyword: &str) -> usize {
        self.children.iter().map(|child| child.search(keyword)).sum()
    }
}

fn main() {
    let mut leaf = File { body: "rose", children: Vec::new() };
    leaf.add(Box::new(File { body: "tulip", children: Vec::new() }));
    assert_eq!(leaf.search("tulip"), 0); // child was stored but never searched
    assert_eq!(leaf.search("rose"), 1);

    let mut root = Directory { children: Vec::new() };
    root.add(Box::new(leaf));
    root.add(Box::new(File { body: "tulip", children: Vec::new() }));
    assert_eq!(root.search("tulip"), 1); // only the real file is found
    println!("a leaf can grow children the model cannot see");
}
```

Worse, and legal: putting `add` on the `Component` type — the *transparent*
variant from the Gang of Four (GoF) book — makes the compiler permit
`leaf.add(...)`, and the leaf either stores children it never walks or no-ops
them — the `tulip` file is pushed and then vanishes from `search`. Every leaf
pays a `Vec` field and a dead `add`, and the distinction the type system could
have enforced ("only composites grow") is erased. design-patterns-rust keeps the
safe split instead — `add` is an inherent method on `Folder`, not a `Component`
method — and DPBP ch6 is the same shape: leaves
`NumberExpression`/`VariableExpression` have no child API, only the composite
`BinaryOperation { left: Box<dyn Expression>, right: Box<dyn Expression>, .. }`
does.

## Related

- [box-recursive-types](box-recursive-types.md) — the boxed child is what makes the tree recursive
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — a node holding mixed children is
  exactly this erased collection
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — erase to `dyn` because
  the node set is open; a closed set wants an enum
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — `Vec<Box<dyn Component>>` requires
  `Component` stay object-safe
- [express-problems-as-mini-language](express-problems-as-mini-language.md) — the closed AST alternative to an open
  trait-object tree
- [render-decorator-as-wrapping-impl](render-decorator-as-wrapping-impl.md) — also wraps a `Box<dyn Trait>`, but to
  extend behaviour, not to build a tree

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- design-patterns-rust — structural/composite/README.md and
  structural/composite/fs/folder.rs: `File`/`Folder` both implement
  `trait Component` with a single `search`; `Folder` stores
  `components: Vec<Box<dyn Component>>` and grows it with
  `pub fn add(&mut self, component: impl Component + 'static)` — the erased,
  composite-only child list.
- Design-Patterns-and-Best-Practices-in-Rust —
  ch6/correct-calculator/src/expression.rs: `Expression` trait with `evaluate`
  and a default `precedence()`; leaf nodes `NumberExpression`/
  `VariableExpression` and composite nodes `BinaryOperation`/`FunctionCall` that
  hold `Box<dyn Expression>` children — the same split with the child API only
  on the composites.
