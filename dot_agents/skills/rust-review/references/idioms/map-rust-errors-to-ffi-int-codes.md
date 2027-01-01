<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/map-rust-errors-to-ffi-int-codes.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Map Rust error enums to C integer codes, with a description accessor at the boundary

> TL;DR: at an FFI (foreign-function interface) boundary, errors are return
> codes: project the Rust error enum to a `c_int` with `impl From`, stash the
> rich payload behind an accessor the foreign caller can query, and never let a
> `Result` — or a panic — be the interface.

## Use when / avoid when

Use when:

- An exported function's Rust side returns `Result` with a domain error enum:
  the flat projection crosses as integers (`impl From<DbError> for c_int`, or a
  fieldless enum with explicit discriminants — each variant pinned to its
  numeric code), so the caller can branch per variant — retry on I/O, give up on
  corruption.
- The enum is structured (variants carry payloads): the code alone erases the
  detail, so pair every non-zero return with a description accessor — the source
  chapter mallocs a copy for the caller to own; a thread-local borrowed string
  (SDL-`GetError` style, valid until the next failure on that thread) spares the
  caller a `free` contract.
- The error is a plain-fields struct: the chapter's third tier makes it
  *transparent* — a `#[repr(C)]` (C-layout) mirror plus `From` — so C reads the
  fields directly instead of through an accessor.

Avoid when:

- The caller is Rust: keep `Result` and `?`; integers are a downgrade no Rust
  consumer should pay ([error-result-at-root](error-result-at-root.md), [domain-error-enum-per-crate](domain-error-enum-per-crate.md)
  own the Rust side of this).
- The code would be the only signal *and* the variant matters: a lone sentinel
  (`-1`, `NULL`) cannot distinguish retryable from fatal — that is the mistake
  this mapping exists to prevent.
- Tempted to `unwrap()` inside an exported function: a panic through an
  `extern "C"` frame is not an error channel (it aborts the process; before Rust
  1.81 it was UB), so the boundary must convert, never propagate violently
  ([panic-only-unrecoverable](panic-only-unrecoverable.md)).

## Idiomatic

```rust
use std::cell::RefCell;
use std::ffi::{CStr, CString, c_char, c_int};
use std::fs::File;
use std::ptr;

/// The Rust-side error: rich variants with payloads, as everywhere else in
/// the crate.
#[derive(Debug)]
enum DbError {
    ReadOnly,
    Io(std::io::Error),
}

/// Flat projection: the variant's identity as a C integer code.
impl From<DbError> for c_int {
    fn from(err: DbError) -> c_int {
        match err {
            DbError::ReadOnly => 1,
            DbError::Io(_) => 2,
        }
    }
}

fn describe(err: &DbError) -> String {
    match err {
        DbError::ReadOnly => String::from("cannot write: the database is read-only"),
        DbError::Io(err) => format!("I/O error: {err}"),
    }
}

thread_local! {
    /// Detail text for the last non-zero code on this thread; borrowed by
    /// the caller until the next failure (the std-only version of the
    /// chapter's malloc-a-copy accessor).
    static LAST_ERROR: RefCell<Option<CString>> = const { RefCell::new(None) };
}

/// Record the detail text, hand back the code for the C boundary.
fn stash(err: DbError) -> c_int {
    let message = CString::new(describe(&err)).expect("descriptions contain no NUL");
    let code = c_int::from(err);
    LAST_ERROR.with(|slot| *slot.borrow_mut() = Some(message));
    code
}

/// Open the database file. 0 = ok; on failure, the code plus
/// `db_error_description()` carry what happened.
///
/// # Safety
/// `path` must be a valid, NUL-terminated C string for this call.
#[unsafe(no_mangle)]pub unsafe extern "C" fn db_open(path: *const c_char) -> c_int {
    // SAFETY: caller promises a valid NUL-terminated path.
    let path = unsafe { CStr::from_ptr(path) };
    match File::open(path.to_string_lossy().into_owned()) {
        Ok(_) => 0,
        Err(err) => stash(DbError::Io(err)),
    }
}

/// Write to the database, which is read-only in this demo.
#[unsafe(no_mangle)]pub extern "C" fn db_write() -> c_int {
    stash(DbError::ReadOnly)
}

/// Detail text for the last failure on this thread, NULL if none. Borrowed:
/// valid until the next failure on the same thread.
#[unsafe(no_mangle)]pub extern "C" fn db_error_description() -> *const c_char {
    LAST_ERROR.with(|slot| match slot.borrow().as_ref() {
        Some(message) => message.as_ptr(),
        None => ptr::null(),
    })
}

unsafe extern "C" {
    unsafe fn puts(s: *const c_char) -> c_int;
}

fn main() {
    // The C caller's sequence: call, branch on the code, ask for detail.
    assert!(db_error_description().is_null());

    let exe = CString::new(
        std::env::current_exe()
            .expect("exe path exists")
            .to_string_lossy()
            .into_owned(),
    )
    .unwrap();
    assert_eq!(unsafe { db_open(exe.as_ptr()) }, 0);

    let missing = c"/nonexistent/rust-idioms-db";
    assert_eq!(unsafe { db_open(missing.as_ptr()) }, 2);
    // SAFETY: the failure just stored a valid C string for this thread.
    let detail = unsafe { CStr::from_ptr(db_error_description()) };
    assert!(detail.to_string_lossy().starts_with("I/O error:"));

    assert_eq!(db_write(), 1);
    // Re-fetch, not reuse: `db_write` replaced the thread's text, so the
    // earlier `detail` pointer would now dangle — the borrow rule is real.
    // SAFETY: `db_write` just stored a fresh valid C string for this thread.
    let detail = unsafe { CStr::from_ptr(db_error_description()) };
    // SAFETY: `puts` only reads; it also proves the accessor's pointer is a
    // real C string the foreign side can print.
    assert!(unsafe { puts(detail.as_ptr()) } >= 0);
    println!("codes to branch on, a text accessor to log");
}
```

