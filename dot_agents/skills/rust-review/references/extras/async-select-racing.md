# Race futures with `tokio::select!` instead of sequential awaits or hand-rolled timeouts

> TL;DR: when you need the *first* of several futures (work vs timeout,
> work vs shutdown, primary vs backup), `select!` expresses it directly;
> every hand-rolled polling loop reinvents it badly.

## Use when / avoid when

Use when:

- An operation must lose to a deadline: race it against
  `tokio::time::sleep`/`timeout` rather than checking `Instant::now()` in a
  loop you cannot await inside.
- A long-lived loop multiplexes a work channel and a shutdown signal —
  `loop { select! { ... } }` is the canonical event loop.
- Branches ready at once must be polled in written order (`biased;`), with
  `if` guards disabling arms and `else` covering the all-disabled case.

Avoid when:

- You need *all* futures to finish — that is
  [async-structured-concurrency](async-structured-concurrency.md).
- The losing branch is non-cancel-safe: dropping it mid-flight corrupts
  state — see [async-cancel-safety](async-cancel-safety.md). A dynamic racer
  set needs `futures::future::select_all`; `select!` arms are static.

## Idiomatic

```rust
use std::time::Duration;
use tokio::select;
use tokio::time::sleep;

#[derive(Debug)]
enum Error {
    Timeout,
}

async fn fetch_data() -> Result<String, Error> {
    Ok("payload".to_owned())
}

// First branch to complete wins; the other future is dropped. `biased;`
// polls in written order instead of picking randomly among ready branches.
async fn fetch_or_timeout() -> Result<String, Error> {
    select! {
        biased;
        result = fetch_data() => result,
        _ = sleep(Duration::from_secs(5)) => Err(Error::Timeout),
    }
}
```

## Non-idiomatic

```rust
use std::time::{Duration, Instant};

#[derive(Debug)]
enum Error {
    Timeout,
}

async fn fetch_data() -> Result<String, Error> {
    Ok("payload".to_owned())
}

// The clock check and the work are never polled concurrently: this loop
// busy-spins on the ready branch and never awaits fetch_data().
async fn fetch_or_timeout() -> Result<String, Error> {
    let start = Instant::now();
    loop {
        if start.elapsed() > Duration::from_secs(5) {
            return Err(Error::Timeout);
        }
    }
}
```

Worse: a deadline works only if the clock and the work are awaited
*together*; the loop starves the executor and never observes slow work.
Sequential fallback (`a().await.or(b().await)`) is no race either — it
waits for the primary to fail before starting the backup, paying both
latencies. `select!` polls branches on one task and drops the losers at
their next await — the drop [async-cancel-safety](async-cancel-safety.md) says to audit.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `async-select-racing` — https://github.com/leonardomso/rust-skills
- Tokio `select!` macro docs — https://docs.rs/tokio/latest/tokio/macro.select.html
