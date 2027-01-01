# Log structured fields at honest levels and let RUST_LOG tune them

> TL;DR: Values interpolated into the message string are opaque to log
> aggregators — record `user.id = user_id, items` style fields instead
> (`%expr` for `Display`, `?expr` for `Debug`, bare name for typed
> primitives). Levels only carry signal when used consistently
> (error/warn/info/debug/trace), and `EnvFilter` makes verbosity an
> operator runtime knob via `RUST_LOG`.

## Use when / avoid when

Use when:

- Writing any event: the message stays a short, stable, human-readable
  description; the data lives in fields so Loki/Elasticsearch/OpenTelemetry
  can filter, group, and chart without regex post-processing.
- Preferring `%` over `?` for values with a clean `Display`, and
  namespaced field names (`user.id`, `http.status`) when aligning with
  OpenTelemetry semantic conventions.
- Wiring the binary with `EnvFilter::try_from_default_env()` plus a
  fallback directive — the process must start with `RUST_LOG` unset.
  `RUST_LOG=info,mycrate=debug,hyper=warn` sets a global default plus
  per-target overrides.

Avoid when:

- Burying values in the message ("processed 42 items for user 7") —
  unqueryable text — or duplicating the same data in message and field.
- Emitting everything at `info`: lifecycle and diagnostics become
  inseparable. Reserve `error!` for failures needing attention,
  `warn!` for recoverable anomalies, `info!` for lifecycle,
  `debug!`/`trace!` for diagnostics.
- `from_default_env()` alone: an unset or malformed `RUST_LOG` quietly
  falls back to an error-only filter — if you expected lifecycle logging,
  the run looks misconfigured with nothing to point at.
  `try_from_default_env()` surfaces the malformed value so you choose an
  explicit fallback.

## Idiomatic

```rust
use tracing::{debug, error, info, instrument, trace};

// Fields are discrete and queryable; the message stands alone.
fn process_batch(user_id: u64, items: usize, elapsed_ms: u64) {
    info!(user.id = user_id, items, elapsed_ms, "batch processed");
}

#[instrument(skip(body))]
fn handle_request(path: &str, body: &[u8]) {
    trace!("entered handler");
    debug!(body_len = body.len(), "parsing body");
    if body.is_empty() {
        error!(path, "handler invariant broken: empty body");
    } else {
        info!(path, items = body.len(), "request processed");
    }
}

// Binary wiring: verbosity is an operator knob, not a recompile.
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let filter = tracing_subscriber::EnvFilter::try_from_default_env()
        .unwrap_or_else(|_| "info,myapp=debug,hyper=warn".into());
    tracing_subscriber::fmt()
        .with_env_filter(filter)
        .try_init()?;
    handle_request("/health", b"ok");
    Ok(())
}
```

## Non-idiomatic

```rust
use tracing::info;

fn handle_request(path: &str, items: usize) {
    // Everything at info: lifecycle chatter and diagnostics blend
    // into one undifferentiated stream in production.
    info!("handling request");
    info!("about to parse body");
    // The numbers are baked into the message: the aggregator cannot
    // count items or group by user without regex over raw text.
    info!("processed {items} items for user 7 at {path} in 120ms");
    info!("done handling request");
}
```

Worse: an aggregator full of prose means every new question — "errors
per endpoint?", "p95 for tenant X?" — needs a regex written after the
fact, against strings whose shape drifted with the last refactor.
Structured fields answer at query time; levels plus `EnvFilter` keep
the volume affordable.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `obs-structured-fields`, `obs-levels-filter` — https://github.com/leonardomso/rust-skills
- `tracing_subscriber::EnvFilter` — https://docs.rs/tracing-subscriber/latest/tracing_subscriber/filter/struct.EnvFilter.html
