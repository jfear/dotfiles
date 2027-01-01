<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/use-self-alias-in-impls.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Write `Self`, not the concrete type name, inside `impl` blocks

> TL;DR: inside `impl Node`, every signature position that means the impl's own
> type says `Self` — repeating `Node` adds a gratuitous type for the reader to
> track, and typing it everywhere blurs the rare places where a genuinely
> different type must appear.

## Use when / avoid when

Use `Self` when:

- Any parameter, return type, struct literal, or destructuring pattern inside an
  impl repeats that impl's type: `fn child_of(parent: &Self) -> Self`,
  `let Self { id, .. } = self;`.
- Implementing a trait whose trailing generic parameters default to `Self`:
  `impl PartialOrd for Node`, not `impl PartialOrd<Node> for Node` — the source
  flags the spelled-out form even though `Rhs = Self` is the default.
- Writing a trait's own method signatures, where `Self` means "the implementor"
  (`fn eq(&self, other: &Self)`) — the same alias, one level outward.

Avoid `Self` when:

- Constructing a value whose type is an associated type: build it with the
  concrete type in the expression. `Self::Response { .. }` "prevents the next
  reader from understanding which type is in use and which fields and methods
  are available" — `Self::*` defines interfaces, concrete types define
  implementations (exception: a trait item returning `Result<_, Self::Err>` may
  name the crate's `Result<T>` alias when `Self::Err` is the crate's `Error`).
- The return type is the impl's type under *different* generic arguments —
  `impl Store<New> { fn init(self) -> Store<Inited> }` — where the name is the
  point: only the concrete spelling says which instantiation, and it stands out
  precisely because `Self` fills every other position.

## Idiomatic

```rust
use std::cmp::Ordering;

#[derive(PartialEq, Eq)]
struct Node {
    id: u32,
    depth: u32,
}

impl Node {
    pub fn child_of(parent: &Self) -> Self {
        Self {
            id: parent.id + 1,
            depth: parent.depth + 1,
        }
    }
}

impl PartialOrd for Node {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        Some(self.depth.cmp(&other.depth))
    }
}

fn main() {
    let root = Node { id: 0, depth: 0 };
    let kid = Node::child_of(&root);
    assert_eq!(kid.depth, 1);
    assert!(kid > root);
}
```

## Non-idiomatic

```rust
use std::cmp::Ordering;

#[derive(PartialEq, Eq)]
struct Node {
    id: u32,
    depth: u32,
}

impl Node {
    pub fn child_of(parent: &Node) -> Node {
        Node {
            id: parent.id + 1,
            depth: parent.depth + 1,
        }
    }
}

impl PartialOrd<Node> for Node {
    fn partial_cmp(&self, other: &Node) -> Option<Ordering> {
        Some(self.depth.cmp(&other.depth))
    }
}

fn main() {
    let root = Node { id: 0, depth: 0 };
    let kid = Node::child_of(&root);
    assert_eq!(kid.depth, 1);
    assert!(kid > root);
}
```

Worse: identical semantics, more to read. `Node` appears seven times in the two
impl blocks whose headers already pinned the type — each repetition is a token
the reader re-confirms, and a rename refactor becomes a search through every
signature instead of a one-line edit. The guide's positive rationale: `Self`
reduces "the number of types which the reader must keep in mind", reminding the
reader "that the current code strongly relates to the `impl` block it is
contained in". The subtler loss is signal: maximising `Self` "highlights where
it *isn't* possible to use it, for example when the return type of a function
has a slightly different set of generic parameters" — a concrete name inside an
impl becomes a flag that something differs (a differently instantiated return,
an associated type). Concrete typing by default keeps every occurrence ordinary,
so the genuine exceptions stop standing out. No tool enforces any of this: no
clippy lint prefers `Self` by default, rustfmt does not care; the whole return
is for the next reader.

## Related

- [show-mutation-in-self-receiver](show-mutation-in-self-receiver.md) — the same alias family in the receiver:
  `&self`/`&mut self` is the caller's machine-checked statement about `Self`
- [populate-structs-in-field-order](populate-structs-in-field-order.md) — same chapter's sibling rule governing
  the `Self { .. }` literal this note prefers
- [encode-typestate-in-generic-parameter](encode-typestate-in-generic-parameter.md) — the stated exception in action:
  `Store<New>` to `Store<Inited>` conversions where naming the instantiation is
  the meaning
- [implement-from-and-tryfrom-not-into](implement-from-and-tryfrom-not-into.md) — `fn from(value: u32) -> Self` is the
  return position where `Self` is already standard practice

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/code-discipline.md, "When to use `Self`": use
  `Self` wherever possible — fewer types tracked by the reader, code tied to its
  impl block, and maximising `Self` "highlights where it *isn't* possible to use
  it, for example when the return type of a function has a slightly different
  set of generic parameters"; GOOD `pub fn new(parent: &Self) -> Self` and
  `impl PartialOrd for Node` vs BAD `pub fn new(parent: &Node) -> Node` and
  `impl PartialOrd<Node> for Node` ("`Rhs=Self` is also the default for
  `PartialOrd`")
- rust-best-practices — site/src/code-discipline.md, "When not to use `Self`":
  do not construct associated types via `Self::*` — it hides which type is in
  use and which fields and methods are available; use `Self::*` types to define
  interfaces and concrete types to define implementations; the one exception is
  a crate `Result` alias where the trait's `Err` is the crate's `Error`
- rust-best-practices — site/src/code-discipline.md, "Shadowing": the conversion
  example
  `impl Store<New> { fn init(self) -> Store<Inited> { let Self { some_field, .. } = self; ... } }`
  — `Self` destructuring paired with a deliberately concrete, differently
  instantiated return
