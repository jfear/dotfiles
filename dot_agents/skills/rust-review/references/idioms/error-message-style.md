<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/error-message-style.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Write `Display` error messages lowercase, verb-first, no trailing punctuation

> TL;DR: render errors as `cannot foo the bar` — lowercase start, a verb up
> front, no `.` or `!` — because the message may be wrapped into the middle of
> someone else's line.

## Use when / avoid when

Use when:

- You implement `Display` for a crate error type whose values may be wrapped by
  callers: a lowercase first letter is what keeps the joined chain readable.
- You phrase panic messages in library code — the same conventions apply there,
  with an `internal error:` prefix for internal faults.
- You choose wording for a variant's context; the shape `cannot <verb> <what>`
  is the pattern, and uppercase stays for acronyms and names (`TCP`, `NixOS`).

Avoid when:

- The string is only ever shown at the top level by your own CLI or GUI —
  capitalisation and punctuation belong to that presentation layer, and
  consistency inside one project outranks the default.
- The reader is a non-developer and the message must point them somewhere
  specific; a library reader gets facts, not advice, so tailor per audience.

## Idiomatic

```rust
use std::fmt;

#[derive(Debug)]
enum ConfigError {
    MissingVar { name: String },
    Io { path: String, source: std::io::Error },
}

impl fmt::Display for ConfigError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::MissingVar { name } => {
                write!(f, "cannot read required environment variable `{name}`")
            }
            Self::Io { path, source } => {
                write!(f, "cannot open config file `{path}`: {source}")
            }
        }
    }
}

fn main() {
    let err = ConfigError::Io {
        path: String::from("/etc/app.toml"),
        source: std::io::Error::new(
            std::io::ErrorKind::PermissionDenied,
            "permission denied",
        ),
    };
    let msg = err.to_string();
    assert_eq!(msg, "cannot open config file `/etc/app.toml`: permission denied");
    assert!(msg.chars().next().unwrap_or('#').is_lowercase());
    assert!(!msg.ends_with(['.', '!', '?', ';']));

    let missing = ConfigError::MissingVar { name: String::from("PORT") };
    assert_eq!(
        missing.to_string(),
        "cannot read required environment variable `PORT`"
    );
    println!("{msg}");
}
```

## Non-idiomatic

```rust
use std::fmt;

#[derive(Debug)]
enum ConfigError {
    MissingVar(String),
    Io(String),
}

impl fmt::Display for ConfigError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::MissingVar(name) => write!(f, "Missing environment variable: {}.", name),
            Self::Io(detail) => write!(f, "Error while reading file! ({detail})"),
        }
    }
}

fn main() {
    let err = ConfigError::MissingVar(String::from("PORT"));
    let msg = err.to_string();
    assert!(msg.starts_with('M'));
    assert!(msg.ends_with('.'));
    println!("{msg}");
}
```

Worse: the messages read as sentences bolted onto someone else's sentence. Once
a caller prepends context, the chain becomes
`Error while reading file! (Missing environment variable: PORT.)` — capitals
mid-line look dishevelled, and the punctuation doubles up.
`Missing environment variable` is also noun-first; the user learns what is
missing, not what could not be done. Std's own messages show the target:
`unexpected end of file`, `invalid IP address syntax` — lowercase, concise, no
trailing punctuation.

## Related

- [error-source-field](error-source-field.md) — the wrapper carries the typed cause while this style
  keeps the rendered chain readable
- [domain-error-enum-per-crate](domain-error-enum-per-crate.md) — one error enum per crate is what makes
  phrasing consistent across call sites
- [panic-only-unrecoverable](panic-only-unrecoverable.md) — panic messages follow the same conventions,
  prefixed `internal error:`
- [avoid-stringly-typed-errors](avoid-stringly-typed-errors.md) — message style prescribes `Display` of a
  typed error, not replacing the type with a message

## Sources

Upstream: <https://github.com/canonical/rust-best-practices> ,
<https://github.com/rust-lang/api-guidelines>

- rust-best-practices — site/src/error-and-panic-discipline.md: Error messages
  section — verb-first phrasing usually prefixed `cannot`, lowercase first
  letter when the error may be wrapped, uppercase for acronyms and standard
  names, consistent phrase form (`cannot foo the bar`), audience tailoring, and
  the same advice for panic messages
- api-guidelines — src/interoperability.md (C-GOOD-ERR): `Display` of an error
  type "should be lowercase without trailing punctuation, and typically
  concise", with std examples such as `unexpected end of file`
