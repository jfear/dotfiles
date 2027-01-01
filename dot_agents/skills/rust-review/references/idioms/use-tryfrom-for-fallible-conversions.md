<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/use-tryfrom-for-fallible-conversions.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Implement `TryFrom`, never a panicking `From`, when a conversion can fail

> TL;DR: `From`'s signature is a promise that the conversion is infallible; if
> input can arrive outside the target's range, return `TryFrom`'s `Result` with
> a named error type instead of an `assert!` inside `From`.

## Use when / avoid when

Use `TryFrom` when:

- Input legitimately arrives from the world outside the compiler — a port from a
  config file, a number from the network, a string to parse — and out of range
  is a data condition callers must handle, not a bug.
- Narrowing between types (`u32` into `u16`, `i64` into `usize`) so the std
  error pattern (`TryFromIntError`-style) or your own named error applies.
- Failure should flow with `?` and compose into the crate's error enum
  ([domain-error-enum-per-crate](domain-error-enum-per-crate.md)): a `Result` is a value; a panic is an abort
  of the caller's control flow.

Keep `From` (avoid `TryFrom`: std supplies it for every `From` type) when:

- The conversion truly cannot fail: widening (`From<u16> for u32`), or when the
  input's *type* already proves the invariant — idiomatic-rust-book's
  `From<[T; LENGTH]> for Buffer<T, LENGTH>` checks nothing because the array
  type carries the length.
- Violation can only be a caller bug in your own code — then an assertion is the
  book's defensible choice (see the paragraph after the Non-idiomatic block),
  and [panic-only-unrecoverable](panic-only-unrecoverable.md) is the policy it leans on.

Parsing text is the one fallible conversion with its own dedicated trait:
implement `FromStr`, which is what `str::parse` runs on. `TryFrom<&str>` is the
fallback, not the peer — `FromStr` carries no lifetime parameter, so a result
that *borrows* from the input string can only ever be a `TryFrom<&'a str>`.
Where generic callers might bound on either, implement both, delegating one to
the other and sharing a single error type — `http::Method` implements `FromStr`
and `TryFrom<&str>` with the same `InvalidMethod`.

## Idiomatic

```rust,run
use std::error::Error;
use std::fmt::{self, Display};

#[derive(Debug, PartialEq)]
struct Port(u16);

#[derive(Debug, PartialEq)]
struct PortOutOfRange {
    value: u32,
}

impl Display for PortOutOfRange {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "port {} does not fit in a u16", self.value)
    }
}

impl Error for PortOutOfRange {}

impl TryFrom<u32> for Port {
    type Error = PortOutOfRange;
    fn try_from(value: u32) -> Result<Self, Self::Error> {
        u16::try_from(value)
            .map(Self)
            .map_err(|_| PortOutOfRange { value })
    }
}

// The contract says in one type what the old assert only meant.
fn load_port(configured: u32) -> Result<Port, PortOutOfRange> {
    Port::try_from(configured)
}

fn main() {
    assert_eq!(load_port(8080), Ok(Port(8080)));
    let err = load_port(70_000).unwrap_err();
    println!("rejected cleanly: {err}");
    assert!(err.to_string().contains("does not fit"));
}
```

## Non-idiomatic

```rust
#[derive(Debug)]
struct Port(u16);

impl From<u32> for Port {
    fn from(value: u32) -> Self {
        assert!(value <= 65_535, "port out of range");
        Self(value as u16)
    }
}

// Infallible at the call site in type and signature —
// until the config file says 70000.
fn load_port(configured: u32) -> Port {
    Port::from(configured)
}

fn main() {
    let port = load_port(8080);
    assert_eq!(port.0, 8080);
    println!("the happy path loads: {port:?}");
}
```

