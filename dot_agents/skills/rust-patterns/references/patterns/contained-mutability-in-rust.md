<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/contained-mutability-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Contained mutability in Rust — share the service, hide the lock: private fields plus interior mutability behind `&self` methods give shared mutable state with its invariants policed at one choke point

> TL;DR: the architectural companion to [interior-mutability-ladder-in-rust](interior-mutability-ladder-in-rust.md) —
> mutation is fine, *leaked* mutation is not: fields stay private (public ones
> forfeit validation and representation freedom), the lock or cell lives inside
> the type, and the public API is `&self` methods, so callers share an `Arc`
> without ever holding mutable access.

## The problem in unidiomatic Rust

A service that accumulates state — counters per topic, a registry, a cache —
offers its state at the wrong altitude in ported style:

- `pub counts: HashMap<String, u64>` — one line and it's a hole: "making a field
  public is a strong commitment: it pins down a representation choice, *and*
  prevents the type from providing any validation or maintaining any invariants
  on the contents of the field, since clients can mutate it arbitrarily".[^1]
  Every invariant becomes a folklore rule, re-checked at every use site,
  enforced nowhere.
- `&mut self` methods everywhere — safe, but the sharing question resurfaces the
  moment two owners appear: `&mut` through call chains is fine plumbing, yet a
  service shared with several workers cannot lend itself exclusively to one at a
  time ([prefer-mut-plumbing-over-rc-refcell](../../../rust-review/references/idioms/prefer-mut-plumbing-over-rc-refcell.md)).
- Handing out `Arc<Mutex<Stats>>` to callers — the lock becomes part of the
  interface: every user chooses the lock order, holds it across awaits, and
  decides what to do when `lock()` reports a poisoned lock (a holder panicked
  mid-update, so the data may be inconsistent).

The API-level fix is not a mechanism choice (that's the ladder —
[interior-mutability-ladder-in-rust](interior-mutability-ladder-in-rust.md)) but a *containment* decision: the type
owns its mutability, the interface speaks in operations.

## The Rust rendering

```text
      callers                     service                    state
  ─────────────────         ───────────────────────     ───────────────────
  Arc<Broker> clones  ───►  publish(&self, …)     ───►  Mutex<Storage>
  (no field access,         fetch(&self, …)  ◄───       (private; guards
   no lock in sight)        offset(&self, …)            never escape)
```

The book's chapter-9 `Broker` is the worked example: the struct holds
`Arc<Mutex<Storage>>` and an offsets map behind another `Mutex` — all private
fields — and every method (`publish`, `fetch`, `latest_offset`) takes `&self`,
locking internally, releasing at method end through the guard's `Drop`.[^2]
Callers share one `Broker` by cloning an `Arc`; none of them can hold the state
open, skip the offset accounting, or learn that a mutex is involved. `Mutex`
itself is shaped for this: `lock()` hands out a guard whose scope is the
enclosing block, "so the lock will be released when the guard goes out of
scope".[^3] A QC-ingest original rendering, same discipline — invariants
(capacity cap, no negative counts) enforced only inside:

```rust,warn
use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use std::thread;

#[derive(Default)]
struct IngestStats {
    per_sample: Mutex<HashMap<String, u64>>,
    cap: usize,
}

impl IngestStats {
    fn new(cap: usize) -> Self {
        Self {
            per_sample: Mutex::new(HashMap::new()),
            cap,
        }
    }

    // &self throughout: mutation happens inside, under the lock,
    // where the cap invariant gets policed.
    fn record(&self, sample: &str, reads: u64) -> bool {
        let mut counts = self.per_sample.lock().unwrap();
        let next = counts.get(sample).copied().unwrap_or(0) + reads;
        if next > self.cap as u64 {
            return false;
        }
        counts.insert(sample.to_owned(), next);
        true
    }

    fn total(&self) -> u64 {
        self.per_sample.lock().unwrap().values().sum()
    }
}

fn main() {
    let stats = Arc::new(IngestStats::new(100));
    thread::scope(|scope| {
        for sample in ["S1", "S2", "S1"] {
            let stats = Arc::clone(&stats);
            scope.spawn(move || {
                assert!(stats.record(sample, 10));
            });
        }
    });
    assert_eq!(stats.total(), 30);
    // The cap invariant is decided by the service, not by callers:
    assert!(!stats.record("S1", 1000));
    println!("shared service, zero &mut in sight, invariants live in one place");
}
```

