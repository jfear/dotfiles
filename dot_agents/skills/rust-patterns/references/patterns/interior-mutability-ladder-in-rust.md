<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/interior-mutability-ladder-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Interior-mutability ladder in Rust — one need, five rungs: every shared-mutability type is an `UnsafeCell` with an enforcement mechanism bolted on, so pick the cheapest mechanism your access shape and thread boundary allow

> TL;DR: interior mutability is mutation through a shared reference, and the
> menu is ordered by what the check costs: `Cell` (whole-value moves, no borrow
> state, single thread), `RefCell` (views, runtime borrow counter, panics),
> atomics (the concurrent `Cell`, size-limited), `Mutex`/`RwLock` (the
> concurrent `RefCell`, blocks instead of panicking) — all built on `UnsafeCell`
> (the `unsafe` primitive that permits mutation through `&`), so the ladder is a
> cost decision, not a discovery.

## The problem in unidiomatic Rust

The borrowing rule is one-or-the-other: one `&mut T` *or* any number of
`&T`.[^1] That breaks the moment several owners need to mutate — `Arc`-shared
state won't sort, `Rc`-shared counters won't increment through a shared
reference, an `&self` method cannot update its own cache. The reflexes at this
point are both wrong: threading `&mut` through everything that merely *looks at*
the value, or wrapping all shared state in `Arc<Mutex<_>>` because it is the
only rung the person has memorized — paying lock and poisoning costs to
increment a single-threaded `u64` counter. The escape hatch is a *ladder*:
shared mutation is legal exactly when someone enforces that no reader overlaps
the writer, and std sells that enforcement in five grades of strength and
price.[^2]

## The Rust rendering

Every rung is the same primitive — `UnsafeCell<T>`, "the only legal way to
obtain aliasable data that is considered mutable"[^3] — plus an enforcement
mechanism: none needed (whole-value moves on one thread), a compile-time-free
counter (runtime borrows), the processor (atomics), or the OS (locks). The
community document on the subject groups the rungs by mechanism: never hand out
references (`Cell`, atomics), track handed-out references at runtime (`RefCell`,
locks), mutability only during initialization (`OnceCell`), and owner/token
bookkeeping.[^4] Mara Bos names the pairwise equivalences that make the ladder a
two-question lookup — *do you need references out, or whole values?* and *single
thread, or across?*:[^2] That second question is the compiler's `Send`/`Sync`
boundary: `Send` types can move across threads, `Sync` types can be shared
across threads by shared reference.

  | rung         | hands out         | enforcement      | on violation | across threads? |
  | ---          | ---               | ---              | ---          | ---             |
  | `Cell<T>`    | values only       | nothing to check | never        | no (`!Sync`)    |
  | `RefCell<T>` | `Ref`/`RefMut`    | borrow counter   | panics       | no (`!Sync`)    |
  | atomics      | values only       | hardware         | never        | yes             |
  | `Mutex<T>`   | one writer        | lock, sleeps     | blocks       | yes (`T: Send`) |
  | `RwLock<T>`  | readers or writer | lock, sleeps     | blocks       | yes             |

"Atomics… represent the concurrent version of a `Cell`"; "`RwLock`… is the
concurrent version of a `RefCell`… unlike a `RefCell`, it does not panic on
conflicting borrows. Instead, it blocks the current thread".[^2] The
single-thread rungs are `!Sync` by construction — "an `i32` is `Sync`, but a
`Cell<i32>` is not"[^2] — which is the ladder's safety claim, not an
inconvenience: `Cell` has no way to coordinate with another thread that a `set`
does not overlap a `get`.[^4]

Single-threaded rungs, a QC pipeline counting through `&self` and buffering
rejected read names:

```rust,warn
use std::cell::{Cell, RefCell};

struct QcPipeline {
    total: Cell<u64>,
    low_quality: Cell<u64>,
    rejected: RefCell<Vec<String>>,
}

impl QcPipeline {
    fn new() -> Self {
        Self {
            total: Cell::new(0),
            low_quality: Cell::new(0),
            rejected: RefCell::new(Vec::new()),
        }
    }

    fn accept(&self, read: &str, quality_ok: bool) {
        self.total.set(self.total.get() + 1);
        if quality_ok {
            return;
        }
        self.low_quality.set(self.low_quality.get() + 1);
        self.rejected.borrow_mut().push(read.to_owned());
    }

    fn rejected(&self) -> Vec<String> {
        self.rejected.borrow().clone()
    }
}

fn main() {
    let qc = QcPipeline::new();
    qc.accept("read-1", true);
    qc.accept("read-2", false);
    qc.accept("read-3", false);
    assert_eq!(qc.total.get(), 3);
    assert_eq!(qc.low_quality.get(), 2);
    assert_eq!(
        qc.rejected(),
        vec![String::from("read-2"), String::from("read-3")]
    );
    println!("Cell for whole values, RefCell for views — both through &self");
}
```

