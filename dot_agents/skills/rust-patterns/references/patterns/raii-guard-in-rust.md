<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/raii-guard-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# RAII guard in Rust — the language is already the pattern: `Drop` makes cleanup-at-scope-end the default, and the guard type adds what destructors alone never gave — compile-proof that the resource is unreachable once released

> TL;DR: acquire returns a guard object that borrows the resource, exposes
> nothing behind it that outlives the guard, and releases in `Drop`; the borrow
> checker then makes both "forgot to release" and "used after release"
> unrepresentable — std's `MutexGuard` is the exemplar, and pool leases or
> commit-or-rollback transactions are the same three lines in domain clothes.

## The problem in unidiomatic Rust

Where a resource must be finalised after use — unlock, return to pool, delete
the temp directory — a manual `acquire()`/`release()` pair fails on every
non-happy path: an early `return`, `?`, or panic skips the release, and nothing
stops a released handle being used or released twice, because the handle is just
a value.[^1] C++ RAII (resource acquisition is initialisation) and Java
try-with-resources fix the skip by tying finalisation to scope exit, but the API
still *says* "you must close this, and please don't touch it afterwards" —
discipline, not type. The Rust-native extension the community book names is the
guard object: resource initialisation in the constructor and finalisation in
`Drop`, *plus* the type system making the guard the only route to the resource,
so accessing it without holding the guard is a compile error, not a rule in a
manual.[^1]

## The Rust rendering

```text
   acquire ──► Guard { &mut resource }      public: the only door
                 │  Deref → &T              references tied to the guard
                 │  Drop  → release()       runs on every exit path
                 ▼
   resource ◄───┘   borrow checker: nothing borrowed from the guard
                    may outlive it; the guard may not outlive the resource
```

`MutexGuard` is std's exemplar: `lock()` takes no `unlock()` sibling — it
returns a guard whose `Drop` unlocks, and whose `DerefMut` is the only view of
the data.[^2] The community book dissects why that is statically airtight:
written without lifetime elision, `fn deref<'a>(&'a self) -> &'a T` ties every
reference the guard hands out to the guard's own lifetime, so "references to the
resource mediated by the guard cannot outlive the guard".[^1] And `Deref` is
explicitly *not* the core of the pattern — a `get()` method guards just as well;
`Deref` only buys ergonomics.[^1]

A sequencer-lease pool, the pattern written from scratch:

```rust,warn
use std::ops::Deref;

struct FlowCell {
    name: String,
    leased: bool,
}

struct Lease<'a> {
    cell: &'a mut FlowCell,
}

impl FlowCell {
    fn acquire(&mut self) -> Lease<'_> {
        assert!(!self.leased, "flow cell already leased");
        self.leased = true;
        Lease { cell: self }
    }
}

impl Deref for Lease<'_> {
    type Target = FlowCell;

    fn deref(&self) -> &FlowCell {
        self.cell
    }
}

impl Drop for Lease<'_> {
    fn drop(&mut self) {
        self.cell.leased = false;
    }
}

fn run_sample(cell: &mut FlowCell) {
    let lease = cell.acquire();
    println!("running on {}", lease.name);
    // scope end: Drop returns the cell, on every path, panic included
}

fn main() {
    let mut cell = FlowCell {
        name: String::from("FC-1"),
        leased: false,
    };
    run_sample(&mut cell);
    assert!(!cell.leased);
    let lease = cell.acquire();
    assert!(lease.leased);
    println!("held while the guard lives, free once it drops");
}
```

The static half — the reason a guard is more than automatic cleanup:

