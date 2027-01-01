<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/error-source-field.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Wrap inner errors in a `source` field; hide internal variants behind an opaque `Internal`

> TL;DR: when a variant exists because another error caused it, name that field
> `source`, wire it through `Error::source`, and put dependency errors behind an
> `Internal` variant nobody outside the crate can see inside.

## Use when / avoid when

Use when:

- A variant represents a failure caused by another error (`io::Error`,
  `ParseIntError`): hold the cause in a field named `source` and return it from
  `Error::source` so consumers can walk the chain by type, not by string.
- A dependency's error type would otherwise appear in a public variant: that
  type is now your API, and its upgrades break your dependants — wrap it in an
  `Internal` whose contents are a private type.
- You decide what `source()` returns per variant; domain variants with no cause
  answer `None`.

Avoid when:

- The inner value is domain input, not a cause — a `BadValue(String)` carries no
  source; forcing the field there muddies the chain.
- The crate is a private binary with no API surface: the opaque wrapper buys
  compatibility you have no one to promise; the named `source` field still
  applies.

## Idiomatic

```rust
use std::error::Error as StdError;
use std::fmt;

// non_exhaustive: outside the crate no match is exhaustive, so adding
// variants later is not a breaking change.
#[derive(Debug)]
#[non_exhaustive]
enum Error {
    Io { path: String, source: std::io::Error },
    Internal(InternalError),
}

// Opaque: callers can match Internal but cannot name or inspect the type
// inside it.
#[derive(Debug)]
struct InternalError(InnerError);

#[derive(Debug)]
enum InnerError {
    Parse(std::num::ParseIntError),
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Io { path, source } => write!(f, "cannot access `{path}`: {source}"),
            Self::Internal(err) => write!(f, "{err}"),
        }
    }
}

impl fmt::Display for InternalError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.0)
    }
}

impl fmt::Display for InnerError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Parse(err) => write!(f, "{err}"),
        }
    }
}

impl StdError for Error {
    fn source(&self) -> Option<&(dyn StdError + 'static)> {
        match self {
            Self::Io { source, .. } => Some(source),
            Self::Internal(err) => Some(err),
        }
    }
}

impl StdError for InternalError {
    fn source(&self) -> Option<&(dyn StdError + 'static)> {
        Some(&self.0)
    }
}

impl StdError for InnerError {
    fn source(&self) -> Option<&(dyn StdError + 'static)> {
        match self {
            Self::Parse(err) => Some(err),
        }
    }
}

fn main() {
    let io_err = Error::Io {
        path: String::from("app.toml"),
        source: std::io::Error::new(
            std::io::ErrorKind::PermissionDenied,
            "permission denied",
        ),
    };
    assert_eq!(
        io_err.source().map(ToString::to_string).as_deref(),
        Some("permission denied")
    );

    let cause = "80x0".parse::<u16>().err().expect("80x0 is not a port");
    let hidden = Error::Internal(InternalError(InnerError::Parse(cause)));
    assert!(matches!(hidden, Error::Internal(_)));
    let layer = hidden.source().expect("Internal carries its cause");
    assert_eq!(
        layer.source().map(ToString::to_string).as_deref(),
        Some("invalid digit found in string")
    );
    println!("chain root reads: {}", hidden);
}
```

## Non-idiomatic

```rust
use std::fmt;

#[derive(Debug)]
enum ConfigError {
    Io(std::io::Error),
    BadPort(String),
}

impl fmt::Display for ConfigError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Io(err) => write!(f, "io error: {err}"),
            Self::BadPort(msg) => write!(f, "{msg}"),
        }
    }
}

// No impl of std::error::Error anywhere: there is no source() to walk.
fn load(path: &str) -> Result<String, ConfigError> {
    std::fs::read_to_string(path).map_err(ConfigError::Io)
}

fn parse_port(path: &str) -> Result<u16, ConfigError> {
    let text = load(path)?;
    let port = text.trim().parse::<u16>().map_err(|err| {
        ConfigError::BadPort(format!("cannot parse port in {path}: {err}"))
    })?;
    Ok(port)
}

fn main() {
    let err = parse_port("/nonexistent/app.toml")
        .err()
        .expect("missing file must fail");
    assert!(matches!(err, ConfigError::Io(_)));
    println!("{err}");
}
```

Worse in two directions. The parse cause is flattened into a `String`: with no
`Error` impl and no `source`, consumers get rendered text they cannot walk by
type — no retrying on `ErrorKind::WouldBlock`, no downcasting back to the
concrete cause, nothing but `Display`. And `Io(std::io::Error)` exposes a
dependency's type as public API: dependants match on it, so an upstream change
is now your breaking change. The fix is symmetric — causes live in a named
`source` field wired through `source()`, and types you do not want to promise
live behind `Internal`.

## Related

- [error-message-style](error-message-style.md) — the wrapper's own `Display` stays lowercase and
  unpunctuated while `source` carries the typed cause
- [error-types-implement-error-send-sync](error-types-implement-error-send-sync.md) — `source()` exists only on types
  implementing `Error`, and hidden payloads must stay `Send + Sync`
- [concrete-error-types-not-erased](concrete-error-types-not-erased.md) — `Internal` is the one place erasure is
  deliberate, bounded, and behind your own type
- [convert-foreign-errors-early](convert-foreign-errors-early.md) — converting at the boundary leaves only
  unclassifiable causes for `Internal` to catch
- [avoid-stringly-typed-errors](avoid-stringly-typed-errors.md) — the flattened `format!` cause above is the
  stringly-typed failure in miniature

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/error-and-panic-discipline.md: Error types
  section — "If one error wraps another, the inner error should be held in a
  field named `source`" with the `IO { path, source }` example, and the
  `Internal`/`InternalError`/private-`InternalErrorImpl` trio for hiding
  dependency errors from the public API
