# Keep non-cancel-safe work out of `tokio::select!` branches

> TL;DR: when one `select!` branch completes, every other branch future is
> dropped mid-flight and any progress stored *inside* it is silently lost —
> race only cancel-safe futures, or hold the state outside.

## Use when / avoid when

Use when:

- Racing an operation against a timeout, channel, or shutdown and the losing
  branch must not corrupt data: keep buffers/offsets in the enclosing scope
  so the next iteration resumes where the dropped future stopped.
- Reviewing any `select!` or `timeout()` over unfamiliar code — cancellation
  safety is not a compile error; it surfaces as lost bytes under load.

Avoid when:

- The branch is a single cancel-safe call (`recv`, `sleep`, `lock`).
- The work should keep running when the race is lost: spawn it and race the
  `JoinHandle`; dropping a handle never cancels the task.

## Idiomatic

```rust
use tokio::io::{AsyncReadExt, BufReader};
use tokio::net::TcpStream;
use tokio::sync::mpsc;

// Buffer and fill level live OUTSIDE the select!: `read` is cancel-safe and
// reports what it took, so a lost race simply resumes at `filled`.
async fn fill_or_message(
    stream: &mut BufReader<TcpStream>,
    rx: &mut mpsc::Receiver<u8>,
) -> std::io::Result<usize> {
    let mut buf = [0u8; 1024];
    let mut filled = 0;
    loop {
        tokio::select! {
            n = stream.read(&mut buf[filled..]) => {
                if n == 0 {
                    return Ok(filled); // EOF: stop, or this loop busy-spins
                }
                filled += n?;
                if filled == buf.len() {
                    return Ok(filled);
                }
            }
            Some(_msg) = rx.recv() => {}
        }
    }
}
```

## Non-idiomatic

```rust
use tokio::io::{AsyncReadExt, BufReader};
use tokio::net::TcpStream;
use tokio::sync::mpsc;

async fn fill_or_message(stream: &mut BufReader<TcpStream>, rx: &mut mpsc::Receiver<u8>) {
    let mut buf = [0u8; 1024];
    tokio::select! {
        result = stream.read_exact(&mut buf) => println!("read: {result:?}"),
        Some(_) = rx.recv() => {}
    }
}
```

Worse: `read_exact` tracks progress inside the future it builds. If the
`recv` branch wins, `select!` drops that future and the bytes already pulled
off the socket are gone — `buf` is partially written with no way to tell how
far, and retrying starts over while the stream has moved on. Pin a future
across iterations with `std::pin::pin!`, or spawn the read and race the handle.

| Operation | Cancel-safe | Why |
|---|---|---|
| `mpsc`/`broadcast` `recv`, `watch` `changed`, `oneshot` await | yes | nothing leaves the channel until ready |
| `tokio::time::sleep` | yes | the timer is simply dropped |
| `tokio::sync::Mutex::lock` | yes | a dropped future never held the lock |
| `AsyncRead::read` | yes | partial reads are returned to the caller |
| `AsyncRead::read_exact`, `read_to_end` | **no** | bytes consumed mid-call die with the future |

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `async-cancel-safety` — https://github.com/leonardomso/rust-skills
- Tokio `select!` cancellation-safety docs — https://docs.rs/tokio/latest/tokio/macro.select.html#cancellation-safety