Counters and flags move as whole values, so the rung with *no borrow state* wins
— there is nothing to violate; the name buffer needs `borrow_mut()` in place,
which is precisely what `Cell` cannot give.[^2] The cross-thread rung, same
shape, blocking instead of panicking:

```rust,warn
use std::sync::{Arc, Mutex};
use std::thread;

fn main() {
    let passed_bases = Arc::new(Mutex::new(0u64));
    let shards = ["ACGT", "ACGN", "ACgg", "TTTT"];
    thread::scope(|scope| {
        for shard in shards {
            let passed_bases = &passed_bases;
            scope.spawn(move || {
                let n = shard.bytes().filter(u8::is_ascii_uppercase).count();
                *passed_bases.lock().unwrap() += n as u64;
            });
        }
    });
    assert_eq!(*passed_bases.lock().unwrap(), 14);
    println!("the Mutex rung: interior mutability that sleeps instead of panicking");
}
```

And the thread boundary is enforced, not advisory — carrying a `Cell` onto the
cross-thread rung is a compile error:

```rust,ignore
use std::cell::Cell;
use std::thread;

fn main() {
    let counted = Cell::new(0u64);
    // fails: `Cell<u64>` cannot be shared between threads safely
    thread::scope(|scope| {
        scope.spawn(|| counted.set(counted.get() + 1));
    });
    assert_eq!(counted.get(), 1);
}
```

