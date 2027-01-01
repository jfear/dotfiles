<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/convert-foreign-errors-early.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Convert foreign-crate errors into the crate-local `Error` at the first boundary

> TL;DR: convert on the line that produces the foreign error, where the variable
> name and the offending value are still in scope; a `map_err` at the end of a
> chain gets a context-free error late and drops what it could have said.

## Use when / avoid when

Use when:

- You call `std` or another crate inside your own API: the call crosses an
  interface boundary, so `map_err` (or `?` with an `impl From`) converts there.
- You write an internal helper several modules call: its signature should
  already speak the crate's `Error`, so mid-chain helpers never carry
  `io::Error` upward.
- You audit a chain whose final `map_err` closure cannot name the step, the
  input, or the variable that failed — the conversion is too late.

Avoid when:

- You are in the executable's `main` or a thin entry-point glue module: foreign
  types are already terminal there, and wrapping once for the user is enough.
- The failure needs local recovery (retry on `WouldBlock`, fall back on
  `NotFound`) — handle the foreign variant at the call before converting what
  remains.

## Idiomatic

```rust
use std::env;
use std::error::Error as StdError;
use std::fmt;
use std::num::ParseIntError;

#[derive(Debug)]
enum Error {
    EnvVar { name: &'static str, source: env::VarError },
    BadPort { name: &'static str, value: String, source: ParseIntError },
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::EnvVar { name, .. } => {
                write!(f, "cannot read environment variable `{name}`")
            }
            Self::BadPort { name, value, source } => {
                write!(f, "cannot parse port `{name}` from `{value}`: {source}")
            }
        }
    }
}

impl StdError for Error {
    fn source(&self) -> Option<&(dyn StdError + 'static)> {
        match self {
            Self::EnvVar { source, .. } => Some(source),
            Self::BadPort { source, .. } => Some(source),
        }
    }
}

// Each std error is born and converted on the same line: the signature
// never mentions a foreign type.
fn read_port() -> Result<u16, Error> {
    let value = env::var("PORT")
        .map_err(|source| Error::EnvVar { name: "PORT", source })?;
    value
        .parse::<u16>()
        .map_err(|source| Error::BadPort { name: "PORT", value, source })
}

fn main() {
    // SAFETY: single-threaded example; nothing else reads the env.
    unsafe { env::set_var("PORT", "80x0") };
    let err = read_port().err().expect("80x0 is not a port");
    let msg = err.to_string();
    assert!(msg.contains("PORT"));
    assert!(msg.contains("80x0"));
    assert_eq!(
        err.source().map(ToString::to_string).as_deref(),
        Some("invalid digit found in string")
    );
    println!("{msg}");
}
```

## Non-idiomatic

```rust
use std::env;
use std::fmt;

#[derive(Debug)]
enum Error {
    BadPort(String),
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::BadPort(reason) => write!(f, "cannot determine port: {reason}"),
        }
    }
}

fn read_port() -> Result<u16, Error> {
    env::var("PORT")
        .ok()
        .map(|value| value.parse::<u16>())
        .transpose()
        .map_err(|source| Error::BadPort(source.to_string()))?
        .ok_or_else(|| Error::BadPort(String::from("variable was not set")))
}

fn main() {
    // SAFETY: single-threaded example; nothing else reads the env.
    unsafe { env::remove_var("PORT") };
    let missing = read_port().err().expect("unset PORT must fail");
    unsafe { env::set_var("PORT", "80x0") };
    let unparseable = read_port().err().expect("80x0 is not a port");
    assert_eq!(missing.to_string(), "cannot determine port: variable was not set");
    println!("{unparseable}");
}
```

Worse: the single `map_err` runs at the end of the chain, where — as the
upstream avoid comment puts it — the error "comes from somewhere in the chain
above". By then `value` has been consumed by `parse`, the variable name has to
be hard-typed into the closure and can drift, and `source.to_string()` throws
the typed cause away. The `.ok()` earlier in the chain is worse still:
`VarError` is silently discarded, so a missing variable and an unparseable one
collapse into one string-carrying variant. In a real multi-call chain the cost
compounds — every intermediate helper must name the foreign types in its
signature, and the transition to your error language is slow and leaky instead
of abrupt and local.

## Related

- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — the `?`-plus-`From` mechanics; this
  note is about where conversion belongs, not how it reads
- [error-source-field](error-source-field.md) — convert early but keep the foreign error typed in a
  `source` field, never `to_string`-flattened like the block above
- [domain-error-enum-per-crate](domain-error-enum-per-crate.md) — the crate-local enum is the language the
  boundary translates into
- [error-result-at-root](error-result-at-root.md) — one exported `Error` makes early conversion cheap
  everywhere in the crate

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/error-and-panic-discipline.md: Error conversion
  section — "Errors returned from other crates should be converted to current
  [sic] the crate's `Error` type at the earliest reasonable opportunity"; the
  do/avoid `env::var` + `Url::parse` pair whose avoid comment reads "The error
  to be mapped comes from somewhere in the chain above!"