```rust,ignore
use std::ops::Deref;

struct FlowCell {
    name: String,
    leased: bool,
}

struct Lease<'a> {
    cell: &'a mut FlowCell,
}

impl FlowCell {
    fn acquire(&mut self) -> Lease<'_> {
        self.leased = true;
        Lease { cell: self }
    }
}

impl Deref for Lease<'_> {
    type Target = FlowCell;

    fn deref(&self) -> &FlowCell {
        self.cell
    }
}

impl Drop for Lease<'_> {
    fn drop(&mut self) {
        self.cell.leased = false;
    }
}

fn main() {
    let mut cell = FlowCell {
        name: String::from("FC-1"),
        leased: false,
    };
    let name: &String = {
        let lease = cell.acquire();
        &lease.name
    };
    // fails: `lease` does not live long enough
    println!("{name}");
}
```

The reference into the instrument was mediated by the guard, so it dies with the
guard — the use-after-release class of bug, caught at compile time.[^1]

The second canonical rendering is the **commit-or-rollback guard**: hold an
`undo` closure, clear it in a `commit(mut self)` — because `commit` consumes the
guard, the only way to reach `Drop` without committing is to *not have
committed*, and `Drop` then rolls back. Williams' ch12 uses exactly this
`TransactionGuard` (with a `ConnectionGuard` that returns pooled connections and
health-checks them on the way back).[^3]

```rust,warn
#[derive(Clone, Copy, Debug, PartialEq)]
struct QcCounts {
    mapped: u64,
    duplicates: u64,
}

struct Tx<'a> {
    counts: &'a mut QcCounts,
    undo: Option<Box<dyn FnOnce(&mut QcCounts)>>,
}

impl<'a> Tx<'a> {
    fn begin(counts: &'a mut QcCounts) -> Self {
        let snapshot = *counts;
        Self {
            counts,
            undo: Some(Box::new(move |c| *c = snapshot)),
        }
    }

    fn add(&mut self, mapped: u64, duplicates: u64) {
        self.counts.mapped += mapped;
        self.counts.duplicates += duplicates;
    }

    fn commit(mut self) {
        self.undo = None;
    }
}

impl Drop for Tx<'_> {
    fn drop(&mut self) {
        if let Some(undo) = self.undo.take() {
            undo(self.counts);
        }
    }
}

fn main() {
    let mut counts = QcCounts {
        mapped: 40,
        duplicates: 4,
    };
    {
        let mut tx = Tx::begin(&mut counts);
        tx.add(6, 1);
        // no commit: panic, `?`, or plain scope exit all roll back
    }
    assert_eq!(counts, QcCounts { mapped: 40, duplicates: 4 });

    let mut tx = Tx::begin(&mut counts);
    tx.add(6, 1);
    tx.commit();
    assert_eq!(counts, QcCounts { mapped: 46, duplicates: 5 });
    println!("uncommitted drops undo; commit consumes the proof");
}
```

