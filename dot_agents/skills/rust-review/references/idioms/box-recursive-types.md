<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/box-recursive-types.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Box the recursive part of a type to give it a finite size

> TL;DR: a type that contains itself by value has infinite size; put a `Box`
> around the recursive edge so the type stores a fixed-size pointer and the data
> grows at runtime instead of at compile time.

## Use when / avoid when

Use when:

- A struct or enum names its own type inside a field or variant — rustc rejects
  it with E0072, "recursive type … has infinite size", and its own help names
  the fix: "insert some indirection (e.g., a `Box`, `Rc`, or `&`) to break the
  cycle".
- You build a nested, data-shaped structure — linked nodes, expression trees,
  JSON values — where depth is decided at runtime: each lap of the recursion
  costs one pointer, however many nodes exist.

Avoid when:

- The cycle already passes through an indirection (`Vec<Self>`, `Rc<Self>`,
  `&'a Self`) — a second layer of boxing buys nothing but ceremony.
- Nodes are shared rather than nested: `Box` is single-owner, so a shared graph
  wants `Rc`, and cycles in it want `Weak` ([break-rc-cycles-with-weak](break-rc-cycles-with-weak.md)).

## Idiomatic

```rust
enum NextNode<T> {
    Next(Box<ListNode<T>>),
    End,
}

struct ListNode<T> {
    data: T,
    next: NextNode<T>,
}

fn sum(node: &ListNode<i32>) -> i32 {
    let next = match &node.next {
        NextNode::Next(next) => next,
        NextNode::End => return node.data,
    };
    node.data + sum(next)
}

fn main() {
    let list = ListNode {
        data: 1,
        next: NextNode::Next(Box::new(ListNode {
            data: 2,
            next: NextNode::Next(Box::new(ListNode {
                data: 3,
                next: NextNode::End,
            })),
        })),
    };
    assert_eq!(sum(&list), 6);
    println!(
        "three nodes sum to {}; the recursive link costs {} bytes",
        sum(&list),
        std::mem::size_of::<NextNode<i32>>()
    );
}
```

The shape follows the book's `NextNode`/`ListNode` pair: when two types form the
cycle together, the `Box` only has to sit on one edge of it — `ListNode` holds
`NextNode<T>` inline because the recursion through `NextNode` is already broken
by `Next(Box<ListNode<T>>)`. The book also boxes the payload (`data: Box<T>`)
beside the load-bearing link, but `T` is `Sized` by default (its size is known
at compile time), so a field of `T` is already finite; the recursive edge is the
one that must be boxed.

## Non-idiomatic

```rust,ignore
// fails: recursive type `List` has infinite size
enum List {
    Cons(i32, List),
    Nil,
}

fn main() {
    let list = List::Cons(1, List::Cons(2, List::Nil));
    match list {
        List::Cons(n, _) => println!("head: {n}"),
        List::Nil => println!("empty"),
    }
}
```

Worse is not the right word — this *cannot compile*. `Cons` would need to
contain a full `List`, which contains a full `List`, forever, so there is no
size to assign the type; rustc reports E0072 ("recursive type `List` has
infinite size") and points at the exact slot with "recursive without
indirection". The compiler's help is the idiom itself — write
`Cons(i32, Box<List>)` — because `Box` replaces "a whole List inline" with "one
pointer to a List somewhere", making `size_of::<List>()` finite.

## Related

- [no-self-referential-structs](no-self-referential-structs.md) — the other layout rejection: infinite size
  has a one-`Box` fix, a struct borrowing its own fields has no safe fix
- [reserve-deref-for-smart-pointers](reserve-deref-for-smart-pointers.md) — the `Box` you just added is a real
  smart pointer and `.` walks it for free; implementing `Deref` on non-pointers
  is the abuse side
- [break-rc-cycles-with-weak](break-rc-cycles-with-weak.md) — when the recursive shape becomes a shared
  graph instead of a nested tree, the indirection changes from `Box` to `Rc`

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch02/generic-basics/src/main.rs: `enum Recursive<T>`
  with variants `Next(Box<Recursive<T>>)`, `Boxed(Box<T>)`,
  `Optional(Option<T>)`, and the
  `enum NextNode<T> { Next(Box<ListNode<T>>), End }` /
  `struct ListNode<T> { data: Box<T>, next: NextNode<T> }` pair — every
  self-referential edge in the crate runs through exactly one `Box`
