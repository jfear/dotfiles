<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/keep-published-types-send-sync.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Keep published types `Send` + `Sync`; assert raw-pointer wrappers, bound shared-dispatch traits

> TL;DR: `Send` and `Sync` (safe to move / share across threads) are part of
> your public API: give traits meant for shared dispatch the `Send + Sync`
> supertrait bounds (every implementor must meet them), and pin a raw-pointer
> wrapper's status with a `fn assert_send_sync<T: Send + Sync>()` check so a
> refactor cannot silently change the answer.

## Use when / avoid when

Use when:

- You publish a type that manipulates raw pointers: the compiler's automatic
  `Send`/`Sync` impls vanish the moment a field stops being `Send` or `Sync`,
  and the compiler will not tell you that you broke a downstream `thread::spawn`
  — api-guidelines' assert tests are the regression tripwire.
- You design a trait that callers put behind `Arc<Mutex<dyn …>>` or hand to
  threads: the Design Patterns and Best Practices in Rust book's calculator
  bounds `CalculatorMediator`, `Display`, `Observer`, and `VariableProvider`
  with `Send + Sync` precisely because every instance ends up in an `Arc`.
- The type is an error type: C-GOOD-ERR is close to absolute here — error types
  should implement `Send` and `Sync`, and a returned `Error` trait object is
  most useful as `Error + Send + Sync + 'static`.

Avoid when:

- The type is genuinely not thread-safe by construction (holds `Rc`,
  thread-locals, a handle bound to one OS thread): then the honest status is
  `!Send`/`!Sync` (explicitly not `Send` or `Sync`) plus documentation — do not
  paper over it with `unsafe`.
- You are about to write `unsafe impl Send`/`Sync` because it makes an error go
  away: the markers must reflect real thread-safety characteristics; that is the
  one rule both camps of the dispute below agree on.

## Idiomatic

```rust
use std::thread;

/// Owns one heap value through a raw pointer: the shape where Send/Sync
/// stop being automatic.
pub struct OwnedRaw {
    ptr: *mut u32,
}

impl OwnedRaw {
    pub fn new(value: u32) -> Self {
        Self { ptr: Box::into_raw(Box::new(value)) }
    }

    pub fn get(&self) -> u32 {
        // Safety: `ptr` always points at this value's own live allocation,
        // reclaimed exactly once in Drop.
        unsafe { *self.ptr }
    }

    pub fn set(&mut self, value: u32) {
        // Safety: `&mut self` gives unique access to our own allocation.
        unsafe { *self.ptr = value; }
    }
}

impl Drop for OwnedRaw {
    fn drop(&mut self) {
        // Safety: ownership came from Box::into_raw and is reclaimed once.
        unsafe { drop(Box::from_raw(self.ptr)); }
    }
}

// Safety: the pointee is owned exclusively by this struct; reads take &self,
// every write needs &mut self, so the type crosses thread boundaries exactly
// like the u32 it holds.
unsafe impl Send for OwnedRaw {}
unsafe impl Sync for OwnedRaw {}

// The C-SEND-SYNC regression tripwire: if a future edit quietly drops either
// marker, this call stops compiling.
fn assert_send_sync<T: Send + Sync>() {}

fn main() {
    assert_send_sync::<OwnedRaw>();
    let mut value = OwnedRaw::new(1);
    value.set(2);
    // Moving into the thread would prove Send; borrowing across it proves
    // the Sync bound is the one carrying this design.
    let doubled = thread::scope(|scope| {
        let handle = scope.spawn(|| value.get() * 2);
        handle.join().unwrap()
    });
    assert_eq!(doubled, 4);
}
```

## Non-idiomatic

