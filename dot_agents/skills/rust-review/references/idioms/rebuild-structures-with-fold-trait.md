<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/rebuild-structures-with-fold-trait.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Rebuild tree structures with a `fold_*` trait instead of re-writing the walk per operation

> TL;DR: give the enum tree a `Folder` trait whose default `fold_*` methods
> rebuild each node from its folded children; a concrete folder overrides only
> the node kinds it changes — traversal is written once and running it yields a
> new tree.

## Use when / avoid when

Use when:

- You are writing a second or third operation over the same enum tree and are
  re-typing its shape each time. The patterns book keeps `Iterator::map` for
  "simple operations on simple data structures" and reserves this pattern for
  "more complex operations, perhaps where earlier nodes can affect the operation
  on later nodes, or where iteration over the data structure is non-trivial".
- The operation carries state between nodes — "a real life folder might have
  some state preserved between nodes in the struct itself" — which lives in the
  folder struct instead of being threaded through helper arguments.
- You want a new tree rather than in-place mutation: the book calls the
  functional approach "common in Rust, mostly due to the preference for
  immutability", since fresh data structures "make reasoning about the code
  easier in most circumstances". Folding one tree into a "different (but usually
  similar)" one (the book's AST → HIR example, syntax tree to lowered
  intermediate tree) is the same shape.

Avoid when:

- The data is flat — use `Iterator::map`
  ([prefer-iterator-adapters-over-loops](prefer-iterator-adapters-over-loops.md)); and do not confuse this pattern
  with `Iterator::fold`, which "folds a data structure into a value, rather than
  into a new data structure".
- The walk must not rebuild or consume the tree — that is Visitor, which "does
  not create a new data structure nor consume the old one"
  ([use-visitor-only-for-open-type-sets](use-visitor-only-for-open-type-sets.md)).
- Node ownership has not been decided yet: `Box` consumes the old tree but "if a
  node is not changed, reusing it is very efficient"; borrowed input keeps the
  caller's tree alive but "a node must be cloned even if unchanged"; `Rc` gets
  "the best of both worlds" while being "less ergonomic to use" — and
  [use-cow-to-clone-only-on-write](use-cow-to-clone-only-on-write.md) is the std vocabulary when a borrowed tree
  should only pay for the nodes that change.

## Idiomatic

The source splits the example into `mod ast` and `mod fold`; the module boundary
carries none of the idiom, so the block flattens it into one file — the idiom is
the shape, not the filesystem.

```rust
// The data to fold: a tiny AST.
#[derive(Debug, PartialEq)]
struct Name {
    value: String,
}

#[derive(Debug, PartialEq)]
enum Expr {
    IntLit(i64),
    Add(Box<Expr>, Box<Expr>),
    Sub(Box<Expr>, Box<Expr>),
}

#[derive(Debug, PartialEq)]
enum Stmt {
    Expr(Box<Expr>),
    Let(Box<Name>, Box<Expr>),
}

// The abstract folder: defaults know how to rebuild every node.
trait Folder {
    // A leaf node just returns the node itself.
    fn fold_name(&mut self, n: Box<Name>) -> Box<Name> {
        n
    }

    // An inner node is rebuilt from its folded children.
    fn fold_stmt(&mut self, s: Box<Stmt>) -> Box<Stmt> {
        match *s {
            Stmt::Expr(e) => Box::new(Stmt::Expr(self.fold_expr(e))),
            Stmt::Let(n, e) => Box::new(Stmt::Let(self.fold_name(n), self.fold_expr(e))),
        }
    }

    fn fold_expr(&mut self, e: Box<Expr>) -> Box<Expr> {
        match *e {
            Expr::IntLit(n) => Box::new(Expr::IntLit(n)),
            Expr::Add(l, r) => Box::new(Expr::Add(self.fold_expr(l), self.fold_expr(r))),
            Expr::Sub(l, r) => Box::new(Expr::Sub(self.fold_expr(l), self.fold_expr(r))),
        }
    }
}

// Concrete operation: rename every name to 'foo', counting the renames.
struct Renamer {
    renamed: usize,
}

impl Folder for Renamer {
    fn fold_name(&mut self, _n: Box<Name>) -> Box<Name> {
        self.renamed += 1;
        Box::new(Name {
            value: "foo".to_owned(),
        })
    }
    // Uses the default methods for the other nodes.
}

fn main() {
    let program = Box::new(Stmt::Let(
        Box::new(Name {
            value: "x".to_owned(),
        }),
        Box::new(Expr::Sub(
            Box::new(Expr::Add(Box::new(Expr::IntLit(1)), Box::new(Expr::IntLit(2)))),
            Box::new(Expr::IntLit(3)),
        )),
    ));

    let mut renamer = Renamer { renamed: 0 };
    let rewritten = renamer.fold_stmt(program);

    let expected = Box::new(Stmt::Let(
        Box::new(Name {
            value: "foo".to_owned(),
        }),
        Box::new(Expr::Sub(
            Box::new(Expr::Add(Box::new(Expr::IntLit(1)), Box::new(Expr::IntLit(2)))),
            Box::new(Expr::IntLit(3)),
        )),
    ));
    assert_eq!(rewritten, expected);

    let plain = Box::new(Stmt::Expr(Box::new(Expr::IntLit(42))));
    assert_eq!(
        renamer.fold_stmt(plain),
        Box::new(Stmt::Expr(Box::new(Expr::IntLit(42))))
    );
    assert_eq!(renamer.renamed, 1);
    println!("one traversal, one overridden leaf, a fresh identical-shaped tree");
}
```

