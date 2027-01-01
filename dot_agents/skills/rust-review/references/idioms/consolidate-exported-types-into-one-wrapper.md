<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/consolidate-exported-types-into-one-wrapper.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Fold related exported types into one opaque wrapper to erase cross-type lifetime risk

> TL;DR: when an exported object grows satellite types (iterators, cursors), do
> not export them as their own handles — fold their state into the one wrapper
> handle (a resettable cursor, not a live borrowed iterator), keep the Rust side
> clean, and let the exported `first`/`next` functions copy data out.

## Use when / avoid when

Use when:

- You export a collection-like object and the natural Rust API would add a
  second borrowed type (an iterator over the collection): wrap the iterator
  *into* the collection — `first_key`/`next_key` acting on the one handle — so
  all lifetimes are bound together and cross-type unsafety is impossible.
- The wrapped iteration can be made ephemeral per call (an index into something
  re-walkable, i.e. an efficiently re-`nth`-able source): then the wrapper is a
  plain counter plus the collection, and it contains no unsafe code at all.
- Callers in the foreign language would otherwise have to learn an ordering rule
  between handles ("destroy the iterator before the collection"): consolidation
  deletes the rule instead of documenting it.

Avoid when:

- The native semantics genuinely need several simultaneous, independent
  iterators — a cursor folded into the object is one-at-a-time, and every call
  mutates it; that is the expressiveness price the pattern accepts, so if the
  foreign API contract demands concurrent iteration, redesign rather than fake
  it.
- Re-walking the source per step is too slow (an iterator that cannot `nth()`
  efficiently): then add special logic inside the object for the foreign access
  pattern, rather than smuggling a live borrowed iterator across the boundary.
- The consumer is Rust: give it the real `Iterator`
  ([implement-std-iterator-trait](implement-std-iterator-trait.md)); the consolidated wrapper exists only
  because raw pointers forget lifetimes.

## Idiomatic

