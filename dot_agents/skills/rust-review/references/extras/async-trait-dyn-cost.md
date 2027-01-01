# Know what `async fn` in a trait costs before committing to `dyn` dispatch

> TL;DR: native `async fn` in a trait returns an unboxed, anonymous future
> but is *not dyn-compatible*; `#[async_trait]` boxes every call — keep
> generics where monomorphization is fine, pay `dyn` + `Box::pin` only for a real vtable.

## Use when / avoid when

Use when:

- You are designing an async trait and dispatch is static (a generic
  parameter, `impl Trait`): native `async fn` (stable since 1.75) needs no
  macro and allocates nothing per call.
- The future must be `Send` for a multi-threaded runtime — write the
  desugared `fn get(&self) -> impl Future<Output = _> + Send` explicitly.
- You genuinely need a heterogeneous collection or a plugin boundary:
  type-erase with `Pin<Box<dyn Future>>` (hand-written adapter, or
  `#[async_trait]`), the same trade you make for any `dyn`
  ([use-dyn-for-heterogeneous-collections](../idioms/use-dyn-for-heterogeneous-collections.md)).

Avoid when:

- You assumed `Box<dyn Trait>` "just works" with a native async method — it
  does not compile: the return type is an opaque `impl Future`, so the trait
  is not object-safe.
- The call is hot and the boxed-future allocation of `#[async_trait]` shows
  up in profiles, or you reach for `dyn` out of habit — a generic or an
  enum of concrete implementors avoids the box and the vtable.

## Idiomatic

```rust
use std::future::Future;

// Native async trait, static dispatch. The explicit `+ Send` makes the
// future spawnable on a multi-threaded runtime; nothing is boxed.
trait Repo {
    fn get(&self, id: u64) -> impl Future<Output = String> + Send;
}

struct PgRepo;

impl Repo for PgRepo {
    async fn get(&self, id: u64) -> String {
        format!("row-{id}")
    }
}

// Monomorphized per caller; the future is sized and unboxed.
fn render<R: Repo + Send + Sync + 'static>(repo: R) -> impl Future<Output = String> {
    async move { repo.get(7).await }
}
```

## Non-idiomatic

```rust
use async_trait::async_trait;

// Boxes the returned future on every call — and forces dyn unnecessarily.
#[async_trait]
trait Repo {
    async fn get(&self, id: u64) -> String;
}

struct PgRepo;

#[async_trait]
impl Repo for PgRepo {
    async fn get(&self, id: u64) -> String {
        format!("row-{id}")
    }
}

fn make_repo() -> Box<dyn Repo> {
    Box::new(PgRepo)
}
```

Worse only if the box was not needed: `#[async_trait]` rewrites each method
to return `Pin<Box<dyn Future + Send + '_>>`, so every call heap-allocates a
future and dispatches indirectly, even when a generic caller could have
monomorphized an unboxed, inlinable state machine. Reach for it only when
`Box<dyn Repo>` is genuinely needed — the vtable forces erasure and the box
is unavoidable there; otherwise the native form above is free.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `async-fn-in-trait` — https://github.com/leonardomso/rust-skills
- Rust RFC 3185 (async fn in traits) — https://rust-lang.github.io/rfcs/3185-static-async-fn-in-trait.html
