<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/accept-callbacks-as-generic-fn-traits.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Accept callbacks as generic `Fn`/`FnMut`/`FnOnce` bounds, not `fn` pointers

> TL;DR: take callbacks as a generic `F` bounded by the weakest `Fn`-family
> trait your call pattern allows; an `fn` pointer parameter rejects every
> closure that captures anything.

## Use when / avoid when

Use when:

- Your `fn` takes caller-supplied behavior — a formatter, comparator, handler —
  and the caller's closure plausibly captures state: only a generic bound
  accepts capturing closures.
- You are writing combinator-style code: every std adapter (`map`, `filter`,
  `partition`, …) is generic over the `Fn` family, which is why closures just
  work at those call sites.
- You must pick among the three bounds: call the callback at most once or
  consume it → `FnOnce`; call it repeatedly while it mutates its captures →
  `FnMut`; call it repeatedly through a shared reference → `Fn`.

Avoid when:

- Callbacks from different call sites must be *stored* behind one type (a struct
  field, a `Vec`): a generic parameter is per-call-site, so storage needs `dyn`
  — `Box<dyn Fn ...>`.
- The callable crosses an FFI (foreign-function interface) boundary, where
  `extern "C" fn` is the actual ABI requirement (the C calling convention);
  inside Rust, `fn` types buy nothing.

## Idiomatic

```rust
// We call `note` once per item and it mutates captured state, so `FnMut`
// is the weakest bound that works — anything stricter would reject
// perfectly good callbacks.
fn summarize<F>(items: &[i32], mut note: F)
where
    F: FnMut(&str),
{
    for item in items {
        note(&format!("got {item}"));
    }
}

fn main() {
    let mut log = String::new();
    summarize(&[1, 2, 3], |line| {
        log.push_str(line);
        log.push('\n');
    });
    assert_eq!(log, "got 1\ngot 2\ngot 3\n");
}
```

The bound lattice decides what the body may do and what the caller may pass:

  | Bound      | Body may call it     | Also accepts closures that |
  | ---------- | -------------------- | -------------------------- |
  | `FnOnce()` | at most once         | move out their captures    |
  | `FnMut()`  | repeatedly, `&mut f` | mutate their captures      |
  | `Fn()`     | repeatedly, `&f`     | only read their captures   |

Because `Fn: FnMut: FnOnce` — `Fn` requires `FnMut`, which requires `FnOnce` — a
`Fn` closure satisfies every bound, but asking for `Fn` accepts the *fewest*
callbacks: asking for the weakest trait your body actually needs keeps the
widest set of closures callable.

## Non-idiomatic

```rust,ignore
// fails: expected fn pointer, found closure
fn apply_twice(f: fn(i32) -> i32, x: i32) -> i32 {
    f(f(x))
}

fn main() {
    let offset = 10;
    let total = apply_twice(|x| x + offset, 1);
    assert_eq!(total, 21);
}
```

Worse: a `fn`-typed parameter accepts only non-capturing callables. The moment
the callback borrows or moves anything from its environment — a prefix, a
config, an accumulator — the call site is rejected with
`error[E0308] ... closures can only be coerced to `fn` types if they do not capture any variables`,
forcing callers to smuggle every piece of context through extra parameters. When
it does compile (a non-capturing closure or a plain named `fn`), the type has
been erased to a pointer, so each call is a real indirect call; the generic `F`
monomorphizes per closure (a compiled copy of the body for each concrete closure
type) and the compiler can inline the body. The generic shape costs nothing the
pointer version has, and accepts strictly more.

## Related

- [return-closures-as-impl-fn](return-closures-as-impl-fn.md) — the return-side twin: hand factories back as
  `impl Fn` so their results land in bounds like this one
- [move-closures-when-capturing-ownership](move-closures-when-capturing-ownership.md) — a `move` closure that gives up
  its captures only implements `FnOnce`, so consuming APIs must ask for it
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — storing callbacks from different
  call sites behind one type is the `Box<dyn Fn ...>` case
- [bind-dyn-trait-in-binding-for-stack-dispatch](bind-dyn-trait-in-binding-for-stack-dispatch.md) — dynamic callback dispatch
  without the heap box
- [bundle-bounds-behind-named-traits](bundle-bounds-behind-named-traits.md) — where long callback bounds
  (`Fn + Send + Sync + 'static`) get one name via a blanket impl

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch05/callbacks/src/main.rs:
  `callback_fn<F>(f: F) where F: Fn() -> ()` invoked with a closure value — the
  callback parameter is a generic bound over the `Fn` family, never an
  `fn`-typed parameter
- idiomatic-rust-book — ch03/functional-tour/src/main.rs: the tour hands
  closures to `map`, `flat_map`, and `partition` throughout — those calls
  compile because std's combinators are generic over the `Fn` traits, not `fn`
  pointers
