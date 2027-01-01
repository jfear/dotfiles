# Join concurrent work with `join!`/`try_join!` and `JoinSet`, not handle juggling

> TL;DR: run a fixed, small set of independent futures concurrently with
> `join!` (or `try_join!` to fail fast) and a dynamic fan-out with a
> `JoinSet` — both beat spawning into a `Vec<JoinHandle>` you collect later.

## Use when / avoid when

Use when:

- Independent operations are awaited one after another, paying the sum of
  their latencies; `join!` runs them concurrently on one task.
- The work is fallible and one failure should abandon the rest —
  `try_join!` short-circuits on the first `Err`.
- The unit count is only known at runtime (per URL, per connection): a
  `JoinSet` adds tasks dynamically, drains results as-completed via
  `join_next()`, and aborts the remainder when the set is dropped.

Avoid when:

- The futures depend on each other — order *is* the semantics.
- You want the first success or a deadline —
  [async-select-racing](async-select-racing.md).
- The work is CPU-bound — one executor thread will not scale; see
  [async-spawn-blocking](async-spawn-blocking.md).

## Idiomatic

```rust
use tokio::task::JoinSet;
use tokio::try_join;

async fn fetch_metrics() -> Result<String, std::io::Error> {
    Ok("metrics".to_owned())
}
async fn fetch_logs() -> Result<String, std::io::Error> {
    Ok("logs".to_owned())
}
// Fixed set: concurrent, and the first Err abandons the other branch.
async fn dashboard() -> Result<(String, String), std::io::Error> {
    try_join!(fetch_metrics(), fetch_logs())
}
// Dynamic set, bounded: at most 4 in flight, results as they complete.
async fn fan_out(urls: Vec<String>) -> Vec<Result<String, std::io::Error>> {
    let mut set = JoinSet::new();
    let mut results = Vec::new();
    let mut urls = urls.into_iter();
    while let Some(url) = urls.next() {
        set.spawn(async move { Ok(url) });
        if set.len() == 4 {
            results.push(set.join_next().await.unwrap().unwrap());
        }
    }
    while let Some(res) = set.join_next().await {
        results.push(res.unwrap());
    }
    results
}
```

## Non-idiomatic

```rust
use tokio::task::JoinHandle;

// Handle juggling: a thousand urls is a thousand tasks at once (no bound),
// results arrive in spawn order, and dropping the Vec cancels nothing.
async fn fan_out(urls: Vec<String>) -> Vec<Result<String, std::io::Error>> {
    let handles: Vec<JoinHandle<Result<String, std::io::Error>>> = urls
        .into_iter()
        .map(|url| tokio::spawn(async move { Ok(url) }))
        .collect();
    let mut results = Vec::new();
    for h in handles {
        results.push(h.await.unwrap());
    }
    results
}
```

Worse: the same job surrenders every guarantee a `JoinSet` gives for free —
a bound on concurrency, as-completed draining, and abort-on-drop — and the
sequential-await variant (`fetch_metrics().await?` then `fetch_logs().await?`)
adds latencies for work that could overlap. `try_join!`'s short-circuit also
stops spending quota on futures whose result can no longer matter.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `async-join-parallel`, `async-try-join`, `async-joinset-structured` — https://github.com/leonardomso/rust-skills
- Tokio `JoinSet` docs — https://docs.rs/tokio/latest/tokio/task/struct.JoinSet.html
