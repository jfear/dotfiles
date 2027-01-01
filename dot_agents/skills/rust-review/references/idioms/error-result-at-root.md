<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/error-result-at-root.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Define the crate's `Error`/`Result` alias at `lib.rs` (or `error.rs`), not ad hoc per module

> TL;DR: the crate's `Error` and its `Result<T>` alias are the most important
> types it has — declare each once in a standard, outward-facing place (library
> crates: `lib.rs`; binaries: `error.rs` and `result.rs` at the root) and import
> them everywhere else.

## Use when / avoid when

Use when:

- You start a crate and the first public type you write is `Error`, placed at
  the standard location, with `type Result<T> = std::result::Result<T, Error>;`
  immediately below it (library) or in the root `result.rs` (binary).
- A second module needs to fail: `use` the root types instead of defining a
  module-local enum, so every signature in the crate speaks one error language.
- You review a crate whose seams compose with `Box<dyn Error>`: the missing
  piece is usually a root `Error` nobody declared.

Avoid when:

- The failure never crosses a module boundary — a private helper can return
  `Option` and let its caller convert at the real boundary.
- You are inside a test module or example where a throwaway local error keeps
  the reader local; the standard location is about the shipped interface.

## Idiomatic

```rust
// A binary crate compressed into one file: mod error stands for
// src/error.rs, mod result for src/result.rs, the top level for main.rs.
mod error {
    use std::fmt;

    #[derive(Debug)]
    pub enum Error {
        NotFound { path: String },
        Io { path: String, source: std::io::Error },
    }

    impl fmt::Display for Error {
        fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            match self {
                Self::NotFound { path } => write!(f, "cannot find `{path}`"),
                Self::Io { path, source } => write!(f, "cannot read `{path}`: {source}"),
            }
        }
    }

    impl std::error::Error for Error {
        fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
            match self {
                Self::Io { source, .. } => Some(source),
                Self::NotFound { .. } => None,
            }
        }
    }
}

mod result {
    pub type Result<T> = std::result::Result<T, crate::error::Error>;
}

use error::Error;
use result::Result;

fn load(path: &str) -> Result<String> {
    std::fs::read_to_string(path).map_err(|source| match source.kind() {
        std::io::ErrorKind::NotFound => Error::NotFound { path: path.to_string() },
        _ => Error::Io { path: path.to_string(), source },
    })
}

fn main() {
    let err = load("/nonexistent/app.toml").err().expect("missing file must fail");
    assert!(matches!(err, Error::NotFound { .. }));
    println!("{err}");
}
```

In a library crate the placement differs only in address: `Error` is defined in
`lib.rs` itself, immediately below the `mod` and `use` declarations, with the
`Result` alias immediately below it — the one exception the module-layout rules
allow at the crate root (see [mod-rs-declarations-only](mod-rs-declarations-only.md)).

## Non-idiomatic

```rust
mod db {
    #[derive(Debug)]
    pub enum DbError {
        Io(std::io::Error),
    }

    impl std::fmt::Display for DbError {
        fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            match self {
                Self::Io(err) => write!(f, "cannot read database: {err}"),
            }
        }
    }

    impl std::error::Error for DbError {}

    pub fn load_row(path: &str) -> Result<String, DbError> {
        std::fs::read_to_string(path).map_err(DbError::Io)
    }
}

mod render {
    #[derive(Debug)]
    pub enum RenderError {
        Empty,
    }

    impl std::fmt::Display for RenderError {
        fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            match self {
                Self::Empty => write!(f, "cannot render an empty row"),
            }
        }
    }

    impl std::error::Error for RenderError {}

    pub fn render(row: &str) -> Result<String, RenderError> {
        if row.is_empty() {
            return Err(RenderError::Empty);
        }
        Ok(format!("<row>{row}</row>"))
    }
}

// With no crate Error to compose into, the seam erases everything.
fn pipeline(path: &str) -> Result<String, Box<dyn std::error::Error>> {
    let row = db::load_row(path)?;
    Ok(render::render(&row)?)
}

fn main() {
    let err = pipeline("/nonexistent/row.txt")
        .err()
        .expect("missing file must fail");
    assert!(err.to_string().contains("database"));
    println!("pipeline failed: {err}");
}
```

Worse: every module invents its own error, so composition has no target. The
seam function had to reach for `Box<dyn std::error::Error>` — type erasure
forced by absence, which downstream consumers cannot match on and library
guidelines forbid. Each added module adds another enum and another `Result`
spelling; the moment two modules land in one file, their local `Result` aliases
collide and both get written out longhand. One root declaration turns every seam
into an ordinary `?` into `Error`.

## Related

- [domain-error-enum-per-crate](domain-error-enum-per-crate.md) — what the standard location houses: the one
  domain enum
- [mod-rs-declarations-only](mod-rs-declarations-only.md) — the module-layout rule whose one `lib.rs`
  exception lets `Error` sit at the root
- [convert-foreign-errors-early](convert-foreign-errors-early.md) — boundary conversion needs an importable
  root `Error` to convert into
- [error-source-field](error-source-field.md) — the root enum's variants wrap causes in `source`
- [concrete-error-types-not-erased](concrete-error-types-not-erased.md) — the `Box<dyn Error>` seam above is the
  fallback that a declared root type removes

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/structural-discipline.md: "Define `Error` and
  `Result` in a standard location" — library crates define `Error` in `lib.rs`
  immediately below the `mod` and `use` declarations with the `Result` alias
  immediately below it; binary crates use `error.rs` and `result.rs` in the root
  directory; the `mod.rs` structuring rules grant this the one `lib.rs`
  exception "given their central importance"
