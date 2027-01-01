<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/wrap-shared-mutability-at-boundary.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Confine `Arc<Mutex<_>>` inside a newtype; raw lock fields are not an API

> TL;DR: when state must be shared and mutable, make a newtype (a one-field
> wrapper struct) the boundary: private `Arc<Mutex<…>>` fields, methods that
> lock per operation — guards and lock discipline never escape the struct.

## Use when / avoid when

Wrap at the boundary when:

- State is shared across threads — `&mut` cannot travel between them — and the
  `Mutex` is genuinely needed, as in a broker or a stats collector reached from
  several workers.
- Several fields share an invariant (the broker's topic offset must agree with
  its stored events): only a method that takes the locks together can keep them
  consistent.
- You want the poisoning policy — what happens when a thread panicked while
  holding the lock — decided once: convert the poisoned lock into a domain
  error, or recover, instead of each call site choosing `unwrap`, `expect`, or
  silence.

Don't reach for this when:

- The state needs no sharing: plain fields plus `&mut self` — the Packt book
  rewrites the calculator that way and keeps the `Arc<Mutex<…>>` variant only
  "when truly needed".
- The shared data is immutable: `Arc<T>` alone is enough and cheaper
  ([intern-shared-immutable-state-with-rc](intern-shared-immutable-state-with-rc.md)).
- Single-threaded interior mutability (mutation through a shared reference) will
  do: `Cell`/`RefCell` skip the locking cost entirely.

## Idiomatic

```rust,run
use std::sync::{Arc, Mutex};

struct Counters {
    hits: usize,
    misses: usize,
}

/// The lock is private; the methods are the whole API.
#[derive(Clone)]
struct CacheStats {
    inner: Arc<Mutex<Counters>>,
}

impl CacheStats {
    fn new() -> Self {
        Self {
            inner: Arc::new(Mutex::new(Counters {
                hits: 0,
                misses: 0,
            })),
        }
    }

    fn record_hit(&self) {
        let mut counters = self
            .inner
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        counters.hits += 1;
    }

    fn snapshot(&self) -> (usize, usize) {
        let counters = self
            .inner
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        (counters.hits, counters.misses)
    }
}

fn main() {
    let stats = CacheStats::new();
    let worker = stats.clone();
    let handle = std::thread::spawn(move || {
        for _ in 0..3 {
            worker.record_hit();
        }
    });
    for _ in 0..2 {
        stats.record_hit();
    }
    handle.join().unwrap();
    assert_eq!(stats.snapshot(), (5, 0));
    println!("lock confined to methods: {} hits", stats.snapshot().0);
}
```

The shape is the Packt book's: its thread-safe calculator is
`ThreadSafeCalculator { inner: Arc<Mutex<Calculator>> }` — private field, and
each method (`evaluate`, `set_variable`) locks, performs one operation, and maps
poisoning to its own error string. The samsa `Broker` keeps
`storage: Arc<Mutex<Storage>>` and `topic_offsets: Arc<Mutex<HashMap<…>>>`
private; `publish` takes both locks in one place so the offset and the stored
events cannot diverge, and `fetch`/`latest_offset` lock only what they read. The
`impl` block is the boundary: callers cannot observe a half-updated pair of
fields, cannot hold a guard across unrelated calls, and cannot pick their own
poisoning policy.

## Non-idiomatic

```rust,run
use std::sync::{Arc, Mutex};

struct RawStats {
    // The lock leaks into the API: every caller is now a stakeholder.
    pub hits: Arc<Mutex<usize>>,
}

fn record_hit(stats: &RawStats) {
    let mut hits = stats.hits.lock().unwrap();
    *hits += 1;
}

fn total_hits(stats: &RawStats) -> usize {
    *stats.hits.lock().unwrap()
}

fn record_and_report(stats: &RawStats) -> usize {
    record_hit(stats);
    // Fine only because each helper drops its guard before returning. If any
    // caller upstream still held `hits`, locking again here would deadlock.
    total_hits(stats)
}

fn main() {
    let stats = RawStats {
        hits: Arc::new(Mutex::new(0)),
    };
    let reported = record_and_report(&stats);
    assert_eq!(reported, 1);
    println!("every caller locks the exposed field itself");
}
```

Worse: the lock discipline is scattered. Each caller decides when to lock, how
long to hold the guard, and what to do about poisoning; a helper that reads a
second field while a first guard is live deadlocks, a caller that checks two
related fields in two steps observes a torn invariant, and adding a second mutex
means every call site must now agree on a lock order. None of that is visible at
any single call. The wrapper newtype reclaims the invariant: inside the
boundary, lock-hold-release is one atomic habit, and outside it the type is just
`&self` methods.

## Related

- [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md) — asks first whether the sharing is
  needed; this note starts where that answer is "yes, threads"
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — the same wrapper
  technique, deployed here for encapsulation rather than type identity
- [show-mutation-in-self-receiver](show-mutation-in-self-receiver.md) — wrapper methods honestly take `&self`
  while mutating; this note fixes where that mutation may live
- [intern-shared-immutable-state-with-rc](intern-shared-immutable-state-with-rc.md) — if the shared data is immutable,
  plain `Arc` replaces the whole construction

## Sources

Upstream:
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- Design-Patterns-and-Best-Practices-in-Rust —
  ch3/bad-calculator/src/rc_and_refcell.rs: "Thread-safe version when truly
  needed" — `ThreadSafeCalculator` with a private
  `inner: Arc<Mutex<Calculator>>`, whose methods lock per call and turn a
  poisoned lock into `"Lock poisoned"`
- Design-Patterns-and-Best-Practices-in-Rust — ch9/samsa/src/broker.rs: `Broker`
  holds `storage: Arc<Mutex<Storage>>` and
  `topic_offsets: Arc<Mutex<HashMap<String, u64>>>` as private fields; `publish`
  locks both to keep offset and storage consistent, `fetch` and `latest_offset`
  lock internally behind `&self`
