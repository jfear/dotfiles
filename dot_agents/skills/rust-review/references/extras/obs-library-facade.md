# Emit through the facade in libraries; the binary installs the subscriber

> TL;DR: A global subscriber is a one-time, process-wide decision. A
> library calling `tracing_subscriber::fmt::init()` or
> `env_logger::init()` races the application's own init — the second
> call panics or is ignored — and the caller loses control of format,
> destination, and filtering. Libraries depend on `tracing` only and
> emit; the binary owning `main` installs the subscriber. And assume
> events are enabled: bare fields cost nothing when filtered,
> `format!` arguments do not — summarize per batch, not per item.

## Use when / avoid when

Use when:

- Writing a library: emit with `info!`/`warn!`/`trace!`; ship
  `tracing = "0.1"` as the only logging dependency and put
  `tracing-subscriber` under `[dev-dependencies]` if tests need it —
  with `try_init()`, which never panics on re-init.
- Writing the binary: initialize once, early, with an `EnvFilter`
  (see [obs-structured-fields.md](obs-structured-fields.md)).
- Guarding a hot inner loop: one `debug!` batch summary per call,
  per-item detail at `trace!` with bare fields.

Avoid when:

- A library installs any global logger — the same contract `log`
  enforces: libraries call `log::info!`, applications call
  `env_logger::init()` or bridge via `LogTracer`.
- Building payloads eagerly: an explicit `format!(...)` log argument
  is evaluated whether or not the level is enabled.

## Idiomatic

```rust
use tracing::{debug, info, trace};

// Library crate: emit only. The application decides where events go,
// in what format, and at what level.
pub fn connect(url: &str) {
    info!(url, "connecting");
}

// Hot path: one batch event, and the per-item trace! carries bare
// fields never evaluated while the level is filtered off.
pub fn send_all(batch_id: u64, ids: &[u64]) {
    debug!(batch_id, count = ids.len(), "sending batch");
    for id in ids {
        trace!(id, "sending message");
        send(*id);
    }
}

fn send(_id: u64) {}

// The binary initializes once, with full control.
fn main() {
    tracing_subscriber::fmt()
        .with_env_filter(tracing_subscriber::EnvFilter::from_default_env())
        .init();
    connect("https://example.invalid/api");
}
```

```toml
# Library Cargo.toml: the facade only. The subscriber belongs to the
# binary; a library needs it under [dev-dependencies] at most.
[dependencies]
tracing = "0.1"
```

## Non-idiomatic

```rust
// A library installing the global subscriber: whoever initializes
// second loses — init panics or is silently ignored — and the app
// owner no longer controls format, level, or destination.
pub fn connect(url: &str) {
    tracing_subscriber::fmt::init();
    tracing::info!(url, "connecting");
}

// One event per item plus an eagerly-built payload: the format! runs
// even when debug is filtered out, and a million-row batch drowns
// the pipeline in near-duplicate lines.
pub fn send_all(ids: &[u64]) {
    for id in ids {
        tracing::debug!("{}", format!("sending message {id}"));
        send(*id);
    }
}

fn send(_id: u64) {}
```

Worse: the stolen-global failure only appears when someone else also
installs, so the library looks fine in its own examples and breaks
the first application that composes it with another logging crate.
And the per-item `format!` is paid even when every consumer filtered
the level out — a library cannot know its users' configuration, so
price telemetry as if it is always on.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `obs-library-facade`, `obs-log-overhead` — https://github.com/leonardomso/rust-skills