Ecosystem lens: blessed.rs puts `parking_lot` at the Mutex rung ("Mutex:
parking_lot — `std::sync::Mutex` also works fine. But Parking Lot is faster"),
`arc-swap` for the many-readers/few-writers shape ("useful for sharing data that
has many readers but few writers"), and `dashmap` where one global lock is the
bottleneck; the init-only rung (`OnceCell`/`OnceLock`) came from the `once_cell`
crate, whose sync flavor is itself implemented on `std::sync::Once` or a
`parking_lot::Mutex`.[^5]

## When it earns its keep

- An `&self` method must update a counter, cache, or memo — whole values in,
  `Cell`; in-place views, `RefCell`.[^2]
- Shared ownership with mutation: `Rc<RefCell<T>>` is the classic single-thread
  pair; the lock rungs are its `Arc` twins.[^1]
- Lock-free shared counters/flags at the sizes hardware supports — atomics are
  the `Cell`-shaped concurrent rung.[^2]
- Initialization-only mutability: `OnceCell`/`OnceLock` give `&T` access with
  compile-time borrowing because the value cannot change after being set.[^4]

## When the language ate it

- You can just plumb `&mut`: exclusive borrowing is still free and the ladder
  only bends *shared* borrowing — redesign to mutable plumbing first
  ([prefer-mut-plumbing-over-rc-refcell](../../../rust-review/references/idioms/prefer-mut-plumbing-over-rc-refcell.md)).
- The mutation is whole-value but cross-thread: reach for an atomic (or
  `arc-swap`) before a `Mutex`; the lock is paying for coordination you can get
  from a single instruction.[^2]
- `RefCell` panics are landing in production: `try_borrow` returns `Result`[^4]
  — but repeated panics mean the access pattern wants `&mut` plumbing or a
  redesign, not a luckier lock order.
- The mutexes poison — a panic while the lock is held marks the mutex poisoned,
  so the next `lock()` returns `Result` — and `lock().unwrap()` is the standard
  call because a panic elsewhere must not corrupt *this* data silently.[^2] If
  poisoning is your reality, `parking_lot`'s non-poisoning locks or smaller
  critical sections are the answer.[^5]
- `UnsafeCell` "as an optimization": that is the bottom of the ladder, where the
  enforcement mechanism is you; keep it contained and documented
  ([contain-unsafe-in-minimal-module](../../../rust-review/references/idioms/contain-unsafe-in-minimal-module.md), [document-unsafe-preconditions](../../../rust-review/references/idioms/document-unsafe-preconditions.md)).

## Related

- [prefer-mut-plumbing-over-rc-refcell](../../../rust-review/references/idioms/prefer-mut-plumbing-over-rc-refcell.md) — the ordering rule this ladder
  formalizes: `&mut` first, then `Cell`, then `RefCell`, then shared locks
- [cell-replace-to-mutate-behind-shared-ref](../../../rust-review/references/idioms/cell-replace-to-mutate-behind-shared-ref.md) — the cheapest rung's best trick:
  `Cell::replace`/`take` move non-`Copy` values with no borrow state
- [wrap-shared-mutability-at-boundary](../../../rust-review/references/idioms/wrap-shared-mutability-at-boundary.md) — once you pick a concurrent rung, hide
  it behind methods, not public fields
- [raii-guard-in-rust](raii-guard-in-rust.md) — the lock rungs *are* guard APIs: `lock()` returns the
  guard, `Drop` releases
- [avoid-global-mutable-state](../../../rust-review/references/idioms/avoid-global-mutable-state.md) — the rung question only if the state question
  is already settled
- [singleton-in-rust](singleton-in-rust.md) — the init-only rung (`OnceLock`) in its pattern role

## References

[^1]: rust-unofficial. *Patterns* — community patterns book (shared
    ownership/mutability idioms); used here as one local voice for the
    `Rc<RefCell<T>>` pairing and the mutability-placement idioms:
    <https://github.com/rust-unofficial/patterns> (MPL-2.0, attributed
    paraphrase).

[^2]: Joshua (Mara) Bos. *Rust Atomics and Locks* (O'Reilly, 2023), ch1
    §"Interior Mutability" — "A data type with interior mutability slightly
    bends the borrowing rules… mutation through an 'immutable' reference";
    `Cell` "only allows you to copy the value out (if `T` is `Copy`), or replace
    it with another value as a whole… can only be used within a single thread";
    `RefCell` "does allow you to borrow its contents, at a small runtime cost…
    also holds a counter that keeps track of any outstanding borrows", panics on
    conflict, single-thread; "An `RwLock`… is the concurrent version of a
    `RefCell`… does not panic on conflicting borrows. Instead, it blocks the
    current thread"; "The atomic types represent the concurrent version of a
    `Cell`", size-limited, no generic `Atomic<T>`; `UnsafeCell` as "the
    primitive building block for interior mutability… All types with interior
    mutability… are built on top of `UnsafeCell`"; §"Thread Safety: Send and
    Sync" — "an `i32` is `Sync`, but a `Cell<i32>` is not"; §"Rust's Mutex" —
    guard-returning `lock()`: <https://mara.nl/atomics/basics.html> (book freely
    hosted by the author).

[^3]: Rust Reference — "Interior mutability": "`std::cell::UnsafeCell<T>`… is
    the only allowed way to disable this requirement [that the value pointed to
    by a shared reference is not mutated]"; also `std::cell` module docs:
    `RefCell` tracks borrows "at *runtime*, unlike Rust's native reference types
    which are entirely tracked statically":
    <https://doc.rust-lang.org/reference/interior-mutability.html>,
    <https://doc.rust-lang.org/std/cell/>.

[^4]: Sebastian Dröge. "Interior mutability patterns" — the four patterns: never
    handing out references (`Cell`; atomics; short-held locks), ensuring at
    runtime that a mutable reference is unique (`RefCell`, `Mutex`, `RwLock` via
    smart-reference guards with `Drop`), mutability only during initialization
    (`OnceCell` "somewhat of a hybrid of `Cell` and `RefCell`… a reference `&T`
    can be obtained without moving or copying… but also without runtime
    checks"), and owner/token tracking; `Cell` "does not work with multiple
    threads. It has no way to coordinate with another thread that `set` is not
    used while the other uses `get`"; `Mutex`'s modern fast path is "just an
    atomic write" with the OS doing the waiting:
    <https://pitdicker.github.io/Interior-mutability-patterns/>.

[^5]: blessed.rs — *Crates for experienced Rust developers*: "Mutex: parking_lot
    — `std::sync::Mutex` also works fine. But Parking Lot is faster"; "Atomic
    pointer swapping: arc-swap — Useful for sharing data that has many readers
    but few writers"; concurrent HashMap → `dashmap`; `once_cell` docs: its
    `sync::OnceCell` "uses either a custom re-implementation of
    `std::sync::Once` or `parking_lot::Mutex`" (accessed 2026-12-30):
    <https://blessed.rs/crates>, <https://docs.rs/once_cell>.