`Renamer` names no recursion: it overrides one leaf method and the trait
defaults rebuild everything else — the book's "result is a new AST identical to
the old one, but with every name changed to 'foo'". A second operation is
another small `impl Folder` overriding only the node kinds it changes, and the
`renamed` counter is the book's "state preserved between nodes" made explicit.

## Non-idiomatic

```rust
// The same tree, but each operation carries its own hand-written walk.
#[derive(Debug, PartialEq)]
struct Name {
    value: String,
}

#[derive(Debug, PartialEq)]
enum Expr {
    IntLit(i64),
    Add(Box<Expr>, Box<Expr>),
    Sub(Box<Expr>, Box<Expr>),
}

#[derive(Debug, PartialEq)]
enum Stmt {
    Expr(Box<Expr>),
    Let(Box<Name>, Box<Expr>),
}

// Operation one: rename every binding.
fn rename_all(stmt: Box<Stmt>) -> Box<Stmt> {
    match *stmt {
        Stmt::Expr(e) => Box::new(Stmt::Expr(rename_expr(e))),
        Stmt::Let(_n, e) => Box::new(Stmt::Let(
            Box::new(Name {
                value: "foo".to_owned(),
            }),
            rename_expr(e),
        )),
    }
}

fn rename_expr(expr: Box<Expr>) -> Box<Expr> {
    match *expr {
        Expr::IntLit(n) => Box::new(Expr::IntLit(n)),
        Expr::Add(l, r) => Box::new(Expr::Add(rename_expr(l), rename_expr(r))),
        Expr::Sub(l, r) => Box::new(Expr::Sub(rename_expr(l), rename_expr(r))),
    }
}

// Operation two: count literals — the same recursion written again.
fn count_literals(expr: &Expr) -> usize {
    match expr {
        Expr::IntLit(_) => 1,
        Expr::Add(l, r) | Expr::Sub(l, r) => count_literals(l) + count_literals(r),
    }
}

fn main() {
    let program = Box::new(Stmt::Let(
        Box::new(Name {
            value: "x".to_owned(),
        }),
        Box::new(Expr::Add(
            Box::new(Expr::IntLit(1)),
            Box::new(Expr::IntLit(2)),
        )),
    ));
    let renamed = rename_all(program);
    assert!(matches!(&*renamed, Stmt::Let(name, _) if name.value == "foo"));
    if let Stmt::Let(_, expr) = &*renamed {
        assert_eq!(count_literals(expr), 2);
    }
    let other = Box::new(Stmt::Expr(Box::new(Expr::Sub(
        Box::new(Expr::IntLit(9)),
        Box::new(Expr::IntLit(1)),
    ))));
    assert!(matches!(&*rename_all(other), Stmt::Expr(_)));
    println!("every operation re-derives the tree's shape");
}
```

Worse: the tree's structure is knowledge that each operation re-states. The
compiler does flag new variants in every hand-written `match`
([match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md)), so the walks do not rot silently —
but each site must re-decide how to rebuild its nodes, and a tree change (a
`Name` moved under `Expr`, a variant gaining a child) is a review of every copy.
State that earlier nodes pass to later ones needs an extra parameter threaded
through each recursive helper, and composing two operations is a third walk. The
fold version writes the rebuild once in the trait defaults and each operation
overrides just the leaves it changes.

## Related

- [use-visitor-only-for-open-type-sets](use-visitor-only-for-open-type-sets.md) — the twin: visitor walks without
  rebuilding or consuming; fold is exactly the half visitor omits
- [match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md) — the `fold_*` defaults are
  exhaustive matches on owned nodes
- [box-recursive-types](box-recursive-types.md) — the `Box` pointers the `fold_*` signatures carry,
  and the consumption they imply
- [use-cow-to-clone-only-on-write](use-cow-to-clone-only-on-write.md) — the dial for a borrowed tree the caller
  keeps: clone only the nodes that change
- [prefer-iterator-adapters-over-loops](prefer-iterator-adapters-over-loops.md) — the flat case where `map` is the
  right fold

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/patterns/creational/fold.md: the AST `Folder` with default
  `fold_name`/`fold_stmt`/`fold_expr` methods and the `Renamer` concrete
  implementation ("renames every name to 'foo'"); the motivation
  (`Iterator::map` for simple operations, fold for "more complex operations,
  perhaps where earlier nodes can affect the operation on later nodes"); the
  Discussion's functional-vs-in-place preference and the pointer trade-off
  (`Box` reuses unchanged nodes but consumes the tree, borrows reuse the
  original but clone unchanged nodes, `Rc` gives "the best of both worlds"); and
  the See also contrasts — `Iterator::fold` "folds a data structure into a
  value", an iterator's `map` "is more like this fold pattern", and visitor
  "does not create a new data structure nor consume the old one".
