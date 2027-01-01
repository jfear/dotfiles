<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/export-opaque-pointer-apis.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Export encapsulated state as a Rust-owned opaque pointer; keep transactional data transparent

> TL;DR: at a Rust→C boundary split types in two: stateful "encapsulated" types
> live behind a `*mut Handle` that only Rust allocates and frees
> (`open`/`close`), while plain "transactional" data crosses as transparent,
> caller-owned `#[repr(C)]` values — and all behavior is functions acting on the
> handle.

## Use when / avoid when

Use when:

- You export a stateful library API: give it the POSIX/DBM shape — the
  encapsulated type is *owned* by Rust (the user cannot even know its size),
  *managed* by the user through `open`/`close`, and *opaque* (a bare pointer);
  every other function takes the handle as its first argument.
- Values shuttle in and out as unstructured data (bytes plus a count): make them
  *transparent* `#[repr(C)]` structs (Rust structs with C's field layout) the
  *user* owns — the C equivalent of a slice — and transfer ownership of
  everything transparent rather than hiding it behind library-only access.
- You want the user's memory-safety obligations short and checkable by reading
  the docs: roughly "never invent a handle; never use one after `close`" — a
  clean safe/unsafe boundary with minimal `unsafe` on the Rust side.

Avoid when:

- One exported type would have to borrow another with a lifetime — the
  iterator-over-a-collection shape: fold it into the handle instead
  ([consolidate-exported-types-into-one-wrapper](consolidate-exported-types-into-one-wrapper.md)), because a second handle
  silently deletes the lifetime link.
- The consumer is Rust: keep the normal Rust API; opaque pointers discard
  exactly the type-system guarantees the caller would have kept for free.
- The caller only reads: a mutable handle everywhere invites aliasing mistakes —
  take `*const Handle` where the operation cannot mutate.

## Idiomatic

```rust
use std::collections::BTreeMap;

/// Transactional type: transparent (`#[repr(C)]`) and owned by the caller.
#[derive(Clone, Copy)]
#[repr(C)]
pub struct Datum {
    dptr: *const u8,
    dsize: usize,
}

/// Encapsulated type: state of unknown size, owned by Rust, visible to C
/// only as an opaque pointer.
pub struct MyDb {
    entries: BTreeMap<Vec<u8>, Vec<u8>>,
}

/// Open: Rust allocates; the user receives a pointer and never a layout.
#[unsafe(no_mangle)]pub extern "C" fn mydb_open() -> *mut MyDb {
    Box::into_raw(Box::new(MyDb { entries: BTreeMap::new() }))
}

/// # Safety
/// `db` must come from `mydb_open` and not be closed yet; each `dptr` must
/// be `dsize` readable bytes, valid for this call.
#[unsafe(no_mangle)]pub unsafe extern "C" fn mydb_store(db: *mut MyDb, key: Datum, value: Datum) -> i32 {
    let db = unsafe { &mut *db };
    let key = unsafe { std::slice::from_raw_parts(key.dptr, key.dsize) }.to_vec();
    let value = unsafe { std::slice::from_raw_parts(value.dptr, value.dsize) }.to_vec();
    db.entries.insert(key, value);
    0
}

/// Fetch copies into a caller-owned buffer: bytes written, -1 not found,
/// -2 buffer too small.
///
/// # Safety
/// `db` must come from `mydb_open` and not be closed yet; `key` as above;
/// `buf` must have `cap` writable bytes.
#[unsafe(no_mangle)]pub unsafe extern "C" fn mydb_fetch(
    db: *const MyDb,
    key: Datum,
    buf: *mut u8,
    cap: usize,
) -> i32 {
    let db = unsafe { &*db };
    let key = unsafe { std::slice::from_raw_parts(key.dptr, key.dsize) };
    match db.entries.get(key) {
        Some(value) if value.len() <= cap => {
            unsafe { std::ptr::copy_nonoverlapping(value.as_ptr(), buf, value.len()) };
            value.len() as i32
        }
        Some(_) => -2,
        None => -1,
    }
}

