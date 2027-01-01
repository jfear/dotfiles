<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/let-callers-own-allocations.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Take ownership when you need it; let the caller supply the allocations

> TL;DR: if a function must own an argument, take `String`/`T` by value — never
> take a borrow and convert inside; if it need not own, borrow, so the caller is
> never forced to allocate for a read.

## Use when / avoid when

Use when:

- The callee stores the argument — pushes it into a collection, moves it into a
  struct: take it by value, because the caller may already own an allocation you
  would silently duplicate with `to_string()`/`clone()`.
- The callee only reads the argument: take `&str`/`&T`, so the caller of a
  lookup is not made to build a `String` the function never keeps.
- You want the signature to state the cost: taking or not taking ownership is
  what makes the allocation visible at the call site.

Avoid when:

- The argument is `Copy` or trivially cheap — no allocation decision exists, and
  a `Copy` bound is not a way to say "copies are cheap" (api-guidelines wants it
  only when truly needed).
- A read function needs no owned value *and* no stored result — borrow and
  iterate instead of materialising a collection at all ("avoid allocations"
  comes before "push allocations to the call site").
- You would launder the choice through `impl Into<String>` for convenience: it
  hides the same allocation this rule exposes, and pays monomorphization cost (a
  compiled copy of the function per concrete type) — the trade-off of
  [generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md) vs
  [avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md).

## Idiomatic

```rust,run
#[derive(Default)]
struct Registry {
    names: Vec<String>,
}

impl Registry {
    // Needs to own: takes the caller's allocation, no hidden copy.
    fn register(&mut self, name: String) {
        self.names.push(name);
    }

    // Does not need to own: borrows, so a lookup allocates nothing.
    fn count_starting_with(&self, prefix: &str) -> usize {
        self.names
            .iter()
            .filter(|name| name.starts_with(prefix))
            .count()
    }

    fn len(&self) -> usize {
        self.names.len()
    }
}

fn main() {
    let mut registry = Registry::default();
    let owned = String::from("ferris");
    registry.register(owned);
    // `owned` moved: the caller handed the allocation over, deliberately.
    registry.register(String::from("crab"));
    assert_eq!(registry.len(), 2);
    assert_eq!(registry.count_starting_with("fer"), 1);
    println!("{} names registered", registry.len());
}
```

## Non-idiomatic

```rust,run
#[derive(Default)]
struct Registry {
    names: Vec<String>,
}

impl Registry {
    // Converts inside: a caller-owned String still gets copied.
    fn register(&mut self, name: &str) {
        self.names.push(name.to_string());
    }

    // Forces an allocation that the read never needs.
    fn count_starting_with(&self, prefix: String) -> usize {
        self.names
            .iter()
            .filter(|name| name.starts_with(prefix.as_str()))
            .count()
    }
}

fn main() {
    let mut registry = Registry::default();
    let owned = String::from("ferris");
    registry.register(&owned);
    assert_eq!(registry.count_starting_with(String::from("fer")), 1);
    println!("our copy is still here: {owned}");
}
```

Worse, in both directions: `register(&str)` converts inside the callee, so the
caller who already owned a `String` pays for a second allocation — exactly what
api-guidelines' C-CALLER-CONTROL rule forbids: "If a function requires ownership
of an argument, it should take ownership of the argument rather than borrowing
and cloning the argument", and, mirrored, a borrowing function should take
`&Bar` rather than `Bar` it implicitly drops. The `prefix: String` read inverts
the same rule and taxes every call site — `String::from("fer")` for a function
that only peeks. rust-analyzer's "Push Allocations to the Call Site" gives the
rationale for the by-value side: it "reveals the costs. It is also more
efficient when the caller already owns the allocation." With the choice pushed
out, the allocation appears in the caller's code where the caller can see,
reuse, or hoist it; converted inside, it is invisible and often duplicate.

## Related

- [accept-borrowed-types-in-signatures](accept-borrowed-types-in-signatures.md) — the borrow half of the same
  decision: what to take when ownership is *not* needed
- [avoid-clone-to-satisfy-borrow-checker](avoid-clone-to-satisfy-borrow-checker.md) — cloning to dodge ownership
  bookkeeping, the same cost hidden behind convenience
- [use-cow-to-clone-only-on-write](use-cow-to-clone-only-on-write.md) — when a value may not need an owned copy
  at all, `Cow` defers the allocation to the write
- [return-values-not-out-params](return-values-not-out-params.md) — pushing work to the caller must not become
  `&mut` out-params; return tuples or structs for computed results
- [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md) — caller-owned data threaded as
  `&mut`, not wrapped in shared ownership to dodge signature questions

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines> ,
<https://github.com/rust-lang/rust-analyzer>

- api-guidelines — src/flexibility.md (C-CALLER-CONTROL): take ownership when
  the function requires it instead of borrowing and cloning; take a
  shared/exclusive borrow when it does not instead of owning and dropping;
  `Copy` as a bound only when absolutely needed
- rust-analyzer — docs/book/src/contributing/style.md, "Push Allocations to the
  Call Site": `frobnicate(s: String)` over `frobnicate(s: &str)` that does
  `s.to_string()` inside — reveals the costs, and the caller may own the
  allocation already; "Avoid Allocations" — don't allocate strings or vectors
  needlessly in the first place
