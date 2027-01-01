<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/declare-supertrait-bounds.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Declare supertrait bounds so implementations inherit required capabilities

> TL;DR: when a trait's own code needs another trait's methods, write it in the
> supertrait list — trait bounds every implementor must also meet, e.g.
> `trait CloneAndDebug: Clone + Debug` — and then a default method can use
> `clone` and `{:?}` directly, and `T: CloneAndDebug` alone is enough at every
> use site.

## Use when / avoid when

Use when:

- You are writing a default method whose body calls `self.clone()` or formats
  with `{:?}` — the body only compiles because the supertrait list makes
  `Clone + Debug` available on `Self`.
- Generic consumers of your trait will use those capabilities: with the bound on
  the trait, `fn f<T: CloneAndDebug>` may clone and format without naming
  `Clone` or `Debug` again.
- You want "implementing X means you already have Y" checked at the impl: the
  book's empty `impl CloneAndDebug for CheshireCat {}` compiles only because the
  struct derives both — the failure lands on the impl, not on some distant call
  site.

Avoid when:

- Only some implementations need the capability — as a supertrait it is a
  contract every impl must satisfy, and it cannot be relaxed later without
  breaking existing users; put the bound on that impl's method instead.
- The trait is a grant of capability rather than a demand for one: supertraits
  constrain who may implement; a blanket impl hands the trait to everyone
  meeting bounds ([grant-capabilities-with-blanket-impls](grant-capabilities-with-blanket-impls.md),
  [bundle-bounds-behind-named-traits](bundle-bounds-behind-named-traits.md)).

## Idiomatic

```rust
use std::fmt::Debug;

#[derive(Clone, Debug, PartialEq)]
struct CheshireCat {
    name: String,
}

// The supertrait list is the precondition: every `CloneAndDebug` type is
// already `Clone + Debug`, so the default method uses both with no `where`
// clause of its own.
trait CloneAndDebug: Clone + Debug {
    fn clone_and_dbg(&self) -> Self {
        let copy = self.clone();
        println!("cloned: {copy:?}");
        copy
    }
}

// The empty impl *is* the check: CheshireCat's derives satisfy the
// precondition, so there is nothing left to write.
impl CloneAndDebug for CheshireCat {}

fn main() {
    let cat = CheshireCat {
        name: "Stephanie".into(),
    };
    let copy = cat.clone_and_dbg();
    assert_eq!(copy, cat);
}
```

## Non-idiomatic

```rust
use std::fmt::Debug;

#[derive(Clone, Debug, PartialEq)]
struct CheshireCat {
    name: String,
}

// No supertrait bound: the trait name promises nothing, so generic code
// holding only `T: CloneAndDebug` can neither clone nor format.
trait CloneAndDebug {
    fn name_tag(&self) -> String;
}

impl CloneAndDebug for CheshireCat {
    fn name_tag(&self) -> String {
        self.name.clone()
    }
}

// The capability therefore lives in a free function, and every consumer
// re-proves the same list next to the trait name.
fn clone_and_dbg<T>(item: &T) -> T
where
    T: Clone + Debug,
{
    let copy = item.clone();
    println!("cloned: {copy:?}");
    copy
}

fn announce<T>(item: &T)
where
    T: CloneAndDebug + Clone + Debug,
{
    println!("{} {:?}", item.name_tag(), item);
}

fn main() {
    let cat = CheshireCat {
        name: "Stephanie".into(),
    };
    let copy = clone_and_dbg(&cat);
    assert_eq!(copy, cat);
    announce(&cat);
}
```

Worse: the trait name is decoration — `T: CloneAndDebug` buys exactly one
method, so every consumer that wants the promised capabilities enumerates
`Clone + Debug` again beside it, and those hand-written lists drift from what
the trait's name claims. The impl is unchecked in the other direction too:
nothing stops a type from implementing `CloneAndDebug` while not being `Clone`,
and the E0277 (trait bound not satisfied) then surfaces at a call site far from
the lie. The supertrait version states the precondition once: default methods
compile against it, generic code inherits it, and an un-`Clone` type is refused
at its `impl CloneAndDebug for ...` line. The book's example is exactly this
trait — `trait CloneAndDebug: Clone + Debug` with a default `clone_and_dbg` that
clones, logs (with `dbg!` there), and returns.

## Related

- [bundle-bounds-behind-named-traits](bundle-bounds-behind-named-traits.md) — the complementary direction: a named
  bound list grants a name to whoever meets the bounds; a supertrait demands
  them of every implementor
- [grant-capabilities-with-blanket-impls](grant-capabilities-with-blanket-impls.md) — what a supertrait is *not*:
  blanket impls give, supertraits require
- [derive-common-traits-on-data-types](derive-common-traits-on-data-types.md) — the derives supply the capabilities
  the supertrait list asks for
- [seal-traits-for-controlled-extension](seal-traits-for-controlled-extension.md) — the same mechanism turned to
  gating: `trait Public: Sealed` makes the supertrait the thing downstream
  cannot implement

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch07/supertraits/src/main.rs:
  `trait CloneAndDebug: Clone + Debug` with the default `clone_and_dbg` using
  `self.clone()` and `dbg!`, and the empty
  `impl CloneAndDebug for CheshireCat {}` that compiles only because the struct
  derives `Clone, Debug`
