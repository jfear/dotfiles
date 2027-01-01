<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/forbid-unsafe-crate-wide.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Add `#![forbid(unsafe_code)]` at the root of crates that must contain none

> TL;DR: when a crate's policy is zero `unsafe`, write `#![forbid(unsafe_code)]`
> as the crate root's first line — the compiler then rejects any future block,
> raw-pointer deref, or `transmute` (reinterpreting a value's bits as another
> type), so the promise is a build rule instead of a review habit.

## Use when / avoid when

Use when:

- A crate advertises "no unsafe" — a pure-safe façade, an application with a
  security policy, or a safe wrapper whose risky work lives one layer down in a
  dedicated crate: the attribute turns marketing into a machine-checked
  invariant.
- The team wants every `unsafe` addition to be a deliberate policy change: a
  contributor who needs one must edit the root attribute and face review, not
  slip a block past it.
- Remember the scope is the crate's own source: dependencies may still contain
  `unsafe` underneath, so the promise is "not authored here".

Avoid when:

- The crate genuinely needs `unsafe` — an FFI (foreign-function interface)
  wrapper ([accept-ffi-strings-as-borrowed-cstr](accept-ffi-strings-as-borrowed-cstr.md)) or raw-pointer core:
  forbidding makes it unbuildable; containment is the tool
  ([contain-unsafe-in-minimal-module](contain-unsafe-in-minimal-module.md)).
- Inline `#[cfg(test)]` unit tests use `unsafe`: the attribute is crate-wide and
  `forbid` cannot be re-`allow`ed, so such tests must move to the `tests/`
  directory, which compiles as a separate crate.

## Idiomatic

```rust
#![forbid(unsafe_code)]

// The crate's zero-unsafe promise, written as the first line of the crate
// root: any future `unsafe` block, raw-pointer deref, or `transmute` is a
// hard error at compile time, so review never has to police it by eye.
fn split_bytes(value: u32) -> [u8; 4] {
    value.to_le_bytes()
}

fn main() {
    assert_eq!(split_bytes(0x1234_5678), [0x78, 0x56, 0x34, 0x12]);
}
```

## Non-idiomatic

```rust
// The same byte-splitting in a crate whose "no unsafe" promise lives only in
// a README: a hand-rolled transmute slips into the library because nothing
// at the root forbids it, and it silently ties the crate to native endian-ness
// where `to_le_bytes` states its order.
fn split_bytes(value: u32) -> [u8; 4] {
    unsafe { std::mem::transmute(value) }
}

fn main() {
    assert_eq!(split_bytes(0x1234_5678), [0x78, 0x56, 0x34, 0x12]);
}
```

Identical behavior on today's machine, opposite guarantee. The safe
`to_le_bytes` could be replaced by worse code one pull request at a time and the
crate's promise — prose in a README — would catch nothing; `unsafe` enters
through review fatigue, not through a policy debate. Paste
`#![forbid(unsafe_code)]` onto this crate root and the drift stops at this line
with the error `usage of an unsafe block` (a declaration of an `unsafe fn` fails
as `declaration of an unsafe function`), pointing at both the offending code and
the attribute that outlawed it — and the net also catches `unsafe` hidden inside
inline unit tests. That is the difference the attribute buys: convention is
enforced by everyone remembering, the lint is enforced by the compiler
forgetting never.

## Related

- [contain-unsafe-in-minimal-module](contain-unsafe-in-minimal-module.md) — the tool for crates that cannot forbid:
  keep the unsafe, confine it
- [document-unsafe-preconditions](document-unsafe-preconditions.md) — inside crates that do contain `unsafe`,
  the per-block contract this attribute makes unnecessary elsewhere
- [no-raw-pointer-caching](no-raw-pointer-caching.md) — a policy violation this root attribute catches at
  compile time
- [express-preconditions-in-signature](express-preconditions-in-signature.md) — same move one level down: make the
  violation unrepresentable rather than reviewable

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch10/forbid-unsafe/src/main.rs: a crate whose first line
  is `#![forbid(unsafe_code)]`, kept buildable by keeping the chapter's
  `libc::printf` example commented out — the attribute plus an all-safe body is
  the whole idiom as the book renders it
