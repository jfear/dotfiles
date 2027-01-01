<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/keep-await-points-clean.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Never block the executor; do not hold `!Send` values or thread-locals across `.await`

> TL;DR: inside `async`, wait by yielding a pending future (returning
> `Poll::Pending`), never by halting the thread; keep only `Send` locals (own
> values, not `Rc`) alive across `.await`, and read thread-locals into ordinary
> locals before the first `.await`.

## Use when / avoid when

Use when:

- The body of an `async fn` has to wait — a timer, a socket, the disk — and you
  choose between a blocking call and the runtime's awaitable equivalent; the
  executor runs tasks on a small pool of worker threads.
- You hand futures to a threaded runtime's `spawn`: the bound is `Send`, and
  `impl Future` is only `Send` if everything held across its `.await` points is
  `Send`.
- Async code touches `thread_local!`: read it once into a local before the first
  `.await` and carry the value; set/read thread-locals only between await
  points, never across one.

Avoid when:

- The code runs with no executor at all — plain `fn main`, a unit test, start-up
  before `block_on`: there are no co-running tasks to starve, and blocking is
  just blocking.
- You deliberately chose a single-threaded, thread-pinned design for exactly the
  compatibility this rule trades away (`!Send` state, thread-locals survive by
  construction there).
- The blocking call is genuinely unavoidable: hand it to the runtime's dedicated
  blocking pool (Tokio: `tokio::task::spawn_blocking`) instead of running it on
  an ordinary worker — and only for blocking work that eventually finishes: a
  task that has started on the blocking pool cannot be aborted, and a loop that
  runs indefinitely wants its own `std::thread`.

## Idiomatic

```rust
use std::future::Future;
use std::pin::Pin;
use std::sync::Arc;
use std::task::{Context, Poll, Wake, Waker};

// Rust ships no runtime (cheats.rs: "need external crate instead, e.g.,
// tokio"), so these ~12 std lines stand in for one: the waker unparks the
// executor thread, exactly what tokio's #[tokio::main] would do for real.
struct ParkWake(std::thread::Thread);

impl Wake for ParkWake {
    fn wake(self: Arc<Self>) {
        self.0.unpark();
    }
}

fn block_on<F: Future>(fut: F) -> F::Output {
    let waker = Waker::from(Arc::new(ParkWake(std::thread::current())));
    let mut cx = Context::from_waker(&waker);
    let mut fut = std::pin::pin!(fut);
    loop {
        if let Poll::Ready(value) = fut.as_mut().poll(&mut cx) {
            return value;
        }
        std::thread::park();
    }
}

// A non-blocking wait: yields to the executor once, the way an async socket
// read would, instead of halting the thread.
struct YieldOnce(bool);

impl Future for YieldOnce {
    type Output = ();

    fn poll(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<()> {
        if self.0 {
            return Poll::Ready(());
        }
        self.0 = true;
        cx.waker().wake_by_ref();
        Poll::Pending
    }
}

thread_local! { static SHARD: usize = 7; }

async fn handle(id: u32) -> String {
    // Thread-local read *before* any .await and kept as a plain local: the
    // value survives a resume on whichever thread the runtime lands on.
    let shard = SHARD.with(|s| *s);
    // Owned String, not Rc: everything alive here stays Send, so any
    // multi-threaded runtime may move the future between workers.
    let label = format!("req {id}");
    // Waiting yields the worker instead of halting it.
    YieldOnce(false).await;
    // After the resume only locals are read; nothing thread-bound is
    // consulted again.
    format!("{label} on shard {shard}")
}

fn main() {
    let out = block_on(handle(42));
    assert_eq!(out, "req 42 on shard 7");
    println!("{out}");
}
```

## Non-idiomatic

```rust
use std::future::Future;
use std::pin::Pin;
use std::sync::Arc;
use std::task::{Context, Poll, Wake, Waker};

struct ParkWake(std::thread::Thread);

impl Wake for ParkWake {
    fn wake(self: Arc<Self>) {
        self.0.unpark();
    }
}

fn block_on<F: Future>(fut: F) -> F::Output {
    let waker = Waker::from(Arc::new(ParkWake(std::thread::current())));
    let mut cx = Context::from_waker(&waker);
    let mut fut = std::pin::pin!(fut);
    loop {
        if let Poll::Ready(value) = fut.as_mut().poll(&mut cx) {
            return value;
        }
        std::thread::park();
    }
}

// Legal Rust: an async fn that waits the synchronous way. The signature
// still promises a Future, so nothing at the call site hints that driving
// this task freezes the thread that polls it.
async fn fetch_sleepy(id: u32) -> String {
    std::thread::sleep(std::time::Duration::from_millis(50));
    format!("req {id}")
}

fn main() {
    let out = block_on(fetch_sleepy(7));
    assert_eq!(out, "req 7");
    println!("correct answer, obtained by freezing the worker thread");
}
```

