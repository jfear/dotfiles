<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/domain-error-enum-per-crate.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Define one domain error enum per crate, not scattered ad-hoc errors

> TL;DR: a crate exposes one `Error` enum covering every failure its public API
> can produce, plus a `Result<T>` alias over it; per-module error enums force
> the caller to juggle types nobody unifies.

## Use when / avoid when

Use when:

- A crate's public functions currently return several unrelated error types —
  one enum with one variant per failure domain gives users a single `match` and
  a single type to wrap in their own.
- You are at the crate root designing the API surface: define the error enum and
  `pub type Result<T> = std::result::Result<T, MyError>;` once, re-exported from
  `lib.rs`, and let every module's public signature use it.
- A subsystem grows its own failure mode: add a variant to the crate enum (with
  `impl From` for the subsystem-local error so `?` keeps working internally).

Avoid when:

- The enum would exist only inside one private module and never crosses a public
  boundary — an internal helper may keep a private error type that gets
  converted at the boundary.
- You are prototyping and have not decided the public API; scattered errors are
  fine while the surface is fluid, but the unified enum is the target before
  publishing.

## Idiomatic

```rust
use std::fmt;

mod broker {
    use crate::{AppError, Result};

    pub fn publish(topic: &str, payload: &str) -> Result<u64> {
        if topic.is_empty() {
            return Err(AppError::Topic(String::from("topic is empty")));
        }
        if payload.is_empty() {
            return Err(AppError::Routing(String::from("payload is empty")));
        }
        Ok(payload.len() as u64)
    }
}

mod config {
    use crate::{AppError, Result};

    pub fn parse_port(raw: &str) -> Result<u16> {
        raw.trim()
            .parse::<u16>()
            .map_err(|err| AppError::Config(format!("cannot parse port: {err}")))
    }
}

#[derive(Debug)]
pub enum AppError {
    Config(String),
    Topic(String),
    Routing(String),
}

impl fmt::Display for AppError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Config(msg) => write!(f, "configuration error: {msg}"),
            Self::Topic(msg) => write!(f, "topic validation failed: {msg}"),
            Self::Routing(msg) => write!(f, "message routing failed: {msg}"),
        }
    }
}

impl std::error::Error for AppError {}

pub type Result<T> = std::result::Result<T, AppError>;

fn main() {
    assert_eq!(broker::publish("orders", "hello").expect("valid"), 5);
    assert!(matches!(
        broker::publish("", "hello"),
        Err(AppError::Topic(_))
    ));
    assert!(matches!(
        config::parse_port("80x0"),
        Err(AppError::Config(_))
    ));
    let err = config::parse_port("nope").err().expect("invalid port");
    println!("one enum prints every failure: {err}");
}
```

The shape mirrors the book's `samsa` example crate: a single `SamsaError` enum
in `error.rs` whose variants cover configuration, topics, routing, connections
and the rest, a `Result<T>` alias over it, and `lib.rs` re-exporting
`{SamsaError, Result}` so every module's public function — `Broker::publish`,
`Producer::send`, `Consumer::poll` — speaks the same error language. Samsa gets
there with `#[derive(thiserror::Error)]` and `#[error("...")]` attributes; those
derives only generate the `Display` and `Error` impls written out by hand above,
so the std-only block is the same contract without the dependency.

## Non-idiomatic

```rust
mod broker {
    use std::fmt;

    #[derive(Debug)]
    pub enum BrokerError {
        EmptyTopic,
        EmptyPayload,
    }

    impl fmt::Display for BrokerError {
        fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
            match self {
                Self::EmptyTopic => write!(f, "topic is empty"),
                Self::EmptyPayload => write!(f, "payload is empty"),
            }
        }
    }

    pub fn publish(topic: &str, payload: &str) -> Result<u64, BrokerError> {
        if topic.is_empty() {
            return Err(BrokerError::EmptyTopic);
        }
        if payload.is_empty() {
            return Err(BrokerError::EmptyPayload);
        }
        Ok(payload.len() as u64)
    }
}

mod config {
    use std::fmt;

    #[derive(Debug)]
    pub enum ConfigError {
        BadPort,
    }

    impl fmt::Display for ConfigError {
        fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
            match self {
                Self::BadPort => write!(f, "cannot parse port"),
            }
        }
    }

    pub fn parse_port(raw: &str) -> Result<u16, ConfigError> {
        raw.trim().parse::<u16>().map_err(|_| ConfigError::BadPort)
    }
}

fn main() {
    let topic = broker::publish("", "hello").err().expect("empty topic fails");
    assert!(matches!(topic, broker::BrokerError::EmptyTopic));
    let port = config::parse_port("80x0").err().expect("invalid port fails");
    assert!(matches!(port, config::ConfigError::BadPort));
    println!("two enums the caller must handle separately: {topic}, {port}");
}
```

Worse: nothing in the crate unifies these errors, so every caller of the public
API imports one enum per module and writes one `match` (or one `map_err`) per
type; wiring `publish` and `parse_port` into one function means hand-converting
at the seam or nesting `Results` of different `E`s. `?` no longer propagates
across module boundaries for free, error-handling layers (anything generic over
`E: Error`, any `Box<dyn Error + Send + Sync>` collection) see unrelated types
where the crate advertised one story, and each new module is invited to mint its
own enum again. The unification the book's `samsa` example keeps in one
`error.rs` — "consolidates all error types into a single … enum, providing
better ergonomics for library users" — is exactly what the scattered layout
forfeits.

## Related

- [avoid-stringly-typed-errors](avoid-stringly-typed-errors.md) — the crate enum replaces `String`/`()`
  errors; its variants are where text payloads properly live
- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — `?` works across the crate because
  every module converts into the one enum via `impl From`
- [error-source-field](error-source-field.md) — variants that wrap an inner error name that field
  `source`
- [concrete-error-types-not-erased](concrete-error-types-not-erased.md) — the crate enum is the concrete type that
  replaces a trait-object error in libraries
- [error-result-at-root](error-result-at-root.md) — where the crate declares the enum and its
  `Result<T>` alias

## Sources

Upstream:
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- Design-Patterns-and-Best-Practices-in-Rust — ch9/samsa/src/error.rs: the
  single `SamsaError` enum (`Config`, `Topic`, `Routing`, … with `#[error(...)]`
  messages), its `Result<T>` alias and convenience constructors; the module doc
  states it "consolidates all error types into a single SamsaError enum,
  providing better ergonomics for library users" and "replaces multiple separate
  error enums with a single unified type"
- Design-Patterns-and-Best-Practices-in-Rust — ch9/samsa/src/lib.rs: re-exports
  `error::{SamsaError, Result}` as the crate's error language; `broker.rs`,
  `producer.rs` and `consumer.rs` return the crate `Result` from every public
  method
