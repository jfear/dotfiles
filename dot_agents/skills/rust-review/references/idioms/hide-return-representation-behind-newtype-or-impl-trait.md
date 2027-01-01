<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/hide-return-representation-behind-newtype-or-impl-trait.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Hide the return representation behind a newtype or `impl Trait`

> TL;DR: never let a public `fn` hand back the concrete compound type it
> assembles — wrap it in a newtype (a one-field wrapper struct: future-proof —
> nameable, promises can grow) or return `impl Trait` (concise: right for
> internal APIs and single-trait promises).

## Use when / avoid when

Hide the return type when:

- The honest answer is an iterator assembled from parts — `Enumerate<Skip<I>>`,
  `Map<Filter<..>>` — and you expect the assembly to change; writing the
  compound type in the signature makes the assembly part of the contract.
- Callers today could name what you return, store it in their own struct field,
  or lean on the combinators' extra methods — each is a user you break when the
  internals move.

Return `impl Trait` when:

- The API is internal, or public with one clean trait promise: `impl Trait` as a
  return is "probably great for internal APIs and may even be appropriate for
  public APIs, but probably not in all cases".
- No caller needs to name the result: an `impl Trait` return is anonymous —
  holding it in a field or promising extra traits (`Debug`, `Clone`, or
  combinations of the iterator extension traits) is what api-guidelines calls
  "problematic".

Return a newtype when:

- The API is published and promises may grow: the wrapper can implement `Debug`,
  `Clone`, or whatever next quarter's issue asks for without touching the
  signature.
- Callers need to name the type — store it, pass it on — or the name itself is
  documentation (`MyTransformResult` reads better in an error message than
  `Take<Rev<Map<Filter<..>>>>`).

## Idiomatic

```rust
use std::iter::{Enumerate, Skip};

// The whole public promise: "an iterator of (usize, I::Item)". The client
// does not know how the result is built, so the building can change.
pub struct MyTransformResult<I>(Enumerate<Skip<I>>);

impl<I: Iterator> Iterator for MyTransformResult<I> {
    type Item = (usize, I::Item);

    fn next(&mut self) -> Option<Self::Item> {
        self.0.next()
    }
}

pub fn my_transform<I: Iterator>(input: I) -> MyTransformResult<I> {
    MyTransformResult(input.skip(3).enumerate())
}

fn main() {
    let pairs: Vec<(usize, i32)> = my_transform(0..10).collect();
    assert_eq!(
        pairs,
        [
            (0, 3),
            (1, 4),
            (2, 5),
            (3, 6),
            (4, 7),
            (5, 8),
            (6, 9)
        ]
    );
}
```

## Non-idiomatic

```rust
use std::iter::{Enumerate, Skip};

// The signature promises *how* the result is built: callers can name this
// exact compound type, and every future change to the pipeline breaks them.
pub fn my_transform<I: Iterator>(input: I) -> Enumerate<Skip<I>> {
    input.skip(3).enumerate()
}

fn main() {
    let pairs: Vec<(usize, i32)> = my_transform(0..10).take(2).collect();
    assert_eq!(pairs, [(0, 3), (1, 4)]);
}
```

Worse: the client can name the return type. With `Enumerate<Skip<I>>` public, a
caller may store that type, and the day `skip(3)` becomes skip-until-predicate
or grows a `filter`, the compound type no longer exists — a breaking change to a
function whose behavior and item type never changed. api-guidelines'
C-NEWTYPE-HIDE wrapper "allows us to promise less to the client. The client does
not know *how* the result iterator is constructed or represented, which means
the representation can change in the future without breaking client code." The
same chapter's C-STRUCT-PRIVATE makes the identical argument about public fields
— a public field "pins down a representation choice"; a public compound return
pins it from the signature.

The other camp, in the same file: `impl Trait` hides the representation in one
line —
`pub fn my_transform<I: Iterator>(input: I) -> impl Iterator<Item = (usize, I::Item)>`
— no wrapper struct, no hand-written `next` forwarding, and the section closes
with exactly that one-liner. The guideline rates it "more concise than the
newtype pattern but with some additional trade offs, namely with `impl Trait`
you are limited in what you can express": returning an iterator that impls
`Debug` or `Clone` or combinations of the other iterator extension traits "can
be problematic". The anonymity cuts both ways — identity is hidden as thoroughly
as representation, so the caller cannot write the type down at all: no struct
field, no named alias, no `impl` against it. Hence the split: `impl Trait` is
the default where the API is internal or the promise is one trait and never
needs naming; the newtype is the future-proof alternative where a return must
stay nameable or gain promises over its lifetime. Both camps agree the raw
compound type is wrong; they dispute how much the wrapper is worth.

## Related

- [keep-struct-fields-private-unless-data-only](keep-struct-fields-private-unless-data-only.md) — the same future-proofing
  chapter, same logic on the field side: a public field pins the representation
- [seal-traits-for-controlled-extension](seal-traits-for-controlled-extension.md) — future-proofing the other public
  surface: seal traits so the trait, not just the return type, can change
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — newtypes' other job:
  telling `Meters` from `Seconds`; here the job is hiding construction
- [implement-std-iterator-trait](implement-std-iterator-trait.md) — the forwarding `next` the wrapper pays;
  what `impl Trait` would give for free
- [return-closures-as-impl-fn](return-closures-as-impl-fn.md) — where `impl` returns are uncontested: a
  closure's type cannot be named anyway

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- api-guidelines — src/future-proofing.md (C-NEWTYPE-HIDE): `my_transform`
  returning `Enumerate<Skip<I>>` vs the `MyTransformResult<I>` wrapper; "this
  use of newtypes allows us to promise less to the client", the representation
  "can change in the future without breaking client code"
- api-guidelines — src/future-proofing.md (C-NEWTYPE-HIDE, `impl Trait` addendum
  — counter-position): `impl Trait` "is more concise than the newtype pattern
  but with some additional trade offs", "you are limited in what you can
  express"; `Debug`/`Clone` and combinations of iterator extension traits "can
  be problematic"; "probably great for internal APIs and may even be appropriate
  for public APIs, but probably not in all cases"
- api-guidelines — src/future-proofing.md (C-STRUCT-PRIVATE): a public field
  "pins down a representation choice" — the same commitment made through a
  signature instead of a struct
