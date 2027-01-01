<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/unwrap-in-tiny-scopes.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Confine `.unwrap()` to tiny scopes whose panic can only be programmer error; `expect` with a reason elsewhere

> TL;DR: an `unwrap()` is acceptable only when the value it unwraps is built a
> few lines away from constants you can check by eye; anywhere the guarantee
> travels farther or comes from outside, use `?`, or
> `expect("why it cannot fail")`.

## Use when / avoid when

`unwrap()` is confined (acceptable):

- The receiver is a literal you can verify at review time — rust-best-practices'
  example is `Regex::new("...").unwrap()`, where "a panic can only occur if the
  raw regex constant is invalid"; the std-only twin is `"...".parse().unwrap()`
  on a well-formed literal, a few lines from it.
- The scope between guarantee and unwrap is a statement or two, so a future edit
  that breaks the guarantee edits both lines.
- A lock's `PoisonError`: the cheats.rs footnote (cross-check, not a co-source)
  argues unwrapping it is often right, because the error means another thread
  already panicked and unwrapping simply propagates that panic.
- Tests and examples, where the panic trace is the diagnostics.

`unwrap()` is not confined (replace it):

- The `Option`/`Result` is derived from user input, environment, I/O, or any
  value whose path from source to unwrap spans functions — rust-best-practices'
  warning is that if that code changes — "as is very likely in code still under
  active development" — production code may panic.
- You cannot state the precondition in one clause — then it does not exist, and
  the call must become `?` (with `ok_or`/`ok_or_else` for `Option`s).
- The type system could carry the guarantee instead ("very much preferable"):
  parse once into a typed field at the boundary, unwrap nothing downstream.

## Idiomatic

```rust
use std::net::Ipv4Addr;
use std::sync::Mutex;

fn main() {
    // Tiny scope, programmer-only failure: this literal is right here, and
    // only an edit to this line can make the parse fail.
    let addr: Ipv4Addr = "127.0.0.1".parse().unwrap();
    assert_eq!(addr.octets(), [127, 0, 0, 1]);

    // PoisonError here can only mean another thread panicked already;
    // unwrapping propagates that panic instead of inventing an error path.
    let counter = Mutex::new(0u32);
    *counter.lock().unwrap() += 1;
    assert_eq!(*counter.lock().unwrap(), 1);

    // Elsewhere: expect names the precondition in the panic message, so a
    // broken invariant reports the reason instead of "called Option::unwrap".
    let first = "abc".bytes().next().expect("literal \"abc\" is non-empty");
    assert_eq!(first, b'a');
    println!("unwraps live only where only the programmer could break them");
}
```

## Non-idiomatic

```rust
use std::net::Ipv4Addr;

fn describe_cidr(input: String) -> String {
    let trimmed = input.trim().to_lowercase();
    let parts: Vec<&str> = trimmed.split('/').collect();
    // Long scope, outside origin: `input` arrives from a user, the guarantee
    // (if any) was established in another module, and neither unwrap says so.
    let mask = parts[1].parse::<u8>().unwrap();
    let addr: Ipv4Addr = parts[0].parse().unwrap();
    format!("{addr}/{mask}")
}

fn main() {
    // This sample keeps the example quiet; hand the same function
    // "203.0.113.9" (no mask) or "lan/24" and the process aborts two calls
    // away from main.
    println!("{}", describe_cidr(String::from("203.0.113.9/24")));
}
```

Worse: each `unwrap()`'s precondition is a rumor about a distant caller.
`parts[1]` panics on index-out-of-bounds for input without a slash, and
`parse().unwrap()` panics on any non-numeric octet — both are *user* choices, so
the binary is one malformed argument from an abort whose message ("called
`Option::unwrap()` on a `None` value") names neither the input nor the field.
rust-best-practices' rule of thumb is the inverse scope: unwrap only "in code in
tiny scopes, where errors can only possibly originate from the programmer," and
elsewhere either let the type system enforce the precondition or `expect` with a
message following the panic conventions, which at least reports *why* the author
believed it could not fail.

**The counter-position.** The pattern books treat `unwrap()` mid-program as
normal shorthand: the Design-Patterns book's chapter-5 calculator `main` unwraps
factory parses and the whole builder chain (`close_paren` and `build` return
`Result<Self, String>`, so `?` would push error plumbing into a demo
`fn main()`), and cheats.rs (cross-check, not a co-source) even blesses
`my_lock.write().unwrap()` as the idiomatic "impossible illegal state" line.
Their register is binaries, demos, and tests — places where a panic is a
diagnostic, not an incident. The dispute is not really about `unwrap()` itself
but about scope: this note's rule and the books' examples coexist if "tiny
scope, programmer-only origin" is read as the admission test and every unwrap
outside it (like the CIDR parser above, which models a library function) becomes
`?` or a reasoned `expect`.

## Related

- [panic-only-unrecoverable](panic-only-unrecoverable.md) — the policy level above: when a panic may happen
  at all, before this note's scoping question arises
- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — the default replacement for an
  unwrap whose guarantee comes from outside the scope
- [error-message-style](error-message-style.md) — the conventions an `expect` reason should follow,
  since panic messages and error messages share them

## Sources

Upstream: <https://github.com/canonical/rust-best-practices> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- rust-best-practices — site/src/error-and-panic-discipline.md ("Panic calmly"):
  `.unwrap()` "should only be used in code in tiny scopes, where errors can only
  possibly originate from the programmer — e.g. in
  `Regex::new(\"...\").unwrap()`"; the replacements are type-system enforcement
  (preferred) or `expect` documenting the precondition, following panic-message
  conventions
- Design-Patterns-and-Best-Practices-in-Rust —
  ch5/correct-calculator/src/main.rs: the counter-position —
  `create_number("123").unwrap()` and `.close_paren().unwrap().build().unwrap()`
  used freely mid-`main`, outside any tiny programmer-error scope
- cheats.rs — content/\_index.md ("Idiomatic Rust" footnotes): cross-check only,
  not a co-source — prefer `?` over `.unwrap()`, "In the case of locks however
  the returned `PoisonError` signifies a panic in another thread, so unwrapping
  it (thus propagating the panic) is often the better idea," and
  `my_lock.write().unwrap()` shown as idiomatic
  (<https://github.com/ralfbiedert/cheats.rs>)
