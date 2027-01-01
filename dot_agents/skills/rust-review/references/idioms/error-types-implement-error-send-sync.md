<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/error-types-implement-error-send-sync.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Implement `Error` + `Display` + `Send` + `Sync` on your error types; never `description()`

> TL;DR: every `E` in a public `Result` implements `std::error::Error` and
> `Display`, keeps `Send + Sync` (so it survives threads and `io::Error`
> wrapping), and leaves the deprecated `description()` alone — `Display` is what
> gets printed.

## Use when / avoid when

Use when:

- You have defined any type `E` used in a `Result<T, E>` returned by a public
  function: `impl std::error::Error for E {}` plus a `Display` is the entry
  ticket — without `Error`, your type cannot be another error's `source()` or
  flow through error-handling machinery.
- Your error may cross threads: an error returned from `thread::spawn`, shared
  via `Arc`, or packaged with `std::io::Error::new` (whose bound is
  `Error + Send + Sync`) must satisfy those auto-traits — `Send` and `Sync` hold
  only if every field does.
- You want the thread-safety promise to survive refactors: add
  `assert_send::<E>()` / `assert_sync::<E>()` compile-time tests — empty generic
  functions that break the build once the bound stops holding, as
  `assert_behaves_like_an_error` below shows — the pattern the API guidelines
  recommend.

Avoid when:

- The error carries a non-thread-safe payload (`Rc`, a raw handle): the type
  silently loses `Send + Sync` — switch the payload (`Arc`, owned data) or
  document why this error is deliberately not thread-safe. The guidelines' own
  header qualifies "where possible", while a soundness-first reading — a data
  race is undefined behaviour — holds that a published error type is
  `Send + Sync` or documents why not.
- You are asked for a one-word error label: override `Display`, never
  `description()` — it is deprecated, and consumers who print errors use
  `Display` (message casing rules live in [error-message-style](error-message-style.md)).

## Idiomatic

```rust
use std::fmt;

#[derive(Debug)]
enum AppError {
    Missing(String),
    Malformed,
}

impl fmt::Display for AppError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Missing(key) => write!(f, "missing setting `{key}`"),
            Self::Malformed => write!(f, "malformed settings entry"),
        }
    }
}

impl std::error::Error for AppError {}

fn assert_behaves_like_an_error<E: std::error::Error + Send + Sync + 'static>() {}

fn lookup(settings: &str, key: &str) -> Result<String, AppError> {
    if !settings.contains('=') {
        return Err(AppError::Malformed);
    }
    settings
        .split(';')
        .find_map(|entry| {
            let (k, v) = entry.split_once('=')?;
            (k == key).then(|| v.to_owned())
        })
        .ok_or_else(|| AppError::Missing(key.to_owned()))
}

fn main() {
    assert_behaves_like_an_error::<AppError>();

    // Send: a thread can carry the error out in its return value.
    let handle = std::thread::spawn(|| lookup("host=local", "port"));
    match handle.join() {
        Ok(Err(AppError::Missing(key))) => println!("worker reported missing `{key}`"),
        Ok(other) => panic!("expected missing port, got {other:?}"),
        Err(_) => panic!("worker thread panicked"),
    }

    // Sync: a shared reference crosses threads through Arc.
    let shared = match lookup("host=local", "port") {
        Err(err) => std::sync::Arc::new(err),
        Ok(value) => panic!("settings had a port after all: {value}"),
    };
    let printed = std::thread::spawn(move || shared.to_string()).join();
    assert_eq!(
        printed.ok().as_deref(),
        Some("missing setting `port`")
    );

    // Error + Send + Sync payload is what lets io::Error wrap it.
    let wrapped = std::io::Error::new(
        std::io::ErrorKind::InvalidData,
        AppError::Missing(String::from("port")),
    );
    assert!(wrapped.to_string().contains("missing setting `port`"));

    // Display is what everyone prints; description() is never referenced.
    assert_eq!(AppError::Malformed.to_string(), "malformed settings entry");
    println!("Send, Sync, Error, Display all carry their weight");
}
```

## Non-idiomatic

```rust,ignore
// fails: `Rc<String>` cannot be sent between threads safely
use std::fmt;
use std::rc::Rc;

#[derive(Debug)]
enum ImportError {
    Missing(Rc<String>),
}

impl fmt::Display for ImportError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Missing(key) => write!(f, "missing setting `{key}`"),
        }
    }
}

impl std::error::Error for ImportError {
    #[allow(deprecated)]
    fn description(&self) -> &str {
        match self {
            Self::Missing(_) => "import error",
        }
    }
}

fn main() {
    let key = Rc::new(String::from("port"));
    let handle = std::thread::spawn(move || -> Result<(), ImportError> {
        Err(ImportError::Missing(key))
    });
    let err = handle.join().err().expect("thread body never panics");
    println!("{err}");
}
```

Worse on both counts, and the compiler catches only the loud half. The `Rc`
payload silently strips `Send` from `ImportError`, so no `thread::spawn` can
return it — one dependency's choice of pointer type has broken every caller that
wanted errors off a worker; the guidelines' Send/Sync requirement ("where
possible") exists precisely because non-`Send` errors cannot come back from
`thread::spawn`, non-`Sync` ones cannot ride an `Arc`, and neither can be
packaged by `io::Error::new`. The `description()` override is the quiet half: it
compiles, but it is deprecated and unreachable in practice — formatting an error
with `{}` or `to_string()` consults `Display`, never `description()`, so the API
guidelines' instruction is flat: it "should not be implemented", and "users
should always use `Display` instead".

## Related

- [avoid-stringly-typed-errors](avoid-stringly-typed-errors.md) — `()` fails this bar at every point: no
  `Error`, no `Display`, nothing to send
- [error-message-style](error-message-style.md) — the `Display` impl these rules demand has its own
  message conventions
- [error-source-field](error-source-field.md) — the `source()` chain is the main machinery unlocked
  by implementing `Error`
- [concrete-error-types-not-erased](concrete-error-types-not-erased.md) — `Error + Send + Sync + 'static` is also
  the contract on erased trait objects, same bar either way

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- api-guidelines — src/interoperability.md (C-GOOD-ERR): error types "should
  always implement the `std::error::Error` trait" and `Send`/`Sync` — with the
  `thread::spawn`, `Arc`, and `io::Error::new` rationales,
  `Error + Send + Sync + 'static` as the most useful trait-object shape, and
  "`Error::description()` should not be implemented. It has been deprecated and
  users should always use `Display` instead"
- api-guidelines — src/interoperability.md (C-SEND-SYNC): "Types are `Send` and
  `Sync` where possible", with the `assert_send`/`assert_sync` regression-test
  pattern
- Design-Patterns-and-Best-Practices-in-Rust — ch9/samsa/src/error.rs:
  `SamsaError` derives `Error` (via thiserror) with `Debug`, and keeps every
  payload `String`/plain so `Send + Sync` hold automatically for the published
  enum