Two details make containment real rather than cosmetic. The guard never escapes
a method — returning the `MutexGuard` or a `&mut` into the map would leak the
lock's scope into the caller's borrow-checker world
([wrap-shared-mutability-at-boundary](../../../rust-review/references/idioms/wrap-shared-mutability-at-boundary.md), [destructors-never-fail-or-block](../../../rust-review/references/idioms/destructors-never-fail-or-block.md)).
And `&self` is the tell: once the public surface takes shared references
exclusively, the compiler bars callers from claiming exclusive access — they
must go through operations, or not mutate at all.

The single-threaded form is the same shape without `Arc`: private `Cell`/
`RefCell` fields, `&self` methods, no locks and no poisoning
([cell-replace-to-mutate-behind-shared-ref](../../../rust-review/references/idioms/cell-replace-to-mutate-behind-shared-ref.md)). And a `pub` struct's fields can
stay private without any interior mutability at all — that half is the plain API
rule:[^1]

```rust,warn
struct QcThresholds {
    min_quality: u8, // private: the only entrance validates
}

impl QcThresholds {
    fn new(min_quality: u8) -> Option<Self> {
        (min_quality <= 41).then_some(Self { min_quality })
    }

    fn min_quality(&self) -> u8 {
        self.min_quality
    }
}

fn main() {
    let ok = QcThresholds::new(30).expect("valid threshold");
    assert_eq!(ok.min_quality(), 30);
    assert!(QcThresholds::new(42).is_none());
    println!("private field = one validation gate, forever");
}
```

The boundary is enforced — the field is not an API:

```rust,ignore
mod thresholds {
    pub struct QcThresholds {
        min_quality: u8,
    }

    impl QcThresholds {
        pub fn new(min_quality: u8) -> Self {
            Self { min_quality }
        }
    }
}

use thresholds::QcThresholds;

fn main() {
    let t = QcThresholds::new(30);
    // fails: field `min_quality` of struct `QcThresholds` is private
    println!("{}", t.min_quality);
}
```

Ecosystem lens: blessed.rs speaks to the contained lock directly — "Mutex:
parking_lot — `std::sync::Mutex` also works fine. But Parking Lot is faster" —
and to the read-mostly specialization: "Atomic pointer swapping: arc-swap —
Useful for sharing data that has many readers but few writers", the contained
swap you reach for once profiling says the lock is overhead; the init-only
variant is now std itself (`OnceLock`), blessed.rs noting of lazy statics that
the "functionality is now included in the standard library".[^4]

## When it earns its keep

- A service or component with identity — broker, cache, registry, stats — shared
  across owners or threads: `Arc<Service>`, `&self` methods, locks inside.[^2]
- Any `pub` field with an invariant: make it private and put the check in one
  constructor or setter — "clients can mutate it arbitrarily" is the
  alternative.[^1]
- Read-mostly shared state: contain an `RwLock` or `arc-swap` behind query
  methods; callers never choose lock strategy.[^4]
- Memoization/cache fields in an otherwise immutable type: the mutation is an
  implementation detail, so the API should not show it
  ([interior-mutability-ladder-in-rust](interior-mutability-ladder-in-rust.md)).

## When the language ate it

- Plain exclusive plumbing: if one owner at a time suffices, `&mut` methods need
  no containment theater — the compiler polices instead
  ([prefer-mut-plumbing-over-rc-refcell](../../../rust-review/references/idioms/prefer-mut-plumbing-over-rc-refcell.md)).