Ecosystem lens: blessed.rs carries the pattern's crate-shaped forms — `tempfile`
("supports both temporary files and temporary directories"; `TempDir` deletes
its directory in `Drop`), `deadpool` ("a dead simple async pool for connections
and objects of any type", handing out guarded objects), and `parking_lot` for
faster mutex guards ("`std::sync::Mutex` also works fine. But Parking Lot is
faster").[^4]

## When it earns its keep

- Any acquire/release pair where the release must survive every exit path:
  locks, pool leases, temp directories, scoped threads (`thread::scope` joins
  its threads at scope end for the same reason).[^2]
- Where *use after release* is a real hazard, not just a leak: only the guard
  exposes the resource, so the borrow checker erases the class statically.[^1]
- When "the default outcome is undo" is the semantics you want: rollback in
  `Drop`, `commit(self)` consumes the guard so committing is the only way to
  disarm it.[^3]
- When release is infallible: `Drop` is exactly the right hook, because there is
  no error to lose.

## When the language ate it

- The owned type *is* the guard: `File`, `Vec`, `Socket` clean themselves in
  their `Drop` — a separate guard type only earns its keep when access to a
  longer-lived resource must be mediated, not merely cleaned up.[^1]
- Release can fail: `Drop` cannot return `Result`, so buffering teardown needs a
  `close()` checkpoint and `Drop` as the log-and-swallow fallback —
  [destructors-never-fail-or-block](../../../rust-review/references/idioms/destructors-never-fail-or-block.md).
- Scope exit is the release time — a guard kept in a long-lived binding holds
  the resource that long; shrink its scope with a `{ }` block instead of a
  mid-body `drop(guard)` call ([avoid-explicit-drop](../../../rust-review/references/idioms/avoid-explicit-drop.md)).
- A struct that stores its own guard is self-referential
  ([no-self-referential-structs](../../../rust-review/references/idioms/no-self-referential-structs.md)); pooled leases go the `Arc`/index route
  instead.[^3]
- Forgetting to release returns as a *leak*, not undefined behaviour:
  `mem::forget` and leaked guards skip `Drop` by design.

## Related

- [destructors-never-fail-or-block](../../../rust-review/references/idioms/destructors-never-fail-or-block.md) — the adjacent rule: what `Drop` must not
  carry, and why fallible teardown gets a `close()`
- [release-resources-in-drop](../../../rust-review/references/idioms/release-resources-in-drop.md) — scope-bound cleanup as the default, the single
  sentence this pattern expands
- [proxy-in-rust](proxy-in-rust.md) — the GoF protection proxy is largely eaten by lock guards;
  this note is the surviving mechanism
- [memento-in-rust](memento-in-rust.md) — the rollback guard is a memento captured at `begin` and
  applied by `Drop` instead of a client
- [mem-take-replace-in-rust](mem-take-replace-in-rust.md) — the guard's own toolbox: `Option::take` in
  `Drop` (EW's `ConnectionGuard` uses it) to release exactly once
- [interior-mutability-ladder-in-rust](interior-mutability-ladder-in-rust.md) — the `Mutex`/`RwLock` rungs are
  guard-returning APIs; every lock is RAII-shaped

## References

[^1]: rust-unofficial. *Patterns* — "RAII with guards": RAII = "Resource
    Acquisition is Initialisation… which is a terrible name"; the essence (init
    in constructor, finalisation in destructor) extended in Rust "by using a
    RAII object as a guard of some resource and relying on the type system to
    ensure that access is always mediated by the guard object"; the simplified
    `MutexGuard` example; the non-elided `fn deref<'a>(&'a self) -> &'a T`
    lifetime argument; "`Implementing Deref` is not a core part of this pattern…
    a `get` method… works just as well"; advantages: prevents unfinalised
    resources and use-after-finalisation:
    <https://github.com/rust-unofficial/patterns/blob/main/src/patterns/behavioural/RAII.md>
    (MPL-2.0, attributed paraphrase).

[^2]: Joshua (Mara) Bos. *Rust Atomics and Locks* (O'Reilly, 2023), ch1 §"Rust's
    Mutex" — `Mutex` "does not have an `unlock()` method. Instead, its `lock()`
    method returns a special type called a `MutexGuard`… Unlocking the mutex is
    done by dropping the guard"; §"Scoped Threads": `thread::scope` guarantees
    spawned threads cannot outlive the scope:
    <https://mara.nl/atomics/basics.html> (book freely hosted by the author).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch12 —
    `ch12/samsa/src/resources.rs`: `ConnectionGuard` returns the connection to
    the pool in `Drop` (`self.connection.take()`, health-checked),
    `TransactionGuard` "automatically rolls back if `commit()` is not called
    before drop", `TimedLockGuard` wraps a `MutexGuard` with a try-acquire
    timeout. Repo (MIT), ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^4]: blessed.rs — *Crates for experienced Rust developers*; "Temporary files:
    tempfile — Supports both temporary files and temporary directories";
    "Connection pool: deadpool — A dead simple async pool for connections and
    objects of any type"; "Mutex: parking_lot — `std::sync::Mutex` also works
    fine. But Parking Lot is faster" (accessed 2026-12-30):
    <https://blessed.rs/crates>.