Worse: the signature lies. `Port::from(u32) -> Port` advertises infallibility,
so callers correctly write no handling — and a configured port of 70000, data no
compiler can see, aborts the process: `assert!` fires in release builds too,
unlike the silent wrap the `as u16` inside would otherwise do. There is no
channel for the failure: no `?`, no `Error::source`, no fallback — a caller who
*does* know configs lie must re-check the range before every call, making that
private check the real contract. api-guidelines takes exactly this line:
`From<u32>` is *not* implemented for `u16` "because the conversion may not be
possible if the integer is too big"; `TryFrom<u32>` is implemented "and returns
an error if the integer is too big". The error type above is well-formed per
C-GOOD-ERR: it implements `Error` and `Display`, carries the rejected value, and
phrases itself lowercase and concise — never `()`.

The counter-position, fairly stated: idiomatic-rust-book ch07 ships
`impl From<Vec<T>> for Buffer<T, LENGTH>` with `assert_eq!(LENGTH, v.len())`
inside — and within its own frame that is defensible. `Buffer`'s length is part
of its *type*, so a wrong-length `Vec` can only come from a caller bug; the
assert converts a would-be silent corruption into a loud stop at the bug site,
which is what [panic-only-unrecoverable](panic-only-unrecoverable.md) sanctions for programmer errors.
Note, though, that the same chapter's other crate implements the sibling
conversion as an honest `From<[T; LENGTH]>` — the type system version of the
invariant, checked by nobody at runtime because the array type checks it for
free. Read the pair as the book drawing its own line: assert-in-From is a
debugging claim that no data can reach the bad case, and the moment an attacker
or a config file *can*, that claim becomes a remote abort. `TryFrom` is what an
honest contract looks like when the input is data.

## Related

- [implement-from-and-tryfrom-not-into](implement-from-and-tryfrom-not-into.md) — which conversion trait to write and
  on which type; this note is its fallible half
- [validate-newtypes-at-construction](validate-newtypes-at-construction.md) — `TryFrom` is the validating
  constructor: check once at the boundary, trust the type forever after
- [name-overflow-behavior-explicitly](name-overflow-behavior-explicitly.md) — same stance for arithmetic: an
  out-of-range result is a value (`checked_add`), not a panic
- [panic-only-unrecoverable](panic-only-unrecoverable.md) — the policy that licenses assert-in-From for
  programmer bugs, and condemns it for data
- [unwrap-in-tiny-scopes](unwrap-in-tiny-scopes.md) — a panicking API forces every call site to share
  the burden of proving the bad case impossible
- [error-types-implement-error-send-sync](error-types-implement-error-send-sync.md) — the well-formed error this note's
  `TryFrom` returns
- [error-message-style](error-message-style.md) — the `Display` text follows the lowercase, no
  trailing punctuation convention

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://github.com/rust-lang/api-guidelines> ,
<https://doc.rust-lang.org/std/str/trait.FromStr.html> ,
<https://docs.rs/http/latest/http/method/struct.Method.html>

- idiomatic-rust-book — ch07/blanket-trait/src/main.rs (counter-position):
  `impl From<Vec<T>> for Buffer<T, LENGTH>` with `assert_eq!(LENGTH, v.len())` —
  the book treats a wrong-length vector as programmer error, so an assert in
  `From` is acceptable there
- idiomatic-rust-book — ch07/buffer/src/main.rs:
  `From<[T; LENGTH]> for Buffer<T, LENGTH>` from the same chapter — the same
  book's infallible conversion, where the array type carries the invariant and
  the `From` promise holds
- api-guidelines — src/interoperability.md (C-CONV-TRAITS): `From<u32>` is not
  implemented for `u16` because the conversion may be impossible;
  `TryFrom<u32> for u16` returns an error when the value is too big
- api-guidelines — src/interoperability.md (C-GOOD-ERR): error types are
  meaningful and well-behaved — `Error` + `Display`, lowercase concise messages,
  never `()` as the error type
- std — `str::FromStr` docs: `fn from_str(s: &str) -> Result<Self, Self::Err>`
  with no lifetime parameter — the output cannot borrow from the input;
  `str::parse` works for any `FromStr` type
- http — `Method` implements `FromStr` and `TryFrom<&str>` sharing one
  `InvalidMethod` error type