```rust
use std::collections::BTreeSet;

/// The single exported type: the set and its cursor share one allocation,
/// one lifetime, one destroy function.
pub struct MySetWrapper {
    set: BTreeSet<Vec<u8>>,
    iter_next: usize,
}

impl MySetWrapper {
    fn first_key(&mut self) -> Option<&Vec<u8>> {
        self.iter_next = 0;
        self.next_key()
    }

    fn next_key(&mut self) -> Option<&Vec<u8>> {
        if let Some(key) = self.set.iter().nth(self.iter_next) {
            self.iter_next += 1;
            Some(key)
        } else {
            None
        }
    }
}

#[unsafe(no_mangle)]pub extern "C" fn myset_new() -> *mut MySetWrapper {
    Box::into_raw(Box::new(MySetWrapper { set: BTreeSet::new(), iter_next: 0 }))
}

/// # Safety
/// `set` must come from `myset_new` and not be freed yet; `key` must be
/// `key_len` readable bytes valid for this call.
#[unsafe(no_mangle)]pub unsafe extern "C" fn myset_add(set: *mut MySetWrapper, key: *const u8, key_len: usize) -> i32 {
    let set = unsafe { &mut *set };
    let key = unsafe { std::slice::from_raw_parts(key, key_len) }.to_vec();
    set.set.insert(key);
    0
}

fn copy_key(key: Option<&Vec<u8>>, buf: *mut u8, cap: usize) -> i32 {
    match key {
        None => -1,
        Some(key) if key.len() > cap => -2,
        Some(key) => {
            // SAFETY: the exported entry points guarantee `buf` covers `cap`
            // writable bytes, and `cap >= key.len()` here.
            unsafe { std::ptr::copy_nonoverlapping(key.as_ptr(), buf, key.len()) };
            key.len() as i32
        }
    }
}

/// Restart iteration: returns the bytes copied into `buf`, -1 for an empty
/// set, -2 when `buf` is too small. There is no second handle to outlive
/// anything, and the borrowed key is copied out instead of leaking a
/// Rust-side reference across the boundary.
///
/// # Safety
/// `set` must come from `myset_new`; `buf` must have `cap` writable bytes.
#[unsafe(no_mangle)]pub unsafe extern "C" fn myset_first_key(set: *mut MySetWrapper, buf: *mut u8, cap: usize) -> i32 {
    let set = unsafe { &mut *set };
    copy_key(set.first_key(), buf, cap)
}

/// Advance the cursor: same codes as `myset_first_key`; calling it at the
/// end does nothing, per the wrapped-iterator contract.
///
/// # Safety
/// `set` must come from `myset_new`; `buf` must have `cap` writable bytes.
#[unsafe(no_mangle)]pub unsafe extern "C" fn myset_next_key(set: *mut MySetWrapper, buf: *mut u8, cap: usize) -> i32 {
    let set = unsafe { &mut *set };
    copy_key(set.next_key(), buf, cap)
}

/// # Safety
/// `set` must be the pointer from `myset_new`, used no more after this.
#[unsafe(no_mangle)]pub unsafe extern "C" fn myset_free(set: *mut MySetWrapper) {
    drop(unsafe { Box::from_raw(set) });
}

fn main() {
    let set = myset_new();
    let items: [&[u8]; 3] = [b"alpha", b"beta", b"gamma"];
    for key in items {
        assert_eq!(unsafe { myset_add(set, key.as_ptr(), key.len()) }, 0);
    }
    let mut keys = Vec::new();
    let mut buf = [0u8; 16];
    let n = unsafe { myset_first_key(set, buf.as_mut_ptr(), buf.len()) };
    assert!(n >= 0);
    keys.push(String::from_utf8(buf[..n as usize].to_vec()).unwrap());
    loop {
        let n = unsafe { myset_next_key(set, buf.as_mut_ptr(), buf.len()) };
        if n < 0 {
            break;
        }
        keys.push(String::from_utf8(buf[..n as usize].to_vec()).unwrap());
    }
    assert_eq!(keys, ["alpha", "beta", "gamma"]);
    // Iterating past the end is a no-op that reports "done", not UB.
    assert_eq!(unsafe { myset_next_key(set, buf.as_mut_ptr(), buf.len()) }, -1);
    unsafe { myset_free(set) };
    println!("one handle, ephemeral cursor: iteration cannot outlive the set");
}
```

## Non-idiomatic

```rust
use std::collections::BTreeSet;
use std::ptr::NonNull;

/// A bounded iterator over the set's keys, borrowing the set — the shape
/// fine inside Rust and impossible to export honestly. Its fields are read
/// only by the exported `next` path, which this demo deliberately never
/// runs: reading them after the aliasing `store` below is the undefined
/// behaviour, so they stay write-only here.
#[allow(dead_code)]
struct KeysIter<'a> {
    owner: &'a BTreeSet<Vec<u8>>,
    next: usize,
}

/// One handle, but with a live iterator smuggled inside: the lifetime
/// erased to `'static`, hidden behind a raw pointer — the chapter's
/// `Option<NonNull<KeysIter<'static>>>` field, "created from a transmuted
/// Box<KeysIter + 'self>".
pub struct MySetWrapper {
    set: BTreeSet<Vec<u8>>,
    iterator: Option<NonNull<KeysIter<'static>>>,
}

impl MySetWrapper {
    fn begin(&mut self) {
        // SAFETY: widening the borrow to `'static` so the iterator fits in
        // the very struct it borrows from. Pointer plus transmute plus a
        // leaked box: ugly already, and unsafety is only beginning.
        let owner: &'static BTreeSet<Vec<u8>> = unsafe { &*std::ptr::addr_of!(self.set) };
        let iter = Box::new(KeysIter { owner, next: 0 });
        self.iterator = Some(NonNull::from(Box::leak(iter)));
    }

    /// Any other exported operation can run during iteration — the API does
    /// not forbid it, and some C-style libraries expect it. With a live
    /// iterator inside, this `&mut` to `self.set` breaks Rust's aliasing
    /// rule, which demands the mutable reference have exclusive access.
    fn store(&mut self, key: Vec<u8>) {
        if self.iterator.is_some() {
            // To fix it *here* the wrapper would have to drop the
            // iterator's shared reference and rebuild it afterwards —
            // "in most cases, still less efficient than the C version".
        }
        self.set.insert(key);
    }

