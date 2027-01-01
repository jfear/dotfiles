<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/keep-cstring-alive-across-ffi-call.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Bind the `CString` to a variable outliving the FFI call; pass `Vec<u8>` when C may write

> TL;DR: a `CString`'s buffer belongs to the binding, not the pointer — bind it
> to a `let` whose scope covers every foreign call, and hand writable `Vec<u8>`
> memory (never a `CString`) to C functions that modify their input.

## Use when / avoid when

Use when:

- You call a C function taking `const char *` from Rust: build the `CString` on
  a `let` binding that stays alive until the last foreign use of the pointer, so
  its destructor runs after the call, not before it.
- The C side only reads (the API says `const`): a borrowed pointer from
  `as_ptr()` is enough — ownership should not transfer to the callee unless the
  API requires it.
- The C function may write into the buffer: pass a `Vec<u8>` you sized up front;
  a `CString`'s bytes carry an invariant Rust trusts — NUL-terminated and never
  modified — and C mutation voids it (round-tripping a modified `CString` is
  UB), so read the mutated bytes out once and own the result.

Avoid when:

- C hands *you* the string: that is the accepting direction — convert once with
  `CStr::from_ptr` ([accept-ffi-strings-as-borrowed-cstr](accept-ffi-strings-as-borrowed-cstr.md)).
- The API documents that the callee takes ownership of the string: then leak
  deliberately with `into_raw` and use the free function the API names; the
  ordinary borrowed shape would double-free.

## Idiomatic

```rust
use std::ffi::{CString, c_char, c_int};

unsafe extern "C" {
    unsafe fn strlen(s: *const c_char) -> usize;
    unsafe fn puts(s: *const c_char) -> c_int;
    unsafe fn getcwd(buf: *mut c_char, size: usize) -> *mut c_char;
}

/// Rust to C, read-only: the binding owns the buffer and outlives every use
/// of the pointer, so the destructor runs after the last foreign read.
fn report_error(err: &str) -> usize {
    let c_err = CString::new(err).expect("messages contain no interior NUL");
    // SAFETY: `c_err` is a live, NUL-terminated C string, and `const char *`
    // documents read-only access, so nothing mutates the buffer.
    let len = unsafe { strlen(c_err.as_ptr()) };
    // SAFETY: same promise, and `c_err` is still alive here.
    unsafe { puts(c_err.as_ptr()) };
    len
    // The lifetime of `c_err` continues until here.
}

/// C may write: hand it a `Vec<u8>` buffer, never a `CString`'s bytes.
fn read_cwd() -> String {
    let mut buffer: Vec<u8> = vec![0u8; 1024];
    // SAFETY: `getcwd` writes at most `size` bytes into the buffer and
    // NUL-terminates on success, which is exactly what `buffer` is.
    let ok = unsafe { getcwd(buffer.as_mut_ptr().cast::<c_char>(), buffer.len()) };
    assert!(!ok.is_null());
    // The buffer was mutated by C: read the bytes out once and own the
    // result, rather than treating the mutated memory as a `CString` again.
    let end = buffer.iter().position(|&b| b == 0).expect("NUL terminator");
    String::from_utf8(buffer[..end].to_vec()).expect("cwd is UTF-8")
}

fn main() {
    assert_eq!(report_error("disk full"), 9);
    let cwd = read_cwd();
    assert!(!cwd.is_empty());
    println!("read the cwd back through a writable Vec buffer");
}
```

## Non-idiomatic

```rust
use std::ffi::{CString, c_char};
use std::ptr;

static mut STORED_MSG: *const c_char = ptr::null();

/// A C-style "remember this message" API: it keeps the pointer, exactly the
/// shape that makes the temporary-`CString` mistake dangerous.
unsafe fn store_error(msg: *const c_char) {
    STORED_MSG = msg;
}

fn report_error(err: &str) {
    unsafe {
        // The `CString` is a temporary: it dies at the end of this
        // statement, so `STORED_MSG` dangles the moment the call returns.
        store_error(CString::new(err).unwrap().as_ptr());
    }
}

fn main() {
    report_error("disk full");
    // Deliberately no assertion here: reading `STORED_MSG` back would be a
    // use-after-free — it would often print the right text, and that is the
    // trap, not a guarantee.
    println!("compiled; the dangling store above is legal Rust");
}
```

Worse — and this is the source chapter's "common mistake, so common it's in the
documentation": the pointer is created inside the call, from a temporary no
`let` binds. Creating the pointer does *not* extend the `CString`'s lifetime the
way creating a reference would. The call itself is fine (the temporary lives to
the end of the statement), which is why the code looks harmless and usually is:
with a callee that only reads, nothing goes wrong. But `store_error` keeps the
pointer, and every later read of `STORED_MSG` is a use-after-free — undefined
behaviour by luck, not a guaranteed failure: it may print the right message for
months, then read recycled heap. The current compiler *does* catch the variant
that binds the pointer to a variable (`let p = CString::new(..)?.as_ptr();`
warns `dangling_pointers_from_temporaries`, "bind the `CString` to a variable
such that it outlives the pointer"), yet the statement-temporary shape above
passes `-D warnings` silently. One `let` binding is the whole fix. Related rule,
same memory: mutating a buffer through C while Rust still treats it as a
`CString` is why the idiomatic side hands `Vec<u8>` to writers
([no-raw-pointer-caching](no-raw-pointer-caching.md) is the same keep-the-owner discipline inside safe
Rust; the chapter's own note that a zeroed `vec![0u8; n]` compiles to a
`zmalloc` call — as fast as the OS returning zeroed memory — removes the usual
excuse for skimping on the buffer).

## Related

- [accept-ffi-strings-as-borrowed-cstr](accept-ffi-strings-as-borrowed-cstr.md) — the other direction: C→Rust strings
  become a borrowed `&CStr`, converted in one unsafe line
- [no-raw-pointer-caching](no-raw-pointer-caching.md) — a pointer outliving its owner is the same failure
  class the borrow checker sees inside safe code
- [document-unsafe-preconditions](document-unsafe-preconditions.md) — the `// SAFETY:` comments above record the
  read-only promise that makes the borrowed pointer sound
- [contain-unsafe-in-minimal-module](contain-unsafe-in-minimal-module.md) — the chapter parks these `extern` calls
  in a dedicated unsafe module
- [release-resources-in-drop](release-resources-in-drop.md) — the binding's destructor at end of scope is
  precisely what the dangling pattern outruns

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/idioms/ffi/passing-strings.md: the four principles (maximize
  the owned string's lifetime; minimize `unsafe`; use `Vec` instead of `CString`
  when C can modify the data; ownership should not transfer to the callee unless
  the API requires it); `report_error_to_ffi` binding the `CString` with "the
  lifetime of `c_err` continues until here"; the "common mistake" example
  calling `seterr(CString::new(..)?.as_ptr())` and its dangling-pointer
  explanation; the "round-tripping a `CString` after modification is UB" caveat;
  the zeroed-`Vec` `zmalloc` optimization note
