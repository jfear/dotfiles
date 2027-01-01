<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/concrete-error-types-not-erased.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Use concrete error types in libraries; reserve `Box<dyn Error + Send + Sync + 'static>` for binaries and trait-object returns

> TL;DR: a library's public `Result` names a concrete enum so consumers can
> match it; erase to a trait object only where nobody inspects the error — the
> binary's root, or an API already returning trait objects.

## Use when / avoid when

Concrete (the dominant position):

- You are designing a library crate's public fallible API: dependents may need
  to react per failure — retry one variant, report another — which requires a
  type they can `match`.
- You reach for `Box<dyn Error>` inside a library because it is faster to write:
  rust-best-practices is blunt that type-erased errors "must not be used in
  library crates", because converting from erased errors back to a concrete one
  "is unreliable and unpleasant" for exactly the dependents who did not choose
  it.

Erased (the counter-position, legitimate in its zone):

- You are writing application-internal code where the only handler is the
  top-level report — one `Box<dyn Error + Send + Sync + 'static>` at the root
  and context added on the way up. This is rust-analyzer's internal convention:
  its style guide mandates `anyhow::Result` rather than plain `Result` in its
  own crates. The std-only rendering of that position is the boxed trait object;
  the Idiomatic block below shows it at the root.
- Your API is already dynamic — a trait-object return, pluggable backends — so
  erasure is forced; then the shape is not your preference to make loosely.

Avoid when:

- The error crosses a crate boundary a consumer links against:
  rust-best-practices calls erasure "a very strong opinion and one which may not
  be shared by a crate's dependants" — imposing it is the dependant's decision,
  not yours.
- Any caller might need `downcast_ref` (recover the concrete error type at
  runtime) or `match` today — then the concrete type is the API, not the box.

## Idiomatic

```rust
mod library {
    use std::fmt;

    #[derive(Debug)]
    pub enum RenderError {
        MissingVariable(String),
    }

    impl fmt::Display for RenderError {
        fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
            match self {
                Self::MissingVariable(name) => write!(f, "missing variable `{name}`"),
            }
        }
    }

    impl std::error::Error for RenderError {}

    pub fn expand(vars: &[(&str, &str)], key: &str) -> Result<String, RenderError> {
        vars.iter()
            .find(|(k, _)| *k == key)
            .map(|(_, v)| (*v).to_owned())
            .ok_or_else(|| RenderError::MissingVariable(key.to_owned()))
    }
}

fn main() -> Result<(), Box<dyn std::error::Error + Send + Sync + 'static>> {
    let vars = [("name", "world")];

    // A library consumer matches the concrete variant — no downcasting.
    match library::expand(&vars, "port") {
        Err(library::RenderError::MissingVariable(key)) => {
            println!("fallback for missing `{key}`")
        }
        Ok(value) => println!("unexpectedly found: {value}"),
    }
    assert!(matches!(
        library::expand(&vars, "nope"),
        Err(library::RenderError::MissingVariable(_))
    ));

    // At the binary root nobody inspects variants; the trait-object shape the
    // API guidelines prescribe is enough to report and exit.
    let page = library::expand(&vars, "name")?;
    println!("root printed: {page}");
    Ok(())
}
```

## Non-idiomatic

```rust
mod library {
    use std::fmt;

    // Private: consumers cannot even name this type.
    #[derive(Debug)]
    enum RenderError {
        MissingVariable(String),
    }

    impl fmt::Display for RenderError {
        fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
            match self {
                Self::MissingVariable(name) => write!(f, "missing variable `{name}`"),
            }
        }
    }

    impl std::error::Error for RenderError {}

    // Public API erased from the start: every failure arrives opaque.
    pub fn expand(
        vars: &[(&str, &str)],
        key: &str,
    ) -> Result<String, Box<dyn std::error::Error + Send + Sync + 'static>> {
        vars.iter()
            .find(|(k, _)| *k == key)
            .map(|(_, v)| (*v).to_owned())
            .ok_or_else(|| {
                Box::new(RenderError::MissingVariable(key.to_owned()))
                    as Box<dyn std::error::Error + Send + Sync + 'static>
            })
    }
}

fn main() {
    let err = library::expand(&[("name", "world")], "port")
        .err()
        .expect("absent key must fail");
    // `RenderError` is private, so downcast_ref::<RenderError>() cannot even be
    // spelled here; the consumer is left matching on rendered text.
    assert!(err.to_string().contains("missing variable"));
    println!("matched by text: {err}");
}
```

Worse: with the concrete type erased *and* private, a consumer cannot `match`,
cannot name, and cannot downcast — the only oracle is the rendered string, so
every rewording of `Display` is a silent break for anyone branching on it. That
is the cost rust-best-practices prices: erased errors are "often easier to use
when writing code" but "very problematic later on when attempting to inspect
errors", which is why their rule is concrete types in anything with dependents.

The counter-position deserves its due, and both camps actually agree on the
boundary. rust-analyzer mandates `anyhow::Result` — full type erasure — as
style, but inside an application whose only crate consumer is itself;
rust-best-practices concedes the ergonomic edge and limits its ban to "library
crates", allowing erasure in prototypes. When erasure is forced anyway
(trait-object returns), the API guidelines arbitrate the shape: "Typically
`Error + Send + Sync + 'static` will be the most useful for callers", with
`'static` kept precisely so `Error::downcast_ref` remains available as the
last-resort inspection the text-matching block above forfeits by hiding its
type.

## Related

- [domain-error-enum-per-crate](domain-error-enum-per-crate.md) — the concrete type a library exposes is one
  enum per crate
- [error-types-implement-error-send-sync](error-types-implement-error-send-sync.md) — the erased shape promises what
  concrete error types must provide anyway
- [error-source-field](error-source-field.md) — an `Internal` variant is the one place erasure is
  deliberate, bounded, and behind your own type
- [convert-foreign-errors-early](convert-foreign-errors-early.md) — early conversion into the concrete enum is
  what removes the temptation to erase mid-chain
- [error-result-at-root](error-result-at-root.md) — the crate-level `Error`/`Result` declarations
  follow the same library-vs-binary split

## Sources

Upstream: <https://github.com/canonical/rust-best-practices> ,
<https://github.com/rust-lang/api-guidelines> ,
<https://github.com/rust-lang/rust-analyzer>

- rust-best-practices — site/src/error-and-panic-discipline.md (Error types):
  the erased / enumerated / opaque taxonomy; erased errors ("`Box<dyn Error>`
  and `anyhow::Error`") "are often easier to use when writing code" but "must
  not be used in library crates", since dependents face converting back —
  "unreliable and unpleasant" — while enumerated errors make "responding to
  particular errors … far more robust"; the Avoid-when quote verbatim: "Type
  erasure is a very strong opinion and one which may not be shared by a crate's
  dependants"
- api-guidelines — src/interoperability.md (C-GOOD-ERR): where an API does
  return error trait objects, "Typically `Error + Send + Sync + 'static` will be
  the most useful for callers", and `'static` is what enables
  `Error::downcast_ref`
- rust-analyzer — docs/book/src/contributing/style.md (Error Handling Trivia):
  "Use `anyhow::Result` rather than just `Result`" — a large codebase's internal
  convention for app-internal error handling
