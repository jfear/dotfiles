<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/contain-unsafe-in-minimal-module.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Confine `unsafe` to the smallest module that upholds the invariants, behind a safe façade

> TL;DR: put every raw operation in one small module that maintains the
> invariants and exposes a minimal, documented interface; the code around it is
> safe, and the only `unsafe` blocks left are one-liners at the boundary where
> the types prove the invariant.

## Use when / avoid when

Use when:

- You are wrapping a C library or raw-pointer machinery: name the invariants in
  one inner module and build the ergonomic API above it, the way `std::String`
  wraps `Vec<u8>` plus the UTF-8 invariant.
- Callers should never see the keyword: expose safe functions taking `&CStr`,
  slices, or validated newtypes (single-field wrappers that enforce the
  invariant), so writing the outer module means counting on the inner module's
  guarantees instead of re-auditing raw code.
- Someone must audit the crate later: the module boundary says exactly where to
  read, and outside it the compiler still checks everything.

Avoid when:

- There is no `unsafe` to contain — a safe implementation beats a well-contained
  unsafe one; discipline says drop `unsafe` wherever no strict functional
  requirement needs it.
- The façade would lie: a "safe" wrapper whose API still accepts arbitrary
  `*mut T` from callers upholds no invariant; containment is worthless without a
  real one.
- You are at the FFI (foreign-function interface) acceptance boundary itself —
  those functions must take raw pointers from C, so containment there is the
  one-line conversion ([accept-ffi-strings-as-borrowed-cstr](accept-ffi-strings-as-borrowed-cstr.md)).

## Idiomatic

```rust
use std::ffi::{CStr, CString};

// The crate's entire unsafe surface: one module that upholds the raw
// invariants and exposes a minimal, documented interface.
mod ffi {
    unsafe extern "C" {
        unsafe fn strlen(s: *const std::ffi::c_char) -> usize;
    }

    /// Byte length of a foreign C string, excluding the NUL terminator.
    ///
    /// # Safety
    ///
    /// `ptr` must be non-null, point to a valid, NUL-terminated string, and
    /// stay readable and unmutated for the duration of the call.
    pub(super) unsafe fn foreign_len(ptr: *const std::ffi::c_char) -> usize {
        // SAFETY: `strlen` demands exactly this function's `# Safety`
        // contract, which the caller has guaranteed to us.
        unsafe { strlen(ptr) }
    }
}

// The rest of the crate is safe code counting on the inner module; the only
// unsafe blocks are one-liners where the types prove the invariant.
fn word_report(word: &CStr) -> String {
    // SAFETY: `&CStr` guarantees a valid, NUL-terminated string, and this
    // borrow keeps it readable for the duration of the call.
    let len = unsafe { ffi::foreign_len(word.as_ptr()) };
    format!("{} ({len} bytes)", word.to_string_lossy().to_uppercase())
}

fn main() {
    let word = CString::new("hello").unwrap();
    assert_eq!(word_report(&word), "HELLO (5 bytes)");
}
```

## Non-idiomatic

```rust
use std::ffi::{CStr, CString};

// No containment: the raw operations sit in a free-floating `unsafe fn`
// whose contract nothing checks at the boundary, so every caller
// inherits the invariants and the audit surface is the whole body.
unsafe fn word_report(word: *const std::ffi::c_char) -> String {
    unsafe extern "C" {
        unsafe fn strlen(s: *const std::ffi::c_char) -> usize;
    }
    let len = unsafe { strlen(word) };
    let text = unsafe { CStr::from_ptr(word) }.to_string_lossy().to_uppercase();
    format!("{text} ({len} bytes)")
}

fn main() {
    let word = CString::new("hello").unwrap();
    let report = unsafe { word_report(word.as_ptr()) };
    assert_eq!(report, "HELLO (5 bytes)");
}
```

Same output, worse shape. The safe façade is gone: `word_report` takes the raw
pointer, so every call site must write an `unsafe` block and re-derive an
invariant the crate could have proven from a `&CStr`. The body is one unsafe
context — a later edit can slide safe bookkeeping into the unchecked zone with
no compiler signal — which is exactly the failure rust-best-practices'
unsafe-discipline chapter measures: a function wrapped in one big unsafe region
is far harder to maintain than the same code with a few one-line blocks, because
the block, not the function, is what the reviewer must audit. The patterns
book's advantages go the same way: containment restricts the unsafe code that
must be audited, and the outer module is cheap to write once you can count on
the inner one.

## Related

- [document-unsafe-preconditions](document-unsafe-preconditions.md) — every function and block inside the
  contained module still needs its `// SAFETY:` contract written down
- [forbid-unsafe-crate-wide](forbid-unsafe-crate-wide.md) — the endpoint of containment for crates where
  the answer is zero unsafe, compiler-enforced
- [accept-ffi-strings-as-borrowed-cstr](accept-ffi-strings-as-borrowed-cstr.md) — the canonical one-line unsafe block
  at a C boundary
- [no-raw-pointer-caching](no-raw-pointer-caching.md) — the invariant a contained module must never break
- [unwrap-in-tiny-scopes](unwrap-in-tiny-scopes.md) — the same minimize-the-audit-surface instinct
  applied to panics

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://github.com/canonical/rust-best-practices>

- patterns — src/patterns/structural/unsafe-mods.md: "create the smallest
  possible module that can uphold the needed invariants to build a minimal safe
  interface"; embed it in a larger module containing only safe code; advantages
  (restricts the unsafe code to audit, easier outer module); `toolshed` and
  `String`-over-`Vec<u8>` examples
- idiomatic-rust-book — ch10/unsafe-usage/src/main.rs: an `unsafe fn`, an
  `unsafe trait` with an `unsafe impl`, and each call site wrapped in its own
  narrow `unsafe` block rather than the whole program
- rust-best-practices — site/src/unsafe-discipline.md: minimise unsafe
  constructs; "minimise the scope of the `unsafe` blocks and functions"; one
  50-line function under a single unsafe block versus 56 lines with three
  one-line blocks
