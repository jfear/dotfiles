<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/panic-only-unrecoverable.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Panic only for unrecoverable programmer bugs; prefer `?` and pattern matching over `unwrap()`

> TL;DR: a panic means "the programmer is wrong, not the input" — anything a
> user can trigger must leave the function as a `Result` value, so `?` and
> pattern matching replace `unwrap()` in production paths.

## Use when / avoid when

Use a panic (`panic!`, `unreachable!()`, `expect`):

- An invariant the code itself establishes is broken — an `unreachable` match
  arm, a postcondition that only a source edit can violate. The message
  convention ([error-message-style](error-message-style.md)): lowercase if it may be wrapped, and
  `internal error:` to signal whose fault it is.
- Tests: rust-best-practices names tests as an explicit exception, because a
  failed `unwrap()` prints a trace pointing at the failing line, while `?` in a
  test loses the origin of the error.
- Demo binaries and builder chains whose steps return `Result` — see the
  counter-position paragraph below.

Avoid panics entirely when:

- User input, environment variables, files, or network data reach the panic
  site: "a program which a user can easily crash is not a good program."
- You are writing a library `fn`: callers must be able to handle each failure,
  so failures are `Err` values, not panics.
- An `unwrap()` sits behind an `if x.is_ok()` guard — the guard and the unwrap
  can drift apart as the code changes; pattern-match instead so the proof and
  the use are the same construct.

## Idiomatic

```rust
enum ServeError {
    MissingPort,
    BadPort(std::num::ParseIntError),
}

impl std::fmt::Display for ServeError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::MissingPort => write!(f, "cannot read PORT: it is not set"),
            Self::BadPort(err) => {
                write!(f, "cannot parse PORT as a port number: {err}")
            }
        }
    }
}

fn port(env_port: Option<String>) -> Result<u16, ServeError> {
    let raw = env_port.ok_or(ServeError::MissingPort)?;
    Ok(raw.trim().parse::<u16>().map_err(ServeError::BadPort)?)
}

fn describe(env_port: Option<String>) -> String {
    // Pattern matching replaces the `if x.is_ok() { x.unwrap() }` shape:
    // the proof and the extraction live in one construct.
    match port(env_port) {
        Ok(p) if p >= 1024 => format!("serving on {p}"),
        Ok(p) => format!("refusing privileged port {p}"),
        Err(err) => format!("no port: {err}"),
    }
}

fn main() {
    assert_eq!(describe(Some(String::from("8080"))), "serving on 8080");
    assert_eq!(describe(Some(String::from("80"))), "refusing privileged port 80");
    assert!(describe(Some(String::from("http")))
        .starts_with("no port: cannot parse PORT as a port number"));
    assert_eq!(describe(None), "no port: cannot read PORT: it is not set");
    println!("every failure is a value, not a panic");
}
```

## Non-idiomatic

```rust
fn port(env_port: Option<String>) -> u16 {
    // Nothing here is the programmer's guarantee to enforce: both calls
    // decode user-supplied configuration.
    let raw = env_port.unwrap();
    raw.trim().parse::<u16>().unwrap()
}

fn main() {
    // The demo input succeeds, but the same `main` fed a shell without PORT,
    // or PORT=http, aborts inside `port` with a bare unwrap panic.
    println!("port: {}", port(Some(String::from("8080"))));
}
```

Worse: both panics are reachable by configuration alone, which is exactly the
"unrecoverable state as a result of user input" rust-best-practices forbids —
under `panic = "abort"` (a build option dependents can set) there isn't even
guaranteed cleanup. The `unwrap()`s also rely on preconditions that live only in
prose above them; when that code changes, "production code may panic," and the
panic message says `called Option::unwrap() on a None value` instead of naming
the missing `PORT`. The fixes rust-best-practices prescribes are, in order of
preference: let the type system make the failure unrepresentable, propagate with
`?` (with `ok_or`/`ok_or_else` for the `Option`), or `expect` with a documented
precondition.

**The counter-position.** The pattern books use `unwrap()` liberally outside
libraries, and the practice is not indefensible. The Design-Patterns book's
chapter-5 calculator `main` unwraps factory results and a builder chain —
`.close_paren().unwrap() .build().unwrap()` — where `close_paren` and `build`
return `Result<Self, String>`, so `?` has nowhere to go in a plain `fn main()`
without inventing error plumbing the demo doesn't need; and the cheats.rs "Don't
Panic" row (cross-check, not a co-source) adds a carve-out rust-best-practices
does not spell out: when the caller explicitly asked for the panicking contract
— calling `obtain()` rather than `try_obtain()` — panicking is itself the API.
The reconciliation the sources converge on: unrestricted `unwrap()` belongs to
binaries, examples, tests, and `obtain()`-style APIs whose name advertises
abortion; everything else follows the rule in this note.

## Related

- [unwrap-in-tiny-scopes](unwrap-in-tiny-scopes.md) — the scope mechanics for the `unwrap()`s a panic
  policy still permits
- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — the mechanism that replaces
  `unwrap()` on fallible paths
- [error-result-at-root](error-result-at-root.md) — the binary's `fn main() -> Result` that gives the
  counter-position's `?` somewhere to go

## Sources

Upstream: <https://github.com/canonical/rust-best-practices> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- rust-best-practices — site/src/error-and-panic-discipline.md ("Panic calmly"):
  panics only for unrecoverable states not caused by user input; over-use of
  `.unwrap()` is "a major red flag"; replace with the type system, `?`/`ok_or`,
  or `expect` following panic-message conventions; exceptions are tests and
  panic propagation (poisoned locks)
- Design-Patterns-and-Best-Practices-in-Rust —
  ch5/correct-calculator/src/main.rs: the counter-position — a demo binary
  unwraps `standard_factory.create_number("123").unwrap()` and the builder chain
  `.close_paren().unwrap().build().unwrap()`; builder.rs shows why: those steps
  return `Result<Self, String>`, so `?` would force error plumbing into `main`
- cheats.rs — content/\_index.md ("Idiomatic Rust" table, "Don't Panic" row):
  cross-check only, not a co-source — "If clearly user requested, e.g., calling
  `obtain()` vs. `try_obtain()`, panic ok too"
  (<https://github.com/ralfbiedert/cheats.rs>)