## Non-idiomatic

```rust
use std::ffi::{CStr, CString, c_char};
use std::fs::File;

fn open_database(path: &str) -> Result<File, std::io::Error> {
    File::open(path)
}

/// The boundary without a mapping: success is a bare `true`, and the first
/// failure simply unwinds into the caller's process.
///
/// # Safety
/// `path` must be a valid, NUL-terminated C string for this call.
#[unsafe(no_mangle)]pub unsafe extern "C" fn db_open(path: *const c_char) -> bool {
    // SAFETY: caller promises a valid NUL-terminated path.
    let path = unsafe { CStr::from_ptr(path) };
    // Panics on failure. Unwinding out of an `extern "C"` frame aborts the
    // process (undefined behaviour before Rust 1.81): the C caller has no
    // way to catch this.
    let file = open_database(&path.to_string_lossy()).unwrap();
    drop(file);
    true
}

fn main() {
    let exe = CString::new(
        std::env::current_exe()
            .expect("exe path exists")
            .to_string_lossy()
            .into_owned(),
    )
    .unwrap();
    // Only the success path is exercised: with this API shape there is no
    // failure path for a caller to take anyway.
    assert!(unsafe { db_open(exe.as_ptr()) });
}
```

Worse in two independent ways. On the success-adjacent path, `bool` erases the
error taxonomy: a retryable I/O hiccup and a permanently read-only database both
arrive as whatever single value the boundary hands back, so the caller cannot
branch — the "clear error codes" this pattern provides are the foreign
language's only `match`. And on the failure path there is no return at all:
`unwrap()` inside an exported function panics *through* the `extern "C"` frame,
which aborts the whole process (before Rust 1.81 that unwinding was itself UB) —
a C caller compiling against this header has no `catch`, only a corpse. The
idiomatic version inverts both: every outcome is a value, codes 0/1/2 are
branchable, and the payload that the enum carried survives as text behind
`db_error_description()` — the chapter's structured enum tier, "an integer code
with a string error message for detail". Fair cost, per the chapter: it is "a
lot of typing", and some error shapes refuse conversion to C entirely — which is
when its third tier (a `#[repr(C)]` transparent mirror struct with `From`) beats
either accessor.

## Related

- [export-opaque-pointer-apis](export-opaque-pointer-apis.md) — the object-based API this note's codes flow
  out of; its functions report failures exactly this way
- [keep-cstring-alive-across-ffi-call](keep-cstring-alive-across-ffi-call.md) — applies when a description is built
  fresh per call: the owner must outlive the pointer handed out
- [accept-ffi-strings-as-borrowed-cstr](accept-ffi-strings-as-borrowed-cstr.md) — the path argument of `db_open`
  converted in one minimal unsafe block
- [panic-only-unrecoverable](panic-only-unrecoverable.md) — why `unwrap()` at the boundary is not an error
  channel
- [domain-error-enum-per-crate](domain-error-enum-per-crate.md) — the rich Rust-side enum that gets projected
  to codes here
- [avoid-stringly-typed-errors](avoid-stringly-typed-errors.md) — the inside-Rust rule whose exception the C
  boundary genuinely is: codes plus text, chosen deliberately

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/idioms/ffi/errors.md: the three-tier exposure scheme (flat
  enums "converted to integers and returned as codes"; structured enums
  "converted to an integer code with a string error message for detail"; custom
  error types made "transparent" with `#[repr(C)]`);
  `impl From<DatabaseError> for libc::c_int` for both enum flavors; the
  `db_error_description` accessor formatting each variant and `malloc`-ing a
  NUL-terminated copy; the `ParseError`/`parse_error` mirror-struct conversion;
  the stated advantages (foreign access to error information without
  compromising the Rust API) and disadvantages ("a lot of typing", some types do
  not convert easily)
