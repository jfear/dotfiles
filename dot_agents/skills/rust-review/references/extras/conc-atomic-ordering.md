# Climb down from a mutex to atomics reluctantly, and write down why each `Ordering` suffices

> TL;DR: reach for atomics only where a lock genuinely will not do; reason
> from `AcqRel`/`SeqCst` correctness first and weaken to `Relaxed` only
> with a documented justification for the missing happens-before edge.

## Use when / avoid when

Use when:

- The shared state is a lone counter, flag, or refcount — `Relaxed`
  suffices: no other memory must be ordered around the operation.
- A flag publishes data written beforehand: pair a `Release` store with an
  `Acquire` load so a reader that sees the flag sees the payload.
- A read-modify-write (`compare_exchange`, `fetch_add`) consumes and
  publishes state at once — use `AcqRel`.

Avoid when:

- The atomic guards more than itself (fields updated alongside it): that is
  a lock-shaped problem
  ([wrap-shared-mutability-at-boundary](../idioms/wrap-shared-mutability-at-boundary.md)).
- You cannot say in a comment which operations the ordering synchronizes
  with — an unjustified `Relaxed` is a data race waiting for a weaker
  machine; verify small lock-free units with `loom`.

## Ordering ladder

| Ordering | Honest justification |
|---|---|
| `Relaxed` | atomicity only; no other memory ordered around this op (stats) |
| `Acquire` | a load that must observe everything before the matching `Release` |
| `Release` | a store that publishes all prior writes to a matching `Acquire` |
| `AcqRel` | a read-modify-write acting as both sides at once |
| `SeqCst` | one total order across *several* atomics (Dekker-style patterns) |

## Idiomatic

```rust
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};

static VALUE: AtomicU64 = AtomicU64::new(0);
static READY: AtomicBool = AtomicBool::new(false);
static OPS: AtomicU64 = AtomicU64::new(0);

// Handoff: the Release store publishes the payload written before it...
fn publish(value: u64) {
    VALUE.store(value, Ordering::Relaxed);
    READY.store(true, Ordering::Release);
}
// ...to any thread whose Acquire load sees the flag.
fn read_when_ready() -> Option<u64> {
    let ready = READY.load(Ordering::Acquire);
    let value = VALUE.load(Ordering::Relaxed);
    ready.then_some(value)
}
// Pure statistic: no data hangs off this counter, so Relaxed is provably
// enough — writing that sentence down is the review requirement.
fn record_op() {
    OPS.fetch_add(1, Ordering::Relaxed);
}
```

## Non-idiomatic

```rust
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};

static VALUE: AtomicU64 = AtomicU64::new(0);
static READY: AtomicBool = AtomicBool::new(false);

// No happens-before edge between the payload write and the flag, so the
// consumer's flag-then-payload read may see true + stale.
fn publish(value: u64) {
    VALUE.store(value, Ordering::Relaxed);
    READY.store(true, Ordering::Relaxed);
}
```

Worse: nothing orders `VALUE` before `READY`, so a thread may see
`READY == true` yet read a stale `VALUE` — a legitimate outcome of the C11
memory model, not a fluke, and invisible on x86 (where stores exit in
order; ARM and RISC-V promise nothing). The mirror mistake is reflex
`SeqCst` everywhere: correct, but it buys a global order nobody asked for,
paying full barriers where weaker pairs suffice — every deviation needs the comment.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `conc-atomic-ordering` — https://github.com/leonardomso/rust-skills
- Rustonomicon, atomics and memory orderings — https://doc.rust-lang.org/nomicon/atomics.html