- Message-passing designs: a channel-owning actor (one task owns the state,
  reachable only by messages) contains mutability by not sharing it at all —
  same goal, different mechanism.
- Write-once state: `OnceLock`/`OnceCell` is the minimal container — mutability
  only during initialization, `&T` afterwards
  ([lazy-init-globals-with-once-lock](../../../rust-review/references/idioms/lazy-init-globals-with-once-lock.md)).
- Genuinely data-only types: a `pub`-field struct *is* idiomatic when the struct
  is a passive record with no invariants
  ([keep-struct-fields-private-unless-data-only](../../../rust-review/references/idioms/keep-struct-fields-private-unless-data-only.md)); containment is for
  behavior-bearing state.

## Related

- [interior-mutability-ladder-in-rust](interior-mutability-ladder-in-rust.md) — the mechanism menu this note keeps
  private; pick the rung there, hide it here
- [wrap-shared-mutability-at-boundary](../../../rust-review/references/idioms/wrap-shared-mutability-at-boundary.md) — the write-time rule this note
  enlarges into an architecture
- [cell-replace-to-mutate-behind-shared-ref](../../../rust-review/references/idioms/cell-replace-to-mutate-behind-shared-ref.md) — the single-threaded containment
  trick
- [raii-guard-in-rust](raii-guard-in-rust.md) — why the contained lock releases itself: the guard's
  `Drop` is the release
- [prefer-mut-plumbing-over-rc-refcell](../../../rust-review/references/idioms/prefer-mut-plumbing-over-rc-refcell.md) — the ordering rule: contain only what
  sharing actually requires
- [modules-as-interfaces-in-rust](modules-as-interfaces-in-rust.md) — the same containment argument for
  structure instead of mutation
- [avoid-global-mutable-state](../../../rust-review/references/idioms/avoid-global-mutable-state.md) — containment is not absolution: a contained
  global is still a global

## References

[^1]: rust-lang. *API Guidelines* (MIT/Apache) — "Structs have private fields"
    (C-STRUCT-PRIVATE): "Making a field public is a strong commitment: it pins
    down a representation choice, and prevents the type from providing any
    validation or maintaining any invariants on the contents of the field, since
    clients can mutate it arbitrarily":
    <https://github.com/rust-lang/api-guidelines/blob/main/src/future-proofing.md>.

[^2]: Evan Williams. *Design Patterns and Best Practices in Rust* (Packt, 2026),
    ch9 — the `Broker` holding `Arc<Mutex<Storage>>` and a `Mutex` offsets map
    as private fields, with `publish`/`fetch`/`latest_offset` as `&self` methods
    locking internally, shared by `Arc` clones from producers and consumers;
    paraphrased, reworked into an original example. Repo (MIT), ideas adapted
    with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^3]: Rust std docs — `std::sync::Mutex`: "A mutual exclusion primitive useful
    for protecting shared data… The data can only be accessed through the RAII
    guards returned from `lock` and `try_lock`, which guarantees that the data
    is only ever accessed when the mutex is locked"; poisoning: "a mutex becomes
    poisoned if it recognizes that the thread holding it has panicked… Most
    usage of a mutex will simply `unwrap()` these results, propagating panics
    among threads to ensure that a possibly invalid invariant is not witnessed":
    <https://doc.rust-lang.org/std/sync/struct.Mutex.html>.

[^4]: blessed.rs — *Crates for experienced Rust developers*: "Mutex: parking_lot
    — `std::sync::Mutex` also works fine. But Parking Lot is faster"; "Atomic
    pointer swapping: arc-swap — Useful for sharing data that has many readers
    but few writers"; "Lazy static variable initialization — This functionality
    is now included in the standard library" (accessed 2026-12-30):
    <https://blessed.rs/crates>.