    fn end(&mut self) {
        if let Some(iter) = self.iterator.take() {
            drop(unsafe { Box::from_raw(iter.as_ptr()) });
        }
    }
}

fn main() {
    let mut wrapper = MySetWrapper { set: BTreeSet::new(), iterator: None };
    wrapper.set.insert(b"alpha".to_vec());
    wrapper.begin();
    // Iterating and storing at once: aliasing violation, undefined
    // behaviour. The compiler cannot see it — the iterator's borrow was
    // erased — so this compiles warning-free and runs "fine" today.
    wrapper.store(b"beta".to_vec());
    wrapper.end();
    println!("legal, compiles, and hides UB the borrowed-iterator API would have made a type error");
}
```

Worse, in two ways. First, storing a live iterator inside its own borrow source
requires erasing its lifetime — "`transmute` being used to extend a lifetime,
and a pointer to hide it, it's ugly already" — and the erasure is exactly the
information the exported API then cannot honor. Second, and this is the pitfall
the chapter stresses: *any other operation can cause Rust undefined behaviour
while that iterator exists*. A `myset_store` taking `&mut` to the collection
while the wrapper still holds the iterator's shared reference violates the
exclusivity rule of mutable references — and the iterator does not have to be
*read during* the store for this to matter: the compiler is allowed to assume
exclusivity, and may reorder or spill such that the iterator's later
observations are inconsistent, "any time after the mutable reference is
created". C gets away with the same shape because it "cheats": it ignores
aliasing for its pointers, and pays for it with manuals full of "not thread
safe" caveats. Rust's price is the opposite: keep the aliasing rules, and
restructure the *exported shape* instead — the idiomatic rendering's
`iter_next: usize` is not a smuggled iterator but plain data recomputed per
call, so the wrapper "is simple and contains no `unsafe` code" on the iteration
path, and no exported operation can alias anything
([no-self-referential-structs](no-self-referential-structs.md) is why the honest version of this struct cannot
even compile in safe Rust; [export-opaque-pointer-apis](export-opaque-pointer-apis.md) is the design this
consolidation serves).

## Related

- [export-opaque-pointer-apis](export-opaque-pointer-apis.md) — the object-based design this pattern is the
  iterator-proofing for; POSIX DBM's `firstkey`/`nextkey` are its own
  consolidation
- [no-self-referential-structs](no-self-referential-structs.md) — the safe-Rust reason a live borrowed
  iterator cannot simply be stored beside its owner
- [implement-std-iterator-trait](implement-std-iterator-trait.md) — the native API that is clean inside Rust
  and unexportable as-is
- [no-raw-pointer-caching](no-raw-pointer-caching.md) — the erased `NonNull` iterator is a cached raw
  pointer whose invariants the type system can no longer police
- [prefer-iterator-adapters-over-loops](prefer-iterator-adapters-over-loops.md) — what the foreign caller writes
  instead: a `first`/`next` loop over one handle

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/patterns/ffi/wrappers.md: the "consolidated wrapper" as the
  lowest-risk API (all interactions folded into one wrapper type, Rust API kept
  clean); the wrapped-iterator contract (`first_key` initializes, `next_key`
  advances, `next_key` at the end does nothing, the iterator is "wrapped into"
  the collection); the ephemeral `MySetWrapper { myset, iter_next: usize }`
  rendering that "contains no `unsafe` code" when `nth()` is efficient; the
  failed wrapper attempt with `iterator: Option<NonNull<KeysIter<'static>>>`
  "created from a transmuted `Box<KeysIter + 'self>`"; the `myset_store`
  aliasing-UB illustration and the footnote that exclusivity violations bite
  "any time after the mutable reference is created"; the fix of clearing and
  reconstructing references, and why C only wins by ignoring aliasing rules