```rust
use std::cell::Cell;

// A published wrapper that grants itself the markers it does not deserve.
pub struct CounterCache {
    ptr: *mut u32,
    hits: Cell<u32>,
}

impl CounterCache {
    pub fn new(value: u32) -> Self {
        Self { ptr: Box::into_raw(Box::new(value)), hits: Cell::new(0) }
    }

    pub fn bump_and_get(&self) -> u32 {
        let n = self.hits.get() + 1;
        self.hits.set(n);
        // Interior mutation through &self, raw pointer included, with no
        // synchronisation anywhere.
        unsafe { *self.ptr = n; }
        unsafe { *self.ptr }
    }
}

// Safety: no justification given, and for `Sync` none exists: two threads
// holding `&CounterCache` would race on `hits` and on the pointee.
unsafe impl Send for CounterCache {}
unsafe impl Sync for CounterCache {}

fn main() {
    let cache = CounterCache::new(7);
    assert_eq!(cache.bump_and_get(), 1);
    assert_eq!(cache.bump_and_get(), 2);
}
```

Worse, and silently: this compiles clean and passes its single-threaded test.
`Send` here is arguably fine — the pointee is uniquely owned — but `Sync` is a
lie: the compiler's auto-trait rule rejected it for exactly the right reason,
and the `unsafe impl` overrules the compiler without adding any synchronisation.
Markers are an API promise downstream generic code will spend: two
`thread::spawn` calls later, the data race arrives with no diagnostic and no
trace back to your crate. `Cell` → `AtomicU32` and a lock around the pointee
would earn the `Sync`; or drop the impl and document `!Sync`.

The dispute, fairly stated: api-guidelines words C-SEND-SYNC as "types are
`Send` and `Sync` *where possible*" — a hedge, because some legitimate types
cannot honestly be either (`Rc` fields, thread-locals, thread-affine FFI
(foreign function interface) handles), and forcing markers onto them is the
unsoundness (undefined behaviour, a data race) the non-idiomatic block shows.
The soundness-first camp treats "where possible" as too weak for a *published*
type: a private `!Send` field silently poisons every downstream bound, so the
status must be `Send + Sync` or an explicitly documented exception. Its evidence
sits in this note's own sources: the Design Patterns and Best Practices in Rust
book puts `: Send + Sync` supertrait bounds on every trait built for shared
dispatch, unhedged, and api-guidelines itself drops the hedge for errors —
"error types should implement the `Send` and `Sync` traits". The camps converge
more than they fight: both demand the status be accurate, tested, and visible;
they differ only on whether absence must be *declared* rather than merely
defaulted to. An assert test plus a `Safety:` comment satisfies either reading,
which is why the idiomatic block carries both.

## Related

- [error-types-implement-error-send-sync](error-types-implement-error-send-sync.md) — the near-absolutist corner of the
  same guideline, already applied to error types
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — object safety decides whether
  `Arc<dyn Trait>` compiles at all; the `Send + Sync` supertrait bounds decide
  whether it compiles across threads
- [declare-supertrait-bounds](declare-supertrait-bounds.md) — the syntax behind the `Send + Sync` supertrait
  bounds this rule puts on shared-dispatch traits
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — shared trait-object collections
  are the call site that forces the supertrait bounds
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — on the `dyn` side of the
  dispatch dispute, the shared-dispatch trait is where markers earn their keep
- [wrap-shared-mutability-at-boundary](wrap-shared-mutability-at-boundary.md) — the Cell-versus-Mutex seam the
  counter-example crosses

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- api-guidelines — src/interoperability.md (C-SEND-SYNC): "types are `Send` and
  `Sync` where possible"; vigilance for raw-pointer types; the
  `assert_send`/`assert_sync` test shape that catches unintentional regressions
- api-guidelines — src/interoperability.md (C-GOOD-ERR): error types should
  implement `Send` and `Sync`; `Error + Send + Sync + 'static` is "the most
  useful for callers" of a returned error trait object
- Design-Patterns-and-Best-Practices-in-Rust —
  ch7/correct-calculator/src/mediator.rs: `CalculatorMediator: Send + Sync` and
  `Display: Send + Sync`, every instance living behind `Arc<Mutex<dyn …>>`
- Design-Patterns-and-Best-Practices-in-Rust —
  ch8/correct-calculator/src/observer.rs: `Observer: Send + Sync` and
  `VariableProvider: Send + Sync` for cross-thread notification and shared
  providers