/// Close: ownership returns to Rust and the allocation dies here.
///
/// # Safety
/// `db` must be the pointer from `mydb_open`, used no more after this.
#[unsafe(no_mangle)]pub unsafe extern "C" fn mydb_close(db: *mut MyDb) {
    drop(unsafe { Box::from_raw(db) });
}

fn main() {
    // The C user's whole life cycle, modelled in Rust: create, use, destroy.
    let key = b"answer";
    let value = b"42";
    let db = mydb_open();
    let key_datum = Datum { dptr: key.as_ptr(), dsize: key.len() };
    let value_datum = Datum { dptr: value.as_ptr(), dsize: value.len() };
    assert_eq!(unsafe { mydb_store(db, key_datum, value_datum) }, 0);
    let mut buf = [0u8; 16];
    let n = unsafe { mydb_fetch(db, key_datum, buf.as_mut_ptr(), buf.len()) };
    assert_eq!(&buf[..n as usize], b"42");
    let mut small = [0u8; 1];
    assert_eq!(unsafe { mydb_fetch(db, key_datum, small.as_mut_ptr(), small.len()) }, -2);
    let missing = Datum { dptr: b"nope".as_ptr(), dsize: 4 };
    assert_eq!(unsafe { mydb_fetch(db, missing, buf.as_mut_ptr(), buf.len()) }, -1);
    unsafe { mydb_close(db) };
    println!("opaque handle: open -> store -> fetch -> close");
}
```

## Non-idiomatic

```rust
use std::collections::BTreeSet;

/// Transactional type, as in the idiomatic rendering.
#[repr(C)]
pub struct Datum {
    dptr: *const u8,
    dsize: usize,
}

/// Encapsulated state, still private and Rust-owned.
pub struct MyDb {
    keys: BTreeSet<Vec<u8>>,
}

/// The "clean, idiomatic, and safe" Rust-side iterator — with an FFI
/// translation that erases the lifetime linking it to its owner.
pub struct MyDbIter<'a> {
    owner: &'a BTreeSet<Vec<u8>>,
    next: usize,
}

#[unsafe(no_mangle)]pub extern "C" fn mydb_open() -> *mut MyDb {
    Box::into_raw(Box::new(MyDb { keys: BTreeSet::new() }))
}

/// # Safety
/// `db` must be a live pointer from `mydb_open`.
#[unsafe(no_mangle)]pub unsafe extern "C" fn mydb_add(db: *mut MyDb, key: Datum) -> i32 {
    let db = unsafe { &mut *db };
    let key = unsafe { std::slice::from_raw_parts(key.dptr, key.dsize) }.to_vec();
    db.keys.insert(key);
    0
}

/// # Safety
/// `db` must stay live for as long as the returned iterator is used — a rule
/// this signature cannot state, because the borrow becomes `'static` here.
#[unsafe(no_mangle)]pub unsafe extern "C" fn mydb_iter_new(db: *const MyDb) -> *mut MyDbIter<'static> {
    // SAFETY: widening the borrow to `'static` is the deliberate damage:
    // from this line on, nothing in the API remembers the iterator had an
    // owner.
    let owner: &'static BTreeSet<Vec<u8>> = unsafe { &(*db).keys };
    Box::into_raw(Box::new(MyDbIter { owner, next: 0 }))
}

/// # Safety
/// `iter` must come from `mydb_iter_new` and still be live; `key_out` must
/// be writable for this call.
#[unsafe(no_mangle)]pub unsafe extern "C" fn mydb_iter_next(iter: *mut MyDbIter<'static>, key_out: *mut Datum) -> i32 {
    let iter = unsafe { &mut *iter };
    match iter.owner.iter().nth(iter.next) {
        Some(key) => {
            iter.next += 1;
            unsafe {
                *key_out = Datum { dptr: key.as_ptr(), dsize: key.len() };
            }
            1
        }
        None => 0,
    }
}

/// # Safety
/// `iter` from `mydb_iter_new`, used no more.
#[unsafe(no_mangle)]pub unsafe extern "C" fn mydb_iter_del(iter: *mut MyDbIter<'static>) {
    drop(unsafe { Box::from_raw(iter) });
}

