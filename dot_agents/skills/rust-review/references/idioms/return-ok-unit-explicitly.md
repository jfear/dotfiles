<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/return-ok-unit-explicitly.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# End `Result<()>` fns with explicit `Ok(())`; write empty arms as `{}`, not `()`

> TL;DR: the golden path of a `Result<()>` function returns no information, so
> say so — end fallible calls with `?` and finish with `Ok(())`; a control-flow
> `match` writes its do-nothing arm as `{}`.

## Use when / avoid when

Use when:

- A `Result<()>` function's last act is another `Result<()>` call — append `?`
  to it and return `Ok(())`, instead of handing the caller the callee's return
  value by tail-position accident.
- A `match` used for control flow has an arm that does nothing — write `{}`; the
  arm is a block that finishes, not an expression evaluating to unit.
- `main` returns `Result` — same rule: explicit `Ok(())` on the happy path.

Avoid when:

- The function's real product *is* the inner call's value — forwarding a
  computed `Result<T>` with `?`-free tail position is correct when `T` is the
  point.
- The `match` itself yields a value to bind or return — then each arm is an
  expression and `=> ()` is honest; this rule targets matches whose result
  nobody consumes.

## Idiomatic

```rust
use std::fmt;

#[derive(Debug)]
enum SetupError {
    EmptyName,
    Io(std::io::Error),
}

impl fmt::Display for SetupError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::EmptyName => write!(f, "cannot configure an empty name"),
            Self::Io(err) => write!(f, "cannot write build log: {err}"),
        }
    }
}

impl From<std::io::Error> for SetupError {
    fn from(err: std::io::Error) -> Self {
        Self::Io(err)
    }
}

fn check_name(name: &str) -> Result<(), SetupError> {
    if name.is_empty() {
        return Err(SetupError::EmptyName);
    }
    Ok(())
}

fn write_log(name: &str) -> Result<(), SetupError> {
    std::fs::write("build.log", format!("built {name}\n"))?;
    Ok(())
}

fn apply(name: &str) -> Result<(), SetupError> {
    check_name(name)?;
    match name {
        "skip" => {}
        _ => write_log(name)?,
    }
    Ok(())
}

fn main() -> Result<(), SetupError> {
    apply("widget")?;
    assert_eq!(std::fs::read_to_string("build.log")?, "built widget\n");
    assert!(matches!(apply(""), Err(SetupError::EmptyName)));
    apply("skip")?;
    println!("golden path returns nothing, explicitly");
    Ok(())
}
```

## Non-idiomatic

```rust
use std::fmt;

#[derive(Debug)]
enum SetupError {
    EmptyName,
    Io(std::io::Error),
}

impl fmt::Display for SetupError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::EmptyName => write!(f, "cannot configure an empty name"),
            Self::Io(err) => write!(f, "cannot write build log: {err}"),
        }
    }
}

impl From<std::io::Error> for SetupError {
    fn from(err: std::io::Error) -> Self {
        Self::Io(err)
    }
}

fn announce(name: &str) {
    println!("building {name}");
}

fn write_log(name: &str) -> Result<(), SetupError> {
    std::fs::write("build.log", format!("built {name}\n"))?;
    Ok(())
}

fn apply(name: &str) -> Result<(), SetupError> {
    if name.is_empty() {
        return Err(SetupError::EmptyName);
    }
    match name {
        "skip" => (),
        other => announce(other),
    }
    write_log(name)
}

fn main() -> Result<(), SetupError> {
    apply("widget")?;
    assert_eq!(std::fs::read_to_string("build.log")?, "built widget\n");
    println!("works today, couples apply to write_log's return type");
    Ok(())
}
```

Worse: `apply`'s result is now whatever `write_log` happens to return. The
moment `write_log` grows a payload — `Result<BuildReport, SetupError>` — `apply`
stops compiling for a reason invisible at its own signature, the "strange
dependency" the rule exists to kill. Writing `write_log(name)?; Ok(())` states
the contract: on the golden path this function returns nothing. And `=> ()`
types the empty arm as a value expression, where the `match` is plainly control
flow — `{}` matches how the reader parses it.

## Related

- [early-returns](early-returns.md) — the guard clauses that leave before the `Ok(())`
- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — the `?` that feeds the explicit
  ending
- [error-result-at-root](error-result-at-root.md) — `main() -> Result` still ends with `Ok(())`

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/function-discipline.md: "No-information
  returns" — expressions returning `()` or `!` end with a semicolon; "If a
  function which returns `Result<()>` ends in a function call which also returns
  `Result<()>`, instead use the `?` operator and an explicit `Ok(())` return"; a
  `match` expected to return `()` is control flow, so do-nothing branches are
  `.. => {}` rather than `.. => ()`
