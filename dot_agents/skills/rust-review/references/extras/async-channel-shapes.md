# Choose the tokio channel by topology: mpsc, oneshot, watch, or broadcast

> TL;DR: match the channel to the message shape — `mpsc` work queue,
> `oneshot` single reply, `watch` latest value, `broadcast` event fan-out
> — and default to bounded channels so a full queue backpressures `send`.

## Use when / avoid when

Use when:

- Tasks exchange work or messages instead of sharing `Arc<Mutex<..>>`
  state; pick the primitive whose delivery semantics fit the problem.
- A request expects exactly one answer: embed a `oneshot::Sender` in it
  (the actor pattern). Consumers wanting only the *current* value go to
  `watch`; those needing *every* event go to `broadcast`.

Avoid when:

- `std::sync::mpsc` (or crossbeam) `recv()` inside an async task blocks
  the executor thread; the `tokio::sync` variants yield a pending future
  ([keep-await-points-clean](../idioms/keep-await-points-clean.md)).
- Unbounded is tempting: `unbounded_channel` turns a slow consumer into
  memory growth; `channel(n)` makes `send().await` pause the producer.

## The four shapes

| Topology | Channel | Slow receiver | Item bound |
|---|---|---|---|
| many producers → one consumer | `mpsc::channel(n)` | producers backpressure | `Send` |
| one request → one reply | `oneshot::channel()` | n/a, single use | `Send` |
| one writer → many latest readers | `watch::channel(v)` | skips stale, sees latest | `Clone + Send + Sync` |
| publisher → all subscribers | `broadcast::channel(n)` | `RecvError::Lagged` | `Clone + Send` |

## Idiomatic

```rust
use tokio::sync::{mpsc, oneshot};

enum Command {
    Get { reply: oneshot::Sender<u32> },
    Set { value: u32 },
}
// mpsc carries commands; requests needing an answer embed their own
// oneshot, so one task owns the state and no locks exist.
async fn serve(mut commands: mpsc::Receiver<Command>) {
    let mut cell = 0u32;
    while let Some(cmd) = commands.recv().await {
        match cmd {
            Command::Get { reply } => {
                let _ = reply.send(cell);
            }
            Command::Set { value } => cell = value,
        }
    }
}

async fn read_value(tx: mpsc::Sender<Command>) -> Option<u32> {
    let (reply_tx, reply_rx) = oneshot::channel();
    tx.send(Command::Get { reply: reply_tx }).await.ok()?;
    reply_rx.await.ok()
}
```

## Non-idiomatic

```rust
use std::sync::mpsc;

// recv() parks the OS thread that owns the task, starving its siblings.
async fn worker(rx: mpsc::Receiver<String>) {
    for msg in rx.iter() {
        println!("{msg}");
    }
}
```

Worse: `std::sync::mpsc::Receiver::recv` halts the OS thread while the
runtime believes it is free to drive other tasks; tokio's `recv().await`
parks only the task. The same mismatch applies upward: `mpsc` where `watch`
(latest value, no stale backlog) or `broadcast` (every subscriber, explicit
lag errors) semantics are wanted means hand-rolling those guarantees over a
queue that never promised them.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `async-mpsc-queue`, `async-oneshot-response`, `async-watch-latest`, `async-broadcast-pubsub`, `async-bounded-channel` — https://github.com/leonardomso/rust-skills
- Tokio channel-selection guide — https://docs.rs/tokio/latest/tokio/sync/index.html