/// # Safety
/// `db` from `mydb_open`, used no more after this.
#[unsafe(no_mangle)]pub unsafe extern "C" fn mydb_close(db: *mut MyDb) {
    drop(unsafe { Box::from_raw(db) });
}

fn main() {
    let db = mydb_open();
    let key = Datum { dptr: b"alpha".as_ptr(), dsize: 5 };
    assert_eq!(unsafe { mydb_add(db, key) }, 0);
    let iter = unsafe { mydb_iter_new(db) };
    unsafe { mydb_close(db) };
    // A C user who now calls `mydb_iter_next` reads the freed set. Not
    // executed here on purpose: undefined behaviour is usually silent,
    // occasionally a segfault, and never a reliable assertion.
    unsafe { mydb_iter_del(iter) };
    println!("two handles, two destroy calls, one unenforceable ordering rule");
}
```

Worse: the translation of a perfectly good Rust iterator — `DbmKeysIter<'it>`
borrowing its `Dbm` — into `iter_new`/`iter_next`/`iter_del` handles "loses a
key piece of information: the lifetime of the iterator must not exceed the
lifetime of the object that owns it." Once both sides of that borrow are raw
pointers, the user manages the lifetime, and the source chapter's worked C
failure shows how naturally it breaks: in a loop like
`while ((l = dbm_iter_next(owner, &key)) >= 0)`, hitting the end-of-iteration
marker closes the database *inside* the loop body, and the very next loop
condition calls `next` on the closed object. The worst part: "if the Rust
implementation was careful, this code will work most of the time" — an internal
check usually turns the use-after-close into a clean `-1`, and only occasionally
does it segfault or corrupt the heap. Rust cannot prevent any of it from its
side: it put the objects on its heap, handed out pointers, and gave up control
of their lifetimes. The idiomatic shape keeps the user's obligations to a
readable list (no invented handles, no use after `close`, every `Datum` pointer
valid for its advertised length) and, by refusing a second handle type, removes
the whole class of cross-type lifetime bugs — failures that would otherwise
"exacerbate undefined behaviour" from a segfault into heap corruption
([consolidate-exported-types-into-one-wrapper](consolidate-exported-types-into-one-wrapper.md) is the fix for exactly this
iterator case; [map-rust-errors-to-ffi-int-codes](map-rust-errors-to-ffi-int-codes.md) covers how these functions
should report the failures they can report).

## Related

- [consolidate-exported-types-into-one-wrapper](consolidate-exported-types-into-one-wrapper.md) — the companion pattern: fold
  borrower-and-borrowed handles into the one opaque object
- [accept-ffi-strings-as-borrowed-cstr](accept-ffi-strings-as-borrowed-cstr.md) — the transparent treatment of C
  strings on the accepting side of the same boundary
- [keep-cstring-alive-across-ffi-call](keep-cstring-alive-across-ffi-call.md) — passing strings *into* C while the
  binding outlives the call
- [map-rust-errors-to-ffi-int-codes](map-rust-errors-to-ffi-int-codes.md) — how exported functions report failures,
  with integer codes and a description accessor
- [document-unsafe-preconditions](document-unsafe-preconditions.md) — the `# Safety` sections are the
  user-facing contract this design depends on
- [release-resources-in-drop](release-resources-in-drop.md) — `close` returning the box to Rust is where the
  handle's resources actually die

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/patterns/ffi/export.md: the four design principles
  (encapsulated types owned by Rust, managed by the user, and opaque;
  transactional types owned by the user and transparent; behavior as functions
  on the encapsulated type; behavior grouped by provenance/lifetime); the POSIX
  DBM example (`struct DBM` opaque via `dbm_open`, `datum` as the C equivalent
  of a slice); the three memory-safety obligations this minimizes the user to;
  the `DbmKeysIter<'it>`-to-handles "bad idea" API and the buggy
  `count_key_sizes` C loop (close inside the loop, `next` on the closed object,
  "will work most of the time"); the POSIX mitigation of consolidating the
  iterator with its parent (`dbm_firstkey`/`dbm_nextkey`)
