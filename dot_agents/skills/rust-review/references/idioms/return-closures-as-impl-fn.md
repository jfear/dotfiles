<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/return-closures-as-impl-fn.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Return closures as `impl Fn` instead of naming or boxing the type

> TL;DR: a factory that returns a closure returns `impl Fn(args) -> Ret`; the
> closure's real type is unnameable, and `Box<dyn Fn>` pays an allocation and
> indirection for flexibility a single factory never uses.

## Use when / avoid when

Use when:

- A factory function configures captures and returns one kind of closure —
  validators, filters, strategies handed straight to the caller.
- A generic helper returns a closure *assembled* from generic parts (`compose`);
  the concrete type literally cannot be written down, only promised.
- You want the result to stay zero-cost: `impl Fn` resolves at compile time and
  calls inline, while hiding the anonymous type exactly as much as needed.

Avoid when:

- Several different closures must live behind *one* type — the same `Vec`, one
  struct field, interchangeable strategies — then erase the types once:
  `Box<dyn Fn ...>`.
- The return must be nameable by callers (stored in their fields, aliased): an
  `impl Trait` return is anonymous — the general trade-off in
  [hide-return-representation-behind-newtype-or-impl-trait](hide-return-representation-behind-newtype-or-impl-trait.md).
- A recursive closure cannot capture itself by value; boxing the recursive piece
  is forced, not stylistic.

## Idiomatic

```rust
// The captured `factor` lives in the returned closure; its concrete
// type is anonymous, so the signature promises the trait, not the type.
fn scale_by(factor: i32) -> impl Fn(i32) -> i32 {
    move |x| x * factor
}

fn compose<A, B, C, F, G>(f: F, g: G) -> impl Fn(A) -> C
where
    F: Fn(A) -> B,
    G: Fn(B) -> C,
{
    move |x| g(f(x))
}

fn main() {
    let doubled = scale_by(2);
    assert_eq!(doubled(5), 10);
    let double_then_times_ten = compose(scale_by(2), scale_by(10));
    assert_eq!(double_then_times_ten(3), 60);
}
```

## Non-idiomatic

```rust
fn scale_by(factor: i32) -> Box<dyn Fn(i32) -> i32> {
    Box::new(move |x| x * factor)
}

fn main() {
    let doubled = scale_by(2);
    assert_eq!(doubled(5), 10);
}
```

Worse: this compiles and does the job, but pays twice where `impl Fn` pays
nothing. Every factory call heap-allocates, and every call through the result
goes through a vtable pointer (a runtime-selected table of function pointers) —
the allocation and the indirection exist to support *different* closures behind
one type, which a single-purpose factory never has. The third option, an `fn`
pointer return, drops captures entirely. Naming is off the table by design: each
closure expression gets its own compiler-generated anonymous type, which rustc
only ever spells `{closure@...}`; `impl Fn` is the way to return what cannot be
named. Box the closure when the flexibility is real: the source module keeps
`type RoutingStrategy = Box<dyn Fn(&Message) -> Vec<String> + Send + Sync>`, and
boxed event handlers and pipeline stages, precisely because a `Vec` must hold
*different* closures side by side — and it still returns `impl Fn` (even nested
in a generic: `MessageFilter<impl Fn(&Message) -> bool>`) whenever the result
flows directly to the caller.

## Related

- [accept-callbacks-as-generic-fn-traits](accept-callbacks-as-generic-fn-traits.md) — the consuming side: the `Fn` bound
  these returns are then passed into
- [hide-return-representation-behind-newtype-or-impl-trait](hide-return-representation-behind-newtype-or-impl-trait.md) — the contested
  version of `impl Trait` returns; closures are the uncontested case because the
  type cannot be named anyway
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — exactly when boxing closures *is*
  the answer: one collection, many closure types
- [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) — when a factory must pick
  between different types per call, enum or `dyn`, not `impl Fn`, wins

## Sources

Upstream:
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- Design-Patterns-and-Best-Practices-in-Rust — ch11/samsa/src/closures.rs: the
  higher-order factories `create_length_validator`, `create_topic_filter`,
  `compose`, and `create_configurable_processor` all return `impl Fn...`, and
  `MessageFilter::and`/`or` return `MessageFilter<impl Fn(&Message) -> bool>`;
  the `Box<dyn Fn ... + Send + Sync>` aliases (`RoutingStrategy`,
  `EventHandler`, `PipelineStage`) appear only where different closures share
  one `Vec`