Worse: the output is identical and the crime is invisible in it.
`std::thread::sleep` inside the future does not suspend the task — it halts the
OS thread that polls it, so the executor cannot run *any* other task on that
worker for the duration; a runtime with N workers loses throughput
proportionally, and one sleepy task per worker clogs the whole server. cheats.rs
prices it "Definitely bad, never halt current thread, clogs executor", and the
`.await` signature is what makes it treacherous: callers cannot tell a
suspending wait from a blocking one. The same table condemns the other two
shapes in prose this note keeps demo-free because they compile cleanly anywhere:
`set_TL(a); x.await; TL();` is "Definitely bad, `await` may return from other
thread, thread local invalid" — resume can land on a different worker whose copy
of the `thread_local!` was never set — and `Rc::new(); x.await; rc();` compiles
until someone `spawn`s the future: the held `Rc` (or `RefCell`, `Rc` graphs)
makes `impl Future` not `Send`, and the error surfaces at the spawn site, far
from the mistake. The table's remaining row is *maybe bad*: state mutated before
an `.await` and fixed after it can stay broken forever, because the `.await`
"will not return if `Future` dropped while waiting" — cheats.rs' remedy is a
drop guard (a local whose `Drop` repairs the state), since `Drop` runs even when
a future is abandoned mid-flight. None of this means fleeing `async`: Rust ships
no runtime, so whatever executor you pick (tokio and friends) buys its parallel
waiting from exactly this discipline at every await point.

## Related

- [keep-published-types-send-sync](keep-published-types-send-sync.md) — the same `Send` arithmetic applied one
  layer up: a future is `Send` only if everything it holds across `.await` is
- [avoid-global-mutable-state](avoid-global-mutable-state.md) — `thread_local!` is global state with a thread
  pinned to it, and `.await` can move you off that thread
- [release-resources-in-drop](release-resources-in-drop.md) — the drop-guard pattern cheats.rs recommends
  for state left inconsistent across an abandoned `.await`
- [destructors-never-fail-or-block](destructors-never-fail-or-block.md) — the don't-block rule aimed at `Drop`; a
  future's hidden blocking wait has the same freeze-the-world cost

## Sources

Upstream: <https://github.com/ralfbiedert/cheats.rs> ,
<https://docs.rs/tokio/latest/tokio/task/fn.spawn_blocking.html>

- cheats.rs — content/\_index.md § Async-Await 101 (`#async-await-101`), Caveats
  tab: `sleep_or_block();` — "Definitely bad, never halt current thread, clogs
  executor"; `set_TL(a); x.await; TL();` — "Definitely bad, `await` may return
  from other thread, thread local invalid"; `Rc::new(); x.await; rc();` —
  "Non-`Send` types prevent `impl Future` from being `Send`; less compatible";
  `s.no(); x.await; s.go();` — maybe bad, "`await` will not return if `Future`
  dropped while waiting", with footnote 2 recommending a drop guard because
  `Drop` runs in any case. Basics tab: `runtime.block_on(sm);` "schedules `sm`
  to actually run" and footnote 4 — "Rust doesn't come with runtime, need
  external crate instead, e.g., tokio" — the reason the blocks stand in their
  own std `block_on`. Execution Flow tab: at each `.await` control passes to the
  subordinate machine, which "might resume with the previous worker or another
  worker thread" — the premise behind both the thread-local and `!Send` warnings
- tokio — `task::spawn_blocking` docs: "Runs the provided closure on a thread
  where blocking is acceptable"; intended "for non-async operations that
  eventually finish on their own", with dedicated `thread::spawn` recommended
  for long-lived work; "tasks spawned using `spawn_blocking` cannot be aborted
  because they are not async" — cheats.rs names no facility, so the concrete API
  comes from the runtime's own docs
