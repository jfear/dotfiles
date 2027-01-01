<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/cell-replace-to-mutate-behind-shared-ref.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Move non-`Copy` fields out through `&self` with `Cell::replace` and `Cell::take`

> TL;DR: `Cell` is not only for `Copy` types — `replace` swaps a non-`Copy`
> field out through a shared reference and `take` leaves its `Default` behind,
> giving swap-shaped `&self` mutation with no `RefCell` borrow flag and no
> panic.

## Use when / avoid when

Use `Cell::replace`/`take` when:

- An `&self` method must consume or drain a non-`Copy` field wholesale — flush a
  `Vec` buffer, take an iterator out of a `Cell<Option<I>>` to print it — and
  the operation never needs a reference into the field that outlives the call.
- You want the lightest interior mutability (mutation through a shared
  reference): `Cell` has no borrow state, so the `BorrowMutError` panic that
  `RefCell` can raise is not even representable.
- A single-threaded counter/flag has outgrown `Cell::get` (which requires
  `T: Copy`) and the next thought is `RefCell` — try the swap trick first.

Avoid it when:

- Callers need views into the field or in-place edits across several statements:
  that is `RefCell`'s job, or a redesign to `&mut self`.
- The state is shared across threads: `Cell` is not `Sync` (it cannot be shared
  between threads); put a `Mutex` behind a newtype at the boundary
  ([wrap-shared-mutability-at-boundary](wrap-shared-mutability-at-boundary.md)) instead.
- The mutation is a logical change to the value the caller passed you — then the
  receiver should say so (`&mut self`), not hide behind a `Cell`.

## Idiomatic

```rust,run
use std::cell::Cell;

/// Collects bytes; draining and refilling happen through `&self` because the
/// buffer is swapped as a whole value, never borrowed.
struct BatchCollector {
    buffer: Cell<Vec<u8>>,
}

impl BatchCollector {
    fn new() -> Self {
        Self {
            buffer: Cell::new(Vec::new()),
        }
    }

    fn push(&self, byte: u8) {
        // take() swaps in Vec::default() and hands back the old buffer.
        let mut buf = self.buffer.take();
        buf.push(byte);
        self.buffer.set(buf);
    }

    fn drain(&self) -> Vec<u8> {
        // replace() is mem::replace through a shared reference.
        self.buffer.replace(Vec::new())
    }
}

fn main() {
    let collector = BatchCollector::new();
    collector.push(b'a');
    collector.push(b'b');
    let first = collector.drain();
    assert_eq!(first, vec![b'a', b'b']);
    assert!(collector.drain().is_empty());
    println!("Cell<Vec<u8>>: whole-field moves through &self");
}
```

elements-of-rust names exactly this gap: `Cell::<T>::get` requires `T: Copy`,
but `fn replace(&self, val: T) -> T` and `fn take(&self) -> T where T: Default`
"implement an analogue of `std::mem::swap` (swap trick) or `std::mem::replace`
(Jones's trick) which doesn't need a `&mut` reference". Its showcase is
`IterFmt(Cell<Option<I>>)` implementing `fmt::Display`: `fmt` gets only `&self`
yet must consume the iterator, so it calls `self.0.take()` — first seen in
rustdoc itself. The safety bargain: a `Cell` lets a value leave only as a whole,
so no reference into it can dangle afterwards.

## Non-idiomatic

```rust,run
use std::cell::RefCell;

struct BatchCollector {
    buffer: RefCell<Vec<u8>>,
}

impl BatchCollector {
    fn new() -> Self {
        Self {
            buffer: RefCell::new(Vec::new()),
        }
    }

    fn push(&self, byte: u8) {
        self.buffer.borrow_mut().push(byte);
    }

    fn drain(&self) -> Vec<u8> {
        std::mem::take(&mut *self.buffer.borrow_mut())
    }
}

fn main() {
    let collector = BatchCollector::new();
    collector.push(b'a');
    collector.push(b'b');
    let first = collector.drain();
    assert_eq!(first, vec![b'a', b'b']);
    assert!(collector.drain().is_empty());
    println!("same result, paid for with runtime borrow flags");
}
```

Worse — for swap-shaped operations specifically: the `RefCell` version carries a
borrow flag checked on every access and can panic with `BorrowMutError` where
the `Cell` version has no state to violate; `borrow_mut` opens a `DerefMut`
window in which a caller can hold `&mut Vec<u8>`, nest borrows, and create the
panics `Cell` makes unrepresentable. `RefCell` is the right tool when you need
views into the field — but when every operation is a whole value moving in or
out, the flags buy nothing and the failure mode they enable is real.

## Related

- [use-mem-take-to-move-out-of-borrow](use-mem-take-to-move-out-of-borrow.md) — `mem::take`/`mem::replace` are the
  `&mut` twins of `Cell::take`/`replace`
- [show-mutation-in-self-receiver](show-mutation-in-self-receiver.md) — `&self` mutation must answer for itself:
  genuine interior state only, not a hidden logical change
- [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md) — order of lightness: `&mut` first,
  then `Cell`, then `RefCell`/`Arc<Mutex<_>>`
- [wrap-shared-mutability-at-boundary](wrap-shared-mutability-at-boundary.md) — the cross-thread version of the same
  containment decision (`Cell` is not `Sync`)

## Sources

Upstream: <https://github.com/ferrous-systems/elements-of-rust>

- elements-of-rust — README, "Shared Reference Swap Trick" (under "Avoiding
  Limitations"): `Cell::<T>::get` requires `T: Copy`, while `replace` and `take`
  give "an analogue of `std::mem::swap` (swap trick) or `std::mem::replace`
  (Jones's trick) which doesn't need a `&mut` reference"; the
  `IterFmt(Cell<Option<I>>)` `Display` implementation using `self.0.take()`,
  first seen in rustdoc
