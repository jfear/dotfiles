# Move blocking work off async tasks with `tokio::task::spawn_blocking`

> TL;DR: an async runtime runs many tasks on a few threads, so any synchronous
> file I/O, CPU crunch, or blocking lock on a task stalls every other task on
> that thread — run such work in `spawn_blocking` instead.

## Use when / avoid when

Use when:

- Calling synchronous code you cannot rewrite: `std::fs`, a sync database or
  HTTP client, image/compression/crypto libraries, `thread::sleep`.
- A computation runs longer than roughly a millisecond on an executor thread
  (hash a password, parse a large document, resize an image).
- A `std::sync::Mutex`/lock might be held while other tasks need the thread —
  move the critical section into the blocking pool rather than risk a stall
  ([keep-await-points-clean](../idioms/keep-await-points-clean.md)).

Avoid when:

- The operation already has an async equivalent — use `tokio::fs`, an async
  driver, etc.; `spawn_blocking` is for genuinely synchronous work.
- The work is trivial (microseconds, one allocation); the pool hand-off costs
  more than the work.
- The heavy work is data-parallel over a collection — batch it *inside* one
  `spawn_blocking` (with rayon, say) rather than spawning per element.

## Idiomatic

```rust
use std::path::PathBuf;

use tokio::task;

async fn load_config(path: PathBuf) -> std::io::Result<String> {
    // Sync file read handed to the blocking pool; the executor thread stays free.
    task::spawn_blocking(move || std::fs::read_to_string(&path))
        .await
        .expect("blocking task panicked")
}

async fn hash_password(input: String) -> String {
    // CPU-bound work, also on the blocking pool.
    task::spawn_blocking(move || input.chars().rev().collect())
        .await
        .expect("blocking task panicked")
}
```

## Non-idiomatic

```rust
use std::path::Path;

async fn load_config(path: &Path) -> std::io::Result<String> {
    // Blocks the executor thread for the whole syscall, then copies again.
    let text = std::fs::read_to_string(path)?;
    Ok(text.trim().to_owned())
}
```

Worse: `std::fs::read_to_string` parks the OS thread inside the syscall while
the runtime believes the thread is free to drive other tasks — on a
multi-threaded runtime with as many workers as cores, a handful of these
calls can idle the whole scheduler, turning millisecond tail latencies into
seconds for every unrelated task. `spawn_blocking` moves the synchronous
closure to a dedicated, resizable pool sized for exactly this hazard; the
returned `JoinHandle` is awaited without ever occupying an executor thread.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `async-spawn-blocking` — https://github.com/leonardomso/rust-skills
- Tokio `spawn_blocking` docs — https://docs.rs/tokio/latest/tokio/task/fn.spawn_blocking.html
