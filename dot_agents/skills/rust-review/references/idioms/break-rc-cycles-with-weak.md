<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/break-rc-cycles-with-weak.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Break `Rc`/`Arc` reference cycles with `Weak`

> TL;DR: strong links own, weak links remember — give the non-owning link
> (parent pointer, observer list) a `Weak` and `upgrade()` at use, or the cycle
> keeps every node alive forever and `Drop` never runs.

## Use when / avoid when

Use `Weak` when:

- You store both directions of a link — tree nodes with parent pointers,
  doubly-linked structures, a subject holding its observers — and only one
  direction should own.
- You keep a notification or callback list for values someone else owns: store
  `Weak` and iterate `flat_map(|w| w.upgrade())` so dead entries skip silently
  instead of keeping the notifyee alive or dangling.
- Something you point *back at* or *notify* can legitimately die before you do.

Avoid `Weak` when:

- Nothing owns the node from two directions — a plain `Box` tree or a
  single-owner value needs no reference counting at all, let alone weak links.
- You must keep the target alive across the operation: `upgrade()` once and hold
  the upgraded `Rc`/`Arc` for the duration; a `Weak` can drop its value between
  two calls.
- The graph is single-threaded but you reach for `Arc`/`Weak` anyway: match the
  pointer to the threading story — idiomatic-rust-book's observer uses
  `Arc`/`Weak` because a subject may notify across threads.

## Idiomatic

```rust,run
use std::cell::RefCell;
use std::rc::{Rc, Weak};
use std::sync::atomic::{AtomicIsize, Ordering};

static LIVE: AtomicIsize = AtomicIsize::new(0);

struct Node {
    name: String,
    // Owning direction: parent -> children, strong.
    children: RefCell<Vec<Rc<Node>>>,
    // Back-reference direction: child -> parent, weak.
    parent: Weak<Node>,
}

impl Drop for Node {
    fn drop(&mut self) {
        LIVE.fetch_sub(1, Ordering::SeqCst);
    }
}

fn main() {
    let parent = Rc::new(Node {
        name: String::from("parent"),
        children: RefCell::new(Vec::new()),
        parent: Weak::new(),
    });
    LIVE.fetch_add(1, Ordering::SeqCst);
    let child = Rc::new(Node {
        name: String::from("child"),
        children: RefCell::new(Vec::new()),
        parent: Rc::downgrade(&parent),
    });
    LIVE.fetch_add(1, Ordering::SeqCst);
    parent.children.borrow_mut().push(Rc::clone(&child));

    let up = child.parent.upgrade().expect("parent is alive while held");
    assert_eq!(up.name, String::from("parent"));
    drop(up);

    drop(child);
    drop(parent);
    assert_eq!(LIVE.load(Ordering::SeqCst), 0, "no cycle: both nodes drop");
    println!("weak parent link, nothing leaked");
}
```

That observer applies the same rule to notification lists: `Subject` stores
`Vec<Weak<dyn Observer<Subject = Self>>>`, `attach` pushes
`Arc::downgrade(&observer)`, `update` iterates
`self.observers.iter().flat_map(|o| o.upgrade())` — a dead observer simply
disappears from the round — and `detach` compares `Weak::ptr_eq`. The subject
notifies the observers but never owns them; `main` holds the `Arc`s. Rule of
thumb: strong count is the ownership edge, everything else is `Weak` plus
`upgrade()` at the point of use.

## Non-idiomatic

```rust,run
use std::cell::RefCell;
use std::rc::Rc;
use std::sync::atomic::{AtomicIsize, Ordering};

static LIVE: AtomicIsize = AtomicIsize::new(0);

struct Node {
    name: String,
    children: RefCell<Vec<Rc<Node>>>,
    // Strong back-reference: each side keeps the other alive.
    parent: RefCell<Option<Rc<Node>>>,
}

impl Drop for Node {
    fn drop(&mut self) {
        LIVE.fetch_sub(1, Ordering::SeqCst);
    }
}

fn main() {
    let parent = Rc::new(Node {
        name: String::from("parent"),
        children: RefCell::new(Vec::new()),
        parent: RefCell::new(None),
    });
    LIVE.fetch_add(1, Ordering::SeqCst);
    let child = Rc::new(Node {
        name: String::from("child"),
        children: RefCell::new(Vec::new()),
        parent: RefCell::new(None),
    });
    LIVE.fetch_add(1, Ordering::SeqCst);
    parent.children.borrow_mut().push(Rc::clone(&child));
    child.parent.replace(Some(Rc::clone(&parent)));

    assert_eq!(child.parent.borrow().as_ref().map(|n| n.name.as_str()), Some("parent"));

    drop(child);
    drop(parent);
    // Every handle is gone, yet neither node was ever dropped: the cycle
    // holds each at a strong count of 1, unreachable but alive.
    assert_eq!(LIVE.load(Ordering::SeqCst), 2, "the cycle leaked both nodes");
    println!("two nodes leak, Drop never ran");
}
```

Worse: with a strong link in both directions each node's refcount includes the
other, so dropping every external handle takes both counts from 2 to 1 — and
stops. The memory is unreachable (no way to name either node) yet never freed,
and `Drop` never runs, so any file, socket, or lock released there silently
stays held — the leak is loudest exactly where cleanup mattered
([release-resources-in-drop](release-resources-in-drop.md)). Note also that the `LIVE` counter proves the
leak rather than trusting it: with `Weak` the same program asserts `LIVE == 0`.

## Related

- [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md) — first ask whether shared ownership
  was needed at all; `Weak` is damage control for graphs that truly require it
- [release-resources-in-drop](release-resources-in-drop.md) — a cycle means these cleanups never run
- [intern-shared-immutable-state-with-rc](intern-shared-immutable-state-with-rc.md) — the non-cyclic share: `Rc` for
  bulk immutable data pointed at by many, keeping nothing alive by accident
- [wrap-shared-mutability-at-boundary](wrap-shared-mutability-at-boundary.md) — when the shared target is mutable,
  confine it so the weak view meets a disciplined API

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch05/observer/src/subject.rs: `Subject` stores
  `observers: Vec<Weak<dyn Observer<Subject = Self>>>`; `attach` pushes
  `Arc::downgrade(&observer)`, `update` walks `flat_map(|o| o.upgrade())`,
  `detach` retains on `!f.ptr_eq(…)`
- idiomatic-rust-book — ch05/observer/src/main.rs (context): `main` owns the
  `Arc<MyObserver>` values and `subject.attach(observer1.clone())` keeps only a
  weak view — the subject notifies without ever extending an observer's life
