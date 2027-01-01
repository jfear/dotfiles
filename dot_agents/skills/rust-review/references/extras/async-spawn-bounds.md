# Keep non-`Send` or borrowed state off `tokio::spawn`; honor the `Send + 'static` bound

> TL;DR: a multi-threaded `tokio::spawn` requires a future that is
> `Send + 'static` (it may move across threads and outlive the frame that
> spawned it) — keep futures holding `Rc`/borrowed data on a `LocalSet` or
> confined to one task.

## Use when / avoid when

Use when:

- Reviewing a spawn site: any `.await`-ing future passed to `spawn` may be
  re-polled on a *different* worker thread after each await, so everything
  it captures must be `Send` and own its data (`'static`).
- Designing a future that legitimately needs non-`Send` state (`Rc`,
  `RefCell`, a thread-local, a borrowed guard): document that it is
  single-threaded and run it on a `LocalSet` with `spawn_local`, not on the
  shared runtime.
- Writing a generic spawn helper, put the bound where the compiler can see
  it: `F: Future<Output = T> + Send + 'static`.

Avoid when:

- The value is cheap to make `Send`: convert `Rc`→`Arc`, `RefCell`→
  `Mutex`, and clone owned data into the task rather than borrowing —
  `Send`/`Sync` are part of the API surface
  ([keep-published-types-send-sync](../idioms/keep-published-types-send-sync.md)).
- A single-threaded runtime is intended: `LocalSet` relaxes only the `Send`
  requirement — `'static` (or an explicitly scoped borrow) still applies.

## Idiomatic

```rust
use std::cell::Cell;
use std::future::Future;
use std::rc::Rc;

use tokio::task::LocalSet;

// Generic spawn helper: the Send + 'static bound sits where the compiler
// can check it and callers can see the contract.
fn spawn_getting<T: Send + 'static>(
    fut: impl Future<Output = T> + Send + 'static,
) -> tokio::task::JoinHandle<T> {
    tokio::spawn(fut)
}

// Non-Send state (Rc + Cell) stays on a LocalSet, driven on one thread.
async fn run_local(start: u32) -> u32 {
    let counts = Rc::new(Cell::new(start));
    let local = LocalSet::new();
    let counter = Rc::clone(&counts);
    local.spawn_local(async move {
        counter.set(counter.get() + 1);
    });
    local.await;
    counts.get()
}
```

## Non-idiomatic

```rust
use std::rc::Rc;

async fn use_shared(data: Rc<String>) {
    println!("{data}");
}

fn spawn_it() {
    let data = Rc::new("payload".to_owned());
    // Does not compile: `Rc<String>` is not `Send`, so the future that owns
    // it cannot be handed to the multi-threaded runtime.
    tokio::spawn(use_shared(data));
}
```

Worse the moment the bound is fought rather than designed around: the
compiler rejects the spawn with the `Rc<String> cannot be sent between
threads safely` note, and the reflex fixes (`unsafe impl Send`, wrapping in
a pointer) reintroduce the exact data race `Send` was preventing — the task
could resume on another thread while the original still touches the
non-atomic refcount. Design the boundary instead: share with `Arc`, or keep
the non-`Send` future on a `LocalSet` where the single-threaded guarantee is
structural, not asserted.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `async-async-fn-bounds` — https://github.com/leonardomso/rust-skills
- Tokio `spawn` docs (future must be `Future + Send + 'static`) — https://docs.rs/tokio/latest/tokio/fn.spawn.html
