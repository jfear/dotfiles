<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/collect-first-error.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Collect an iterator of `Result`s to yield the first error, not a hand-rolled loop

> TL;DR: when an iterator's items are already `Result`s, annotate the target as
> `Result<Vec<T>, E>` and `.collect()` — it yields all the `Ok`s or the first
> `Err`, and stops pulling the iterator at that error.

## Use when / avoid when

Use when:

- A `map` chain produces `Result`s (a parse step with `?` inside the closure,
  one fallible call per input) and the operation is all-or-nothing: all values
  or the first failure.
- You are about to write a loop that pushes `Ok` values into a vector and
  `return Err`s at the first failure — that whole shape is one `collect`.
- The error type `E` is uniform across items; if items fail with different
  foreign errors, convert them into one domain error first so `FromIterator`
  applies.

Avoid when:

- You need every error, not just the first — then you want a
  collect-all-failures shape (e.g. `Result<Vec<T>, Vec<E>>`), which is a
  different pattern.
- Items must keep being processed after a failure, or partial results are
  meaningful alongside the error.

## Idiomatic

```rust
use std::cell::Cell;

fn parse_port(text: &str) -> Result<u16, String> {
    match text.trim().parse::<u16>() {
        Ok(0) => Err(String::from("cannot bind port 0")),
        Ok(port) => Ok(port),
        Err(_) => Err(format!("cannot parse port `{text}`")),
    }
}

fn main() {
    let ok_inputs = ["80", "443"];
    let ports: Result<Vec<u16>, String> =
        ok_inputs.iter().map(|&text| parse_port(text)).collect();
    assert_eq!(ports, Ok(vec![80, 443]));

    let consumed = Cell::new(0usize);
    let inputs = ["80", "not-a-number", "0"];
    let ports: Result<Vec<u16>, String> = inputs
        .iter()
        .inspect(|_| consumed.set(consumed.get() + 1))
        .map(|&text| parse_port(text))
        .collect();
    assert_eq!(ports, Err(String::from("cannot parse port `not-a-number`")));
    assert_eq!(consumed.get(), 2);
    println!("first error wins: {ports:?}");
}
```

`Result<Vec<T>, E>: FromIterator<Result<T, E>>` is the impl doing this: with all
`Ok`s it builds the collection; at the first `Err` it returns that error and
stops driving the iterator — the counter shows item `"0"` was never reached.

## Non-idiomatic

```rust
use std::sync::atomic::{AtomicUsize, Ordering};

static PARSED: AtomicUsize = AtomicUsize::new(0);

fn parse_port(text: &str) -> Result<u16, String> {
    PARSED.fetch_add(1, Ordering::SeqCst);
    match text.trim().parse::<u16>() {
        Ok(0) => Err(String::from("cannot bind port 0")),
        Ok(port) => Ok(port),
        Err(_) => Err(format!("cannot parse port `{text}`")),
    }
}

fn collect_hand_rolled(inputs: &[&str]) -> Result<Vec<u16>, String> {
    let mut ports = Vec::new();
    let mut failure: Option<String> = None;
    for text in inputs {
        match parse_port(text) {
            Ok(port) => ports.push(port),
            Err(err) => failure = Some(err),
        }
    }
    if let Some(err) = failure {
        return Err(err);
    }
    Ok(ports)
}

fn main() {
    let result = collect_hand_rolled(&["80", "not-a-number", "0"]);
    assert_eq!(result, Err(String::from("cannot bind port 0")));
    assert_eq!(PARSED.load(Ordering::SeqCst), 3);
    println!("last error wins after parsing everything: {result:?}");
}
```

Worse: the loop keeps going after the first failure, so fallible work with side
effects runs on input that will be discarded, and the accumulator ends up
reporting the *last* error — but the first error is the cause, the rest is
downstream noise. Even the disciplined version (`return Err` inside the loop)
re-implements `collect` line by line at every call site: reader cost per use,
and each copy needs re-auditing for exactly this drift.

## Related

- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — `?` inside the mapped closure is
  what produces the per-item `Result` that `collect` then folds
- [convert-foreign-errors-early](convert-foreign-errors-early.md) — one shared error type is what makes
  `FromIterator<Result<T, E>>` applicable across mixed sources
- [error-result-at-root](error-result-at-root.md) — the collected `Result` is what `main` returns

## Sources

Upstream: <https://github.com/ferrous-systems/elements-of-rust>

- elements-of-rust — README.md: "Pulling the First Error out of an Iterator over
  `Result`s" (Cleanup → Iteration Issues) — `collect` on an iterator of `Result`
  returns the collection of `Ok`s or the very first `Err`, unlocked by
  `impl FromIterator<Result<A, E>> for Result<V, E> where V: FromIterator<A>`;
  the shared `E` is why it hands back "the first encountered error"
