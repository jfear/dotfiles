<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/bundle-bounds-behind-named-traits.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Name unwieldy bound lists as one trait with a blanket impl

> TL;DR: when the same bound list recurs — an `Fn` trait whose output carries
> requirements, or a chain of capability traits — define one trait that names
> it, `impl` it for every type meeting the list, and bound on the name.

## Use when / avoid when

Use when:

- A bound list is repeated wherever a type is named and one of its members is an
  `Fn` trait with requirements on the output — the patterns book's trigger case
  ("trait bounds can become somewhat unwieldy, especially if one of the `Fn`
  traits is involved"), where `G: FnMut() -> Result<T, Error>` had to be
  restated on the struct and on every `impl`.
- The list is a capability set: idiomatic-rust-book ch07 names
  `Clone + Copy + Debug + Default + Eq + Hash + Ord + PartialEq + PartialOrd` as
  `FullFeatured` so the struct reads `Container<T: FullFeatured>`.
- Naming can also delete a type parameter: the named getter trait carries an
  associated `Output`, so the getter's result type `T` disappears from every
  signature.

Avoid when:

- The list is short and used once — naming has a real cost: a new item to name
  and place, one more thing users must discover, and it stops being obvious that
  a plain closure satisfies `Getter` (the patterns book's Disadvantages).
- Users must implement the named trait themselves later: the blanket impl that
  makes the name free to satisfy reserves every impl of that trait
  ([grant-capabilities-with-blanket-impls](grant-capabilities-with-blanket-impls.md)).
- The bound sits on a generic *data* struct that never uses it — delete it
  before naming it ([no-redundant-trait-bounds-on-data-structs](no-redundant-trait-bounds-on-data-structs.md)).

## Idiomatic

```rust
use std::fmt::Display;

#[derive(Debug)]
struct Error;

#[derive(Debug, PartialEq)]
enum Status {
    Ok,
    Low,
}

// One named bound says it all: a getter fetches a `Display` value and can
// fail. Every closure of that shape is one, automatically, and the result
// type travels as `Output` instead of a third type parameter.
trait Getter {
    type Output: Display;

    fn get_value(&mut self) -> Result<Self::Output, Error>;
}

impl<F, T> Getter for F
where
    F: FnMut() -> Result<T, Error>,
    T: Display,
{
    type Output = T;

    fn get_value(&mut self) -> Result<Self::Output, Error> {
        self()
    }
}

struct Value<G: Getter, S: Fn(&G::Output) -> Status> {
    value: Option<G::Output>,
    getter: G,
    status: S,
}

impl<G: Getter, S: Fn(&G::Output) -> Status> Value<G, S> {
    fn update(&mut self) -> Result<(), Error> {
        self.getter.get_value().map(|v| self.value = Some(v))
    }

    fn status(&self) -> Option<Status> {
        self.value.as_ref().map(&self.status)
    }
}

fn main() {
    let mut free_mb = Value {
        value: None,
        getter: || Ok(1234u32),
        status: |mb: &u32| if *mb < 100 { Status::Low } else { Status::Ok },
    };
    free_mb.update().unwrap();
    assert_eq!(free_mb.status(), Some(Status::Ok));
}
```

## Non-idiomatic

```rust
use std::fmt::Display;

#[derive(Debug)]
struct Error;

#[derive(Debug, PartialEq)]
enum Status {
    Ok,
    Low,
}

// The getter bound is long, so it is restated everywhere the type appears,
// and `T` exists only to thread the getter's output through the list.
struct Value<
    G: FnMut() -> Result<T, Error>,
    S: Fn(&T) -> Status,
    T: Display,
> {
    value: Option<T>,
    getter: G,
    status: S,
}

impl<G: FnMut() -> Result<T, Error>, S: Fn(&T) -> Status, T: Display>
    Value<G, S, T>
{
    fn update(&mut self) -> Result<(), Error> {
        (self.getter)().map(|v| self.value = Some(v))
    }

    fn status(&self) -> Option<Status> {
        self.value.as_ref().map(&self.status)
    }
}

fn main() {
    let mut free_mb = Value {
        value: None,
        getter: || Ok(1234u32),
        status: |mb: &u32| if *mb < 100 { Status::Low } else { Status::Ok },
    };
    free_mb.update().unwrap();
    assert_eq!(free_mb.status(), Some(Status::Ok));
}
```

Worse: the getter's bound is written twice here and must be written everywhere
`Value<..>` is named — each helper `fn`, each new `impl`, each test — and the
cost is not only length. Three type parameters are needed where two would do,
`T` existing purely to be threaded through; the requirement on the output
(`Display`) floats free of the position (the getter) that gives it meaning; and
the signature says nothing about what `G` is *for*, while `Getter` names the
abstraction. The patterns book's advantages go one further: once the trait
exists, extra methods can join it as long as they hold for all relevant types,
and specialized implementors can join it too. idiomatic-rust-book ch07's
`FullFeatured` is the same move for capability sets: a marker
`trait FullFeatured {}` with
`impl<T: Clone + Copy + Debug + Default + Eq + Hash + Ord + PartialEq + PartialOrd> FullFeatured for T {}`,
so `Container` states one bound. What you pay is discoverability — the new item
needs a good name and place, and users may not guess that an ordinary closure
satisfies `Getter` without reading its docs.

## Related

- [grant-capabilities-with-blanket-impls](grant-capabilities-with-blanket-impls.md) — the mechanism that makes a named
  bound free to satisfy, and the reason nobody downstream can then impl it
- [declare-supertrait-bounds](declare-supertrait-bounds.md) — the direction reversed: a supertrait list
  demands capabilities from implementors instead of naming whoever has them
- [no-redundant-trait-bounds-on-data-structs](no-redundant-trait-bounds-on-data-structs.md) — before naming a bound list,
  check the list should not simply be deleted
- [accept-callbacks-as-generic-fn-traits](accept-callbacks-as-generic-fn-traits.md) — take `impl Fn…` directly; naming
  the family pays off once the signature grows output requirements
- [model-trait-outputs-as-associated-types](model-trait-outputs-as-associated-types.md) — the associated `Output` is what
  lets the named getter also erase the `T` parameter

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/brndnmtthws/idiomatic-rust-book>

- patterns — src/patterns/structural/trait-for-bounds.md: "Use custom traits to
  avoid complex type bounds" —
  `Value<G: FnMut() -> Result<T, Error>, S: Fn(&T) -> Status, T: Display>`
  restating the getter bound vs a `Getter` trait with associated `Output` and a
  blanket impl over every matching `FnMut` closure; advantages (fewer type
  parameters, expressive name, room for extra methods and specialized
  implementors) and disadvantages (name and place, one more item to investigate,
  closure-as-Getter not obvious)
- idiomatic-rust-book — ch07/marker-traits/src/main.rs: `trait FullFeatured {}`
  blanket-implemented for
  `Clone + Copy + Debug + Default + Eq + Hash + Ord + PartialEq + PartialOrd`,
  used as the single bound of `Container<T: FullFeatured>`
