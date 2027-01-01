<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/lazy-init-globals-with-once-lock.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Initialize statics lazily with `OnceLock`/`OnceCell`, never `static mut`

> TL;DR: when a static is unavoidable, let `OnceLock` (or `OnceCell`
> single-threaded) initialize it exactly once, and put a `Mutex` inside when the
> value must stay mutable — `static mut` hands every access to `unsafe`.

## Use when / avoid when

Use this shape when:

- A value is genuinely process-wide but expensive or impossible to build at
  compile time: a parsed config table, a compiled regex, a log sink set up at
  startup.
- Initialization must happen at an arbitrary place in the code (after argument
  parsing): `OnceCell`/`OnceLock` `get_or_init` runs the initializer right
  there, whereas `lazy_static!` fires on first access.
- The static must stay mutable and is shared across threads: `Mutex` wraps the
  payload — since Rust 1.63 `Mutex::new` is `const`, so no lazy machinery is
  needed for an empty start value.

Avoid when:

- The state does not need to be global — thread it through arguments instead;
  that is the prior question ([avoid-global-mutable-state](avoid-global-mutable-state.md)).
- The shared data is immutable: `Rc`/`Arc` of the value beats a locked static
  ([intern-shared-immutable-state-with-rc](intern-shared-immutable-state-with-rc.md)).
- Per-thread state is enough: the `thread_local!` macro gives each thread its
  own `RefCell`-backed value with no lock.
- The value is fixed at compile time: plain `const`/`static` needs no runtime
  initializer.

## Idiomatic

```rust,run
use std::sync::{Mutex, OnceLock};

// Lazy, initialize-once, then read-only: OnceLock alone.
static CONFIG: OnceLock<Vec<String>> = OnceLock::new();

fn config() -> &'static Vec<String> {
    CONFIG.get_or_init(|| vec![String::from("alpha"), String::from("beta")])
}

// Mutable shared static: the lock lives inside the static (Mutex::new is
// const since Rust 1.63, so no lazy init is needed for an empty start).
static CALLS: Mutex<Vec<i32>> = Mutex::new(Vec::new());

fn do_a_call() {
    CALLS.lock().unwrap().push(1);
}

fn main() {
    // init happens on first access, and exactly once: every later call
    // returns the same instance
    let first = config() as *const Vec<String>;
    let second = config() as *const Vec<String>;
    assert_eq!(first, second);
    assert_eq!(config().len(), 2);

    do_a_call();
    do_a_call();
    let calls = CALLS.lock().unwrap();
    assert_eq!(&*calls, &[1, 1]);
    drop(calls);

    // the whole payload can even be replaced through the lock
    *CALLS.lock().unwrap() = vec![3, 4, 5];
    assert_eq!(&*CALLS.lock().unwrap(), &[3, 4, 5]);
    println!("OnceLock initialized once; Mutex static mutated safely");
}
```

The two std types cover the field. `OnceLock`/`OnceCell` "allow having a custom
initialization of a singleton at an arbitrary place", and the design-patterns
book notes that a "`Mutex` is still needed to make an actual object modifiable
without an `unsafe` block" — hence `OnceLock<Mutex<T>>` when initialization is
late *and* mutation follows; the same book then observes that since Rust 1.63
`Mutex::new` is `const`, so "you can use global static `Mutex` locks without
needing lazy initialization", while still cautioning that "it's still preferable
to avoid global variables in most cases". idiomatic-rust-book shows the same
menu from the ecosystem side — `thread_local!` with `Rc<RefCell<…>>` for
per-thread state, `lazy_static!` and `Lazy` for init-at-first-access, std
`OnceCell::get_or_init` for a local one-shot — and none of its shapes is
`static mut`. `std::sync::OnceLock` and `std::cell::OnceCell` are the stabilized
versions of the `once_cell` crate's types the sources use.

## Non-idiomatic

```rust
// Since edition 2024 even this needs a waiver: `static_mut_refs` is
// deny-by-error, the idiom no longer compiles un-annotated.
#![allow(static_mut_refs)]
static mut LOG: Vec<String> = Vec::new();

fn record(msg: &str) {
    // every touch of a `static mut` — read or write — needs an unsafe block
    unsafe { LOG.push(msg.to_string()) };
}

fn log_len() -> usize {
    unsafe { LOG.len() }
}

fn main() {
    record("one");
    record("two");
    assert_eq!(log_len(), 2);
    println!("{} entries, one unsafe block per access", log_len());
}
```

Worse: `static mut` is the literal GoF (Gang of Four design-patterns book)
Singleton in Rust terms — "a global mutable object … in terms of Rust it is a
`static mut` item" — and the price is that *every* read and write sits in
`unsafe`, with no compile-time guarantee left: two threads calling `record`
concurrently is undefined behaviour, and the compiler no longer tracks aliasing
at all. Modern rustc even warns on taking a reference to a `static mut` (the
`static_mut_refs` lint), because the pattern is being herded out of the
language. The `Mutex`/`OnceLock` shapes are strictly better: same globality,
`Send`/`Sync` checked (safe to move or share between threads), safe accessors,
worst case a panic on lock poisoning (the thread holding it panicked) instead of
UB.

## Related

- [avoid-global-mutable-state](avoid-global-mutable-state.md) — the prior question: prefer threading state
  through arguments so this static never exists
- [wrap-shared-mutability-at-boundary](wrap-shared-mutability-at-boundary.md) — once a mutable shared static is
  accepted, hide its lock behind methods like any other shared state
- [intern-shared-immutable-state-with-rc](intern-shared-immutable-state-with-rc.md) — for immutable shared data the lock
  is dead weight; share the value itself
- [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md) — the same ordering (explicit beats
  ambient) one level down, inside single-threaded code

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>,
<https://github.com/RefactoringGuru/design-patterns-rust>

- idiomatic-rust-book — ch04/global-vars/src/main.rs: the safe-global menu —
  `thread_local!` with `Rc<RefCell<Vec<String>>>`, `lazy_static!`,
  `Lazy<Vec<String>>`, `#[dynamic]`, and a local `OnceCell::get_or_init` — never
  `static mut`
- design-patterns-rust — creational/singleton/how-to-create/once.rs:
  `static ARRAY: OnceCell<Mutex<Vec<i32>>>` initialized via `get_or_init` at an
  arbitrary place; the doc comment states `Mutex` is "still needed to make an
  actual object modifiable without an `unsafe` block"
- design-patterns-rust — creational/singleton/how-to-create/mutex.rs: since Rust
  1.63 `Mutex::new` is `const` —
  `static ARRAY: Mutex<Vec<i32>> = Mutex::new(Vec::new())` as the global mutable
  singleton without lazy initialization, with the caveat that avoiding globals
  "is still preferable … in most cases"
