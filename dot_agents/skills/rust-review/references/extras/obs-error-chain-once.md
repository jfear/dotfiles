# Log an error exactly once, with its full source chain

> TL;DR: Logging at every propagation layer records one failure three
> times; logging only `{e}` records it once but drops every cause. Do
> neither: propagate with `?` and `.context()`, and log a single line
> at the boundary that decides the error is terminal — `{err:#}` (or
> `?err`) on an `anyhow::Error` renders the whole chain.

## Use when / avoid when

Use when:

- Choosing the one place that handles a failure — request handler,
  job runner, `main` — and emitting the single `error!` there, with
  the full chain attached.
- Adding context (`with_context`) instead of log lines at
  intermediate layers, so the chain itself carries the story.
- Absorbing an error at a non-handling layer (a background task that
  discards it): emit `warn!`, not `error!`, to mark it absorbed.

Avoid when:

- `error!` inside a `map_err` that still propagates — that is
  log-and-return, the duplicate-record anti-pattern.
- `{}`-only logging for errors whose causes matter: plain `Display`
  shows the outer error alone. `anyhow::Error` gets `{:#}` or `?err`;
  for other types, walk `std::error::Error::source` yourself — their
  `Debug` prints only the one error.

## Idiomatic

```rust
use anyhow::{Context, Result};
use tracing::error;

// Intermediate layers: add context, propagate. No logging — the
// error is not terminal yet.
async fn fetch_data(id: u64) -> Result<Vec<u8>> {
    inner_db_call(id)
        .await
        .with_context(|| format!("failed to read record {id} from database"))
        .context("fetch_data failed")
}

// The boundary that decides this failure is terminal: log once, and
// log the whole chain. {:#} renders every cause on one line; ?err
// would use Debug's "Caused by:" list instead.
async fn handle_request(id: u64) -> Result<(), String> {
    match fetch_data(id).await {
        Ok(data) => {
            process(data);
            Ok(())
        }
        Err(err) => {
            error!(error = %format!("{err:#}"), "request failed");
            Err("internal error".to_string())
        }
    }
}

async fn inner_db_call(_id: u64) -> Result<Vec<u8>> {
    Err(anyhow::anyhow!("connection refused"))
}

fn process(_data: Vec<u8>) {}
```

## Non-idiomatic

```rust
use tracing::error;

async fn fetch_data(id: u64) -> Result<Vec<u8>, Box<dyn std::error::Error>> {
    let data = read_from_db(id).await.map_err(|e| {
        error!("{}", e); // logs too early; Display drops the chain
        e
    })?;
    Ok(data)
}

async fn handle(id: u64) -> Result<(), Box<dyn std::error::Error>> {
    let data = fetch_data(id).await.map_err(|e| {
        error!("{}", e); // the same failure, recorded again here too
        e
    })?;
    process(data);
    Ok(())
}

async fn read_from_db(_id: u64) -> Result<Vec<u8>, std::io::Error> {
    Err(std::io::Error::other("connection refused"))
}

fn process(_data: Vec<u8>) {}
```

Worse: the aggregator now holds several records for one incident —
each with less context than the last — and counting failures becomes
a de-duplication problem. Meanwhile the one fact that mattered,
`connection refused`, reached no line: `{}` printed only the outer
error. Related:
[../idioms/propagate-errors-with-question-mark.md](../idioms/propagate-errors-with-question-mark.md).

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `obs-error-chain` — https://github.com/leonardomso/rust-skills
