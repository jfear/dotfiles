# Redact sensitive data before it can reach a log

> TL;DR: `#[instrument]` auto-captures every argument as a span field
> and `?request` Debug-dumps a whole struct — so auth material and PII
> ride into third-party aggregators by default. `skip` the sensitive
> arguments, name only safe ones in `fields(...)`, and wrap sensitive
> values in a newtype whose `Debug` and `Display` print `[redacted]`.

## Use when / avoid when

Use when:

- Any function that receives auth material or user PII: list the
  dangerous arguments in `skip(arg)` (or `skip_all`), then add exactly
  the safe context with `fields(...)`.
- Types that hold sensitive data: a redacting newtype overrides
  `Debug` and `Display` to emit `[redacted]`, so an accidental
  `?value` added at any call site stays harmless. The `secrecy` crate
  ships the same idea as `Secret<T>`, with `expose_secret()` marking
  every reveal point.
- Logging production traffic: record metadata — path, status, byte
  count, content type — never whole bodies, which can embed anything.
- Auditing before shipping: run staging with `RUST_LOG=trace` and
  inspect the fields that actually leave the process.

Avoid when:

- "Redacting" by truncation — the first characters of a key are still
  a key fragment, and still reportable.
- Assuming Debug output is developer-only: `?value` lands in the same
  shipped, indexed, retained stream as everything else.

## Idiomatic

```rust
use tracing::{info, instrument};

// A redacting newtype: the value cannot print itself, anywhere.
#[derive(Clone)]
struct Sensitive(String);

impl Sensitive {
    fn reveal(&self) -> &str {
        &self.0
    }
}

impl std::fmt::Debug for Sensitive {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("[redacted]")
    }
}

impl std::fmt::Display for Sensitive {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("[redacted]")
    }
}

struct Login {
    username: String,
    value: Sensitive,
}

// skip() keeps the whole argument out of the auto-captured fields;
// fields() states explicitly what is safe to record.
#[instrument(skip(request), fields(username = %request.username))]
async fn authenticate(request: &Login) -> bool {
    info!("authenticating");
    !request.value.reveal().is_empty()
}
```

## Non-idiomatic

```rust
use tracing::instrument;

struct Login {
    username: String,
    value: String,
}

// instrument captures every argument as a span field by default, so
// the auth value rides along automatically; ?request is the same
// mistake made on purpose — one Debug dump ships the username, the
// value, and any PII attached to the request.
#[instrument]
async fn authenticate(request: &Login) -> bool {
    tracing::info!(?request, "authenticating");
    true
}
```

Worse: logs ship to hosted aggregators with weaker access controls
than the secret store, are retained for weeks, and get exported to
support tooling — a credential in a log line must be rotated, not
deleted, and a leaked email or payment identifier is a reportable
incident. A redacting newtype beats per-call discipline because
protection lives with the data, not with each author; see
[tracing-instrument-spans.md](tracing-instrument-spans.md) for what
`#[instrument]` captures in the first place.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `obs-no-sensitive-data` — https://github.com/leonardomso/rust-skills
