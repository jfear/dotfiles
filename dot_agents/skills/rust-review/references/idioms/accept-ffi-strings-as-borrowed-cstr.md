<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/accept-ffi-strings-as-borrowed-cstr.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Accept C strings by converting the raw pointer to `&CStr` in one minimal unsafe block

> TL;DR: in a function C calls with a `const char *`, turn the pointer into a
> borrowed `&CStr` with `CStr::from_ptr` in a single-line `unsafe` block; every
> operation after that is safe, tracked, and zero-copy.

## Use when / avoid when

Use when:

- You export a Rust API that C calls with `const char *`: take
  `*const std::ffi::c_char` in an `unsafe extern "C" fn`, convert once, and let
  the rest of the body work in Rust types.
- The foreign string should stay borrowed: `&CStr` makes passing it across the
  boundary a zero-cost operation — no copy, no allocation — and turns an
  "untracked" lifetime pointer into a tracked shared reference.
- The bytes then need validation before becoming `&str`: `to_str()` checks UTF-8
  and returns `Result`, `to_string_lossy()` degrades instead — pick deliberately
  and handle the error case.

Avoid when:

- C may mutate or free the buffer while you hold it: the borrow model is "valid
  and unmutated for the duration of the call"; anything longer needs a copy into
  a `CString` (and for the passing direction, see
  [keep-cstring-alive-across-ffi-call](keep-cstring-alive-across-ffi-call.md)).
- The argument is length-delimited rather than NUL-terminated: accept pointer
  plus length and rebuild with `slice::from_raw_parts`; `&CStr` would walk past
  the buffer hunting a zero byte.
- The boundary is Rust→C: you are producing, not accepting — build a `CString`
  and keep it alive across the call.

## Idiomatic

```rust
use std::ffi::{CStr, CString, c_char};

/// Log a borrowed C string from the foreign side: the raw pointer becomes a
/// `&CStr` in a one-line unsafe block, and everything after it is safe.
///
/// # Safety
///
/// `msg` must be non-null, point to a valid, NUL-terminated C string that is
/// not mutated for the duration of this call.
#[unsafe(no_mangle)]pub unsafe extern "C" fn mylib_log(msg: *const c_char) -> usize {
    // SAFETY: the caller guarantees the `# Safety` contract above; this is
    // the only raw-pointer read of `msg` in the crate.
    let msg: &CStr = unsafe { CStr::from_ptr(msg) };
    let len = msg.to_bytes().len();
    println!("[mylib] {} ({len} bytes)", msg.to_string_lossy());
    len
}

fn main() {
    // The C caller, modelled in Rust: a live, NUL-terminated buffer handed
    // across the boundary as a raw pointer.
    let c_msg = CString::new("hello from C").unwrap();
    // SAFETY: `c_msg` is a valid C string, alive and unmutated until after
    // this call returns.
    let logged = unsafe { mylib_log(c_msg.as_ptr()) };
    assert_eq!(logged, 12);
}
```

## Non-idiomatic

```rust
use std::ffi::{CString, c_char};
use std::ptr;

/// The copy-instead-of-borrow version from the source chapter: "ugly,
/// verbose, and contains a subtle bug". It compiles; at runtime the
/// `CString` reads one uninitialized byte (the bug is walked through in
/// the prose below — this block is compile-only, on purpose).
#[unsafe(no_mangle)]pub unsafe extern "C" fn mylib_log(msg: *const c_char) -> usize {
    unsafe extern "C" {
        unsafe fn strlen(s: *const c_char) -> usize;
    }
    let msg_len = strlen(msg);
    let mut msg_data = Vec::with_capacity(msg_len + 1);
    ptr::copy_nonoverlapping(msg.cast::<u8>(), msg_data.as_mut_ptr(), msg_len);
    msg_data.set_len(msg_len + 1);
    let msg_cstr = match CString::from_vec_with_nul(msg_data) {
        Ok(cstr) => cstr,
        Err(_) => return 0,
    };
    let msg_string = match msg_cstr.into_string() {
        Ok(text) => text,
        Err(_) => return 0,
    };
    println!("[mylib] {msg_string}");
    msg_string.len()
}

fn main() {
    let c_msg = CString::new("hello from C").unwrap();
    let logged = unsafe { mylib_log(c_msg.as_ptr()) };
    println!("logged {logged} bytes");
}
```

Copying looks defensive and is the opposite. It replaces one unsafe line with
four (strlen, copy_nonoverlapping, `set_len`, `from_vec_with_nul`), each adding
an invariant the code must now uphold — and the source chapter's version of this
shape carries a bug to prove it: `copy_nonoverlapping` copies `msg_len` bytes,
omitting the NUL terminator, while `set_len(msg_len + 1)` claims the padded
length is initialized. The last byte of the vector is uninitialized memory, so
`CString::from_vec_with_nul` reads out of bounds — undefined behaviour that
surfaces randomly: sometimes a panic, sometimes a stray character, sometimes a
crash, none of them pointing back at the arithmetic. The borrowed version cannot
rot that way: its unsafe surface is the single conversion, the borrow checker
owns everything after it, and the invariants it needs are exactly the four lines
of its `# Safety` section.

## Related

- [keep-cstring-alive-across-ffi-call](keep-cstring-alive-across-ffi-call.md) — the passing direction, Rust→C, where
  the binding (not the pointer) must outlive the call
- [contain-unsafe-in-minimal-module](contain-unsafe-in-minimal-module.md) — where this one-line conversion sits in
  a crate layout: the contained FFI module
- [document-unsafe-preconditions](document-unsafe-preconditions.md) — the `# Safety` section and `// SAFETY:`
  comment this boundary carries
- [accept-borrowed-types-in-signatures](accept-borrowed-types-in-signatures.md) — the same borrow-don't-copy instinct
  inside safe Rust
- [forbid-unsafe-crate-wide](forbid-unsafe-crate-wide.md) — why an FFI surface earns its own crate: this
  function's keyword is banned everywhere else

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/idioms/ffi/accepting-strings.md: the two principles (keep
  foreign strings borrowed; minimize the `unsafe` in converting C strings); the
  `mylib_log` example with its `# Safety` bullet list, one-line `CStr::from_ptr`
  conversion, and stated advantages ("the `unsafe` block is as small as
  possible", "untracked lifetime becomes a tracked shared reference", zero-cost
  passing); the copying alternative's terminator-arithmetic bug and its
  undefined behaviour
