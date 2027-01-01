<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/propagate-errors-with-question-mark.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Propagate errors with `?` over a domain error enum, not nested `match` on `Result`

> TL;DR: in a function returning `Result`, let `?` convert errors from other
> crates into your own error enum and propagate; keep `match` for the calls
> whose errors you actually handle.

## Use when / avoid when

Use when:

- A function body chains several fallible calls and every failure should abort
  with the crate's own error type.
- A foreign error such as `std::io::Error` enters your crate: one
  `impl From<io::Error> for AppError` lets `?` do the conversion at the
  boundary.

Avoid when:

- You handle one variant locally — retry, fall back, degrade — then `match` that
  call explicitly; forcing `?` discards the recovery.
- The function's contract is "never fails"; changing its signature to `Result`
  just to use `?` is the tail wagging the dog.

## Idiomatic

```rust,run
use std::io::{BufRead, BufReader, Cursor, Read};

#[derive(Debug)]
enum AppError {
    Io(std::io::Error),
    BadLineArgument(usize),
}

impl From<std::io::Error> for AppError {
    fn from(err: std::io::Error) -> Self {
        Self::Io(err)
    }
}

impl std::fmt::Display for AppError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Io(err) => write!(f, "io error: {err}"),
            Self::BadLineArgument(n) => write!(f, "bad line argument: {n}"),
        }
    }
}

fn read_nth_line(data: &str, n: usize) -> Result<String, AppError> {
    if n < 1 {
        return Err(AppError::BadLineArgument(0));
    }
    let mut bytes = Vec::new();
    Cursor::new(data).read_to_end(&mut bytes)?;
    let reader = BufReader::new(Cursor::new(bytes));
    reader
        .lines()
        .nth(n - 1)
        .map(|result| result.map_err(AppError::from))
        .unwrap_or_else(|| Err(AppError::BadLineArgument(n)))
}

fn main() -> Result<(), AppError> {
    let data = String::from("alpha\nbeta\ngamma");
    println!("line 2 reads: {}", read_nth_line(&data, 2)?);
    assert!(matches!(
        read_nth_line(&data, 0).err(),
        Some(AppError::BadLineArgument(0))
    ));
    if let Err(err) = read_nth_line(&data, 0) {
        println!("n = 0 rejected: {err}");
    }
    Ok(())
}
```

## Non-idiomatic

```rust
use std::io::{BufRead, BufReader, Cursor, Read};

fn read_nth_line(data: &str, n: usize) -> Result<String, std::io::Error> {
    let mut bytes = Vec::new();
    match Cursor::new(data).read_to_end(&mut bytes) {
        Ok(_) => match BufReader::new(Cursor::new(bytes)).lines().nth(n) {
            Some(inner) => match inner {
                Ok(line) => Ok(line),
                Err(err) => Err(err),
            },
            None => Err(std::io::Error::other("line number out of range")),
        },
        Err(err) => Err(err),
    }
}

fn main() {
    match read_nth_line("alpha\nbeta\ngamma", 1) {
        Ok(line) => println!("line: {line}"),
        Err(err) => println!("error: {err}"),
    }
}
```

Worse: every fallible step pays a two-armed `match` whose error arm is just
`Err(err) => Err(err)` — propagation written by hand. The pyramid grows one
indentation per call, domain errors have nowhere to live (only `io::Error`
fits), and the reader must diff each arm to discover that nothing is actually
handled. `?` says the same thing in one character, and `impl From` keeps the
conversion in one place instead of inside every arm.

## Related

- [domain-error-enum-per-crate](domain-error-enum-per-crate.md) — the enum `?` converts *into*; without it `?`
  has only the foreign type to propagate
- [unwrap-in-tiny-scopes](unwrap-in-tiny-scopes.md) — `?` is the default; `unwrap()` needs a scope small
  enough to prove infallible
- [avoid-stringly-typed-errors](avoid-stringly-typed-errors.md) — the same failure mode with the error type
  erased to `String`

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch04/read-nth-line-from-file/src/main.rs: `From` for
  `io::Error` plus `?` over an `Error` enum with an extra domain variant
- idiomatic-rust-book — ch03/basic-pattern-matching/src/main.rs: `write_to_file`
  (uses `?`) vs `write_to_file_without_result` (nested `match`) from the same
  chapter
