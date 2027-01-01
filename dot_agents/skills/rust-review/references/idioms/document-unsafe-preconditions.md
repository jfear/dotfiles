<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/document-unsafe-preconditions.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Document `// SAFETY:` preconditions on every `unsafe` fn and block

> TL;DR: every `unsafe fn` carries a `# Safety` section listing what callers
> must guarantee, and every `unsafe` block carries a `// SAFETY:` comment naming
> the invariant and who guarantees it; `unsafe` adopted "because it's faster"
> without profiling has no comment that redeems it.

## Use when / avoid when

Use when:

- You write an `unsafe fn`: its doc-comment `# Safety` section is the caller's
  contract — every precondition in words (non-null, NUL-terminated, live for the
  call, unmutated).
- You write an `unsafe` block: a comment prefixed `// SAFETY:` states which
  conditions make the raw operations inside sound (free of undefined behaviour)
  and who vouches for them, so a future maintainer under a bug report can see
  which condition was violated.
- You edit code next to an existing block: the comment must be maintained and
  updated in the same change; a stale `// SAFETY:` claim is trusted by auditors,
  so it misleads harder than no comment.

Avoid when:

- The block exists for speed alone: unless profiling categorically shows safety
  checks cost something globally significant, replace the `unsafe` with the safe
  equivalent — documentation does not license an unneeded one.
- The comment would only vouch ("SAFETY: I checked it's fine"): name the
  concrete condition and its guarantor, or the comment documents nothing.
- The crate is pure-safe anyway: then `#![forbid(unsafe_code)]` at the root is
  the precondition that needs no comment.

## Idiomatic

```rust
use std::ffi::{CStr, CString};

/// Echo a foreign C string, upper-cased, with its byte length.
///
/// # Safety
///
/// `msg` must be non-null, point to a valid, initialized, NUL-terminated C
/// string, and that memory must not be mutated or freed for the duration of
/// this call.
unsafe fn shout_foreign(msg: *const std::ffi::c_char) -> String {
    // SAFETY: `CStr::from_ptr` requires exactly the `# Safety` contract
    // above; this block adds nothing that could relax it.
    let text = unsafe { CStr::from_ptr(msg) };
    format!(
        "{} bytes: {}",
        text.to_bytes().len(),
        text.to_string_lossy().to_uppercase()
    )
}

fn main() {
    let c_arg = CString::new("hello").unwrap();
    // SAFETY: `c_arg` is a live C string, unmutated and not freed until
    // after this call returns.
    let echoed = unsafe { shout_foreign(c_arg.as_ptr()) };
    assert_eq!(echoed, "5 bytes: HELLO");
}
```

## Non-idiomatic

```rust
// Legal, plausibly "faster", and silent: `get_unchecked` deletes a bounds
// check nobody measured, and the precondition it depends on, that `values`
// is not empty, is written nowhere.
fn double_first(values: &[u32]) -> u32 {
    let first = unsafe { *values.get_unchecked(0) };
    first * 2
}

fn main() {
    assert_eq!(double_first(&[21]), 42);
    // `double_first(&[])` would not panic here; it would be undefined
    // behaviour. The safe spelling `values.first().copied()` returns an
    // `Option` instead of a latent fault.
}
```

Two failures in four lines, and neither is visible to the compiler. First, there
is no comment: nothing states that the raw read demands a non-empty slice, so
the next maintainer cannot tell whether an empty input is a supported case, and
when it misbehaves they have no condition to test against — the whole value of a
`// SAFETY:` comment is that "if something goes wrong in future, this will help
the future maintainer understand which conditions have been violated." Second,
the motive is speed alone: the check it removes was never profiled, and
rust-best-practices' unsafe discipline is explicit that unless safety checks
cost something globally significant, the safe equivalent wins outright —
`unsafe` spends user trust to buy nothing. Note the asymmetry the safe spelling
keeps: a wrong guess about `values.first()` is a panic or a handled `None`; a
wrong guess about `get_unchecked` is undefined behaviour with no comment to
revisit.

## Related

- [contain-unsafe-in-minimal-module](contain-unsafe-in-minimal-module.md) — containment shrinks the surface that
  must carry these contracts; this note documents whatever it leaves
- [forbid-unsafe-crate-wide](forbid-unsafe-crate-wide.md) — when the honest precondition is "this crate has
  no unsafe at all", say it with a root attribute
- [express-preconditions-in-signature](express-preconditions-in-signature.md) — prefer encoding the invariant in
  types so fewer of them need a comment
- [accept-ffi-strings-as-borrowed-cstr](accept-ffi-strings-as-borrowed-cstr.md) — the FFI boundary, where the
  non-null-and-NUL-terminated contract these comments state comes from
- [use-tryfrom-for-fallible-conversions](use-tryfrom-for-fallible-conversions.md) — a precondition that realistically
  fails belongs in a `Result`, not a comment

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/unsafe-discipline.md §Document preconditions:
  "Both `unsafe` functions and `unsafe` blocks must document their preconditions
  in a comment with the prefix `// SAFETY: `", maintained and updated as changes
  are made
- rust-best-practices — site/src/unsafe-discipline.md §Minimise unsafe: "because
  it's faster" is not a good reason alone; profiling must show a globally
  significant cost, and unnecessary `unsafe` should be replaced with the safe
  equivalent
