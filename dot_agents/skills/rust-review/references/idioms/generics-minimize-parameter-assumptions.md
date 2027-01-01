<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/generics-minimize-parameter-assumptions.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Minimize assumptions about parameters with narrow generic bounds

> TL;DR: bound a parameter by the capability the body actually uses —
> `impl IntoIterator`, `impl AsRef<Path>` — instead of naming a concrete
> container; the fewer assumptions, the more call sites compile.

## Use when / avoid when

Use when:

- The body only iterates, and the container is incidental: one
  `impl IntoIterator<Item = i64>` parameter accepts an owned `Vec`, an array,
  and a lazy iterator chain that never needed a name.
- The stdlib signature you are imitating already erases this choice:
  `File::open` takes `AsRef<Path>` so a literal `"f.txt"`, a `PathBuf`, and an
  `OsString` all work — api-guidelines' example of the guideline at work.
- The API is published to callers you will never see, and the bound *is* the
  interface: "anything iterable of `i64`", with a clear contract, not "a `Vec`".

Avoid when:

- The function sits on a crate boundary and its body is large — rust-analyzer's
  guide opens "Avoid making a lot of code type parametric, *especially* on the
  boundaries between crates"; take `&Path` or put a thin shim (a small generic
  wrapper) over a concrete core
  ([avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md)).
- It is an internal helper and the bound only saves the caller one `.as_ref()`:
  "Avoid `AsRef` polymorphism, it pays back only for widely used libraries"
  (rust-analyzer).
- The bound needs a conjunction — several traits plus a `where` clause;
  C-GENERIC's own disadvantage list ends at signature verbosity
  ([bundle-bounds-behind-named-traits](bundle-bounds-behind-named-traits.md),
  [hide-generic-params-where-possible](hide-generic-params-where-possible.md)).

## Idiomatic

```rust,run
fn total(values: impl IntoIterator<Item = i64>) -> i64 {
    values.into_iter().sum()
}

fn main() {
    let owned = vec![1_i64, 2, 3];
    let array = [4_i64, 5, 6];
    let odds = (1_i64..10).filter(|n| n % 2 == 1);
    assert_eq!(total(owned) + total(array) + total(odds), 46);
    println!("one bound, three inputs: Vec, array, lazy iterator");
}
```

## Non-idiomatic

```rust
fn total(values: &Vec<i64>) -> i64 {
    values.iter().sum()
}

fn main() {
    let array = [1_i64, 2, 3];
    // A `&Vec` parameter accepts only `&Vec`: an array must be copied to the
    // heap first, and a lazy iterator must be collected first.
    let copied = array.to_vec();
    assert_eq!(total(&copied), 6);
    let streamed: Vec<i64> = (1_i64..10).filter(|n| n % 2 == 1).collect();
    assert_eq!(total(&streamed), 25);
}
```

Worse: the signature says "heap-allocated growable buffer" when the body only
needs *one pass over `i64` values*. Every caller whose data lives elsewhere — an
array on the stack, a `VecDeque`, the lazy iterator chain above — pays an
allocation and a copy just to satisfy a type, not a capability. api-guidelines
C-GENERIC states the principle exactly: "The fewer assumptions a function makes
about its inputs, the more widely usable it becomes", preferring
`fn foo<I: IntoIterator<Item = i64>>` over `&[i64]`, `&Vec<i64>`, or any other
concrete collection.

The other camp, fairly stated: rust-analyzer's style guide does not dispute the
mechanism — it grants that monomorphization (compiling a copy of the body per
concrete type) "allows for exceptionally good performance" — but answers on
cost: "Compile time **does not** obey this rule -- all code has to be compiled",
and it marks `fn frobnicate(f: impl AsRef<Path>)` BAD against a concrete
`&Path`, calling the polymorphism something that "pays back only for widely used
libraries". The two camps agree on the machinery and disagree on scope:
C-GENERIC addresses an API published to thousands of unknown callers,
rust-analyzer addresses boundaries inside one codebase where you can see the
whole caller graph. Narrowing the bound is rarely contested even by the skeptics
— a simple `impl AsRef<Path>` is easy to read; it is *heavy* generic surface
they reject ([avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md)).

## Related

- [avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md) — rust-analyzer's side of the
  same dispute: boundary generics are recomputed compilation, not free
  flexibility
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — given a bound, this is
  when to erase the parameter as `dyn` instead
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — the case no bound fixes: `T`
  stands for one type, so a mixed collection needs erasure
- [accept-borrowed-types-in-signatures](accept-borrowed-types-in-signatures.md) — when a concrete borrowed type
  suffices, it beats inventing a bound
- [bundle-bounds-behind-named-traits](bundle-bounds-behind-named-traits.md) — what to do once the bound list
  outgrows the signature

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines> ,
<https://github.com/rust-lang/rust-analyzer>

- api-guidelines — src/flexibility.md (C-GENERIC): "the fewer assumptions a
  function makes about its inputs, the more widely usable it becomes"; prefer
  `IntoIterator<Item = i64>` over concrete collections; advantages (reusability,
  static dispatch and optimization, inline layout, inference, precise types) and
  disadvantages (code size, homogeneous types, signature verbosity);
  `File::open` as the `AsRef<Path>` example
- rust-analyzer — docs/book/src/contributing/style.md, "Avoid Monomorphization"
  (counter-position): avoid type-parametric code at crate boundaries; avoid
  `AsRef` polymorphism unless the library is widely used; per-crate
  monomorphization means all code pays compile time even though only hot code
  pays runtime
