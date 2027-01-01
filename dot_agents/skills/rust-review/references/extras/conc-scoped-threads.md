# Use `std::thread::scope` when threads should borrow, not own

> TL;DR: scoped threads (stable since 1.63) guarantee every spawned thread
> is joined before the scope returns, so they can borrow non-`'static` stack
> data directly — no `Arc`, no clone, lifetime checking intact.

## Use when / avoid when

Use when:

- Short-lived parallel sub-tasks need read-only or non-overlapping mutable
  access to locals: `thread::scope(|s| s.spawn(|| ...))` accepts closures
  borrowing the enclosing frame because the scope cannot outlive it.
- The `Arc`/`to_vec` dance around a `thread::spawn` exists only to satisfy
  `'static` — the data never actually needs to outlive the parallel section.
- A fixed number of distinct sub-tasks should run concurrently (split a
  slice at a midpoint, compute two halves, join).

Avoid when:

- The thread must outlive the function or hand work to a long-lived pool —
  there is no enclosing scope to join it; share with `Arc`.
- The work is a homogeneous map/filter/reduce over a large collection —
  rayon handles chunking and work-stealing better
  ([conc-rayon-data-parallel](conc-rayon-data-parallel.md)).
- Blocking work was kicked off from an async runtime — that belongs on
  `spawn_blocking` ([async-spawn-blocking](async-spawn-blocking.md)).

## Idiomatic

```rust
use std::thread;

fn parallel_sum(data: &[i64]) -> i64 {
    let (left, right) = data.split_at(data.len() / 2);

    thread::scope(|s| {
        let h1 = s.spawn(|| left.iter().sum::<i64>());
        let h2 = s.spawn(|| right.iter().sum::<i64>());
        h1.join().unwrap() + h2.join().unwrap()
    })
}

// Mutable borrows work too, as long as they do not alias.
fn fill_halves(left: &mut [u8], right: &mut [u8]) {
    thread::scope(|s| {
        s.spawn(|| left.fill(0xAA));
        s.spawn(|| right.fill(0xBB));
    });
    // The scope returned: both writes are complete and visible.
}
```

## Non-idiomatic

```rust
use std::sync::{Arc, Mutex};
use std::thread;

fn parallel_sum(data: &[i64]) -> i64 {
    // Arc + a full copy just to satisfy 'static...
    let data = Arc::new(Mutex::new(data.to_vec()));

    let d1 = Arc::clone(&data);
    let h1 = thread::spawn(move || {
        let v = d1.lock().unwrap();
        v[..v.len() / 2].iter().sum::<i64>()
    });

    let d2 = Arc::clone(&data);
    let h2 = thread::spawn(move || {
        let v = d2.lock().unwrap();
        v[v.len() / 2..].iter().sum::<i64>()
    });

    h1.join().unwrap() + h2.join().unwrap()
}
```

Worse: satisfying `thread::spawn`'s `'static` requirement forces a heap copy
of the whole slice *and* an `Arc<Mutex<..>>` whose lock buys nothing — the
threads read disjoint halves the borrow checker could already separate. And
when a child panics, `join().unwrap()` propagates it while the other handle
is forgotten mid-run; `thread::scope` joins every child before returning,
so the guarantee that makes borrowing sound also keeps cleanup honest.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `conc-scoped-threads` — https://github.com/leonardomso/rust-skills
- `std::thread::scope` docs — https://doc.rust-lang.org/std/thread/fn.scope.html
