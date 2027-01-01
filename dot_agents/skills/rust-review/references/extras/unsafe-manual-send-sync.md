# Hand-write `unsafe impl Send`/`Sync` only with the invariant on the line above

> TL;DR: `Send` and `Sync` are unsafe auto-traits — the compiler derives
> them whenever the fields allow it, so a manual `unsafe impl` says
> "trust me, the borrow checker cannot see this". The invariant goes in a
> `// SAFETY:` comment above the impl; earlier options come first.

## Use when / avoid when

Use when:

- The type holds raw pointers and genuinely is safe to move (`Send`) or
  share (`Sync`) — it exclusively owns what the pointer points at.
- Opting *out*: a raw-pointer field, or `PhantomData<*const T>` when the
  pointer is abstracted away, makes the type `!Send + !Sync` for free.
- All fields are already `Send`/`Sync`: the compiler's silent derivation
  is correct, and a manual impl is an audit liability waiting for the
  next field addition — design it away, do not assert it.

Avoid when:

- The public API merely *wants* `Send + Sync`
  ([keep-published-types-send-sync](../idioms/keep-published-types-send-sync.md)):
  composition (`Arc<Mutex<T>>`) gets the traits; the impl is last resort.
- The comment would restate the trait name. Same discipline as
  [document-unsafe-preconditions](../idioms/document-unsafe-preconditions.md)
  for fns and blocks; here the unsafe item is the impl itself.

## Idiomatic

```rust
use std::sync::Mutex;

/// Value behind a raw pointer; the lock is the invariant the impls rest on.
pub struct SharedRow {
    ptr: *mut u32,
    gate: Mutex<()>,
}

// SAFETY: `SharedRow` owns the allocation behind `ptr` until drop.
unsafe impl Send for SharedRow {}

// SAFETY: every touch of `ptr` happens under `gate`, inside `set`.
unsafe impl Sync for SharedRow {}

impl SharedRow {
    /// Publishes `value` under the lock.
    pub fn set(&self, value: u32) {
        // `expect` keeps the guard binding honest: a poisoned gate is
        // a bug loud enough to abort, not a path that writes unlocked.
        let _guard = self.gate.lock().expect("gate poisoned");
        // SAFETY: `gate` serializes writes; `ptr` is live and aligned.
        unsafe { *self.ptr = value };
    }
}
```

## Non-idiomatic

```rust
use std::cell::Cell;

/// `Cell` is `!Sync` by design — it mutates behind `&self` without
/// atomics. These two impls delete that protection, no justification.
pub struct Counter {
    hits: Cell<u32>,
}

unsafe impl Send for Counter {}
unsafe impl Sync for Counter {}

fn main() {
    let shared = std::sync::Arc::new(Counter { hits: Cell::new(0) });
    // Compiles, races, and nothing will say so.
    std::thread::scope(|s| {
        for _ in 0..2 {
            let shared = std::sync::Arc::clone(&shared);
            s.spawn(move || shared.hits.set(shared.hits.get() + 1));
        }
    });
}
```

Worse than the race: the undocumented impl is load-bearing, so the next
field addition has no invariant to preserve and breaks `Send` in a diff
nobody can review.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `unsafe-send-sync-manual` — https://github.com/leonardomso/rust-skills
- std `marker::Send` / `marker::Sync` — https://doc.rust-lang.org/std/marker/trait.Send.html
