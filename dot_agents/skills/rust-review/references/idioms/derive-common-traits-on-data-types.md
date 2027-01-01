<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/derive-common-traits-on-data-types.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Eagerly implement common traits on data types; `Copy` only for pure data

> TL;DR: derive `Debug`, `Clone`, the comparison traits, `Hash`, and `Default`
> on every data type at authoring time, and hand-write `Display` where the type
> has a user-facing form — the orphan rule (you must own the trait or the type)
> means nobody downstream can add them later — but reserve `Copy` for types that
> are pure bits, never resource holders.

## Use when / avoid when

Use when:

- You are defining a public record, coordinate, id, or enum and shipping it: the
  full derive batch costs one line now and is impossible to bolt on from the
  outside later (api-guidelines' "no orphans" argument).
- Downstream will log or test your type: C-DEBUG says all public types implement
  `Debug`, and "if there are exceptions, they are rare".
- Your type is pure bits — every field `Copy`, no `Drop`, no invariant beyond
  the representation: then `Copy` is free and expected.
- The type has a meaningful user-facing rendering: `Display` is in
  C-COMMON-TRAITS' applicable list too, but it "cannot be derived" — the same
  eager batch therefore includes a hand-written `Display`, the way `Pixel` below
  does. "Applicable" is the gate: skip it when there is no user-facing form to
  give.

Avoid when:

- The type holds a resource or needs `Drop` (lock guards, handles,
  finalisation): `Copy` is off the table — the compiler rejects `Copy` and
  `Drop` on one type, and the guard's whole meaning is its exactly-once release
  ([release-resources-in-drop](release-resources-in-drop.md)).
- Fields are only partially comparable (`f64` gives you `PartialEq`/`PartialOrd`
  but not `Eq`/`Ord`/`Hash`): implement what is applicable, not the full list.
- The type missing impls is someone else's: you cannot fix it in place — newtype
  it ([use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md)) or add an extension
  trait ([extend-foreign-types-via-extension-traits](extend-foreign-types-via-extension-traits.md)).

## Idiomatic

```rust,run
use std::collections::HashMap;

// Pure data: every common trait applies, so all of them go on now.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, PartialOrd, Ord, Hash)]
struct Pixel {
    x: u16,
    y: u16,
}

impl std::fmt::Display for Pixel {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "({}, {})", self.x, self.y)
    }
}

fn main() {
    let p = Pixel { x: 3, y: 4 };
    // Debug for logs, Display for users.
    println!("debug {:?} display {}", p, p);
    // Copy: the assignment leaves `p` usable.
    let q = p;
    assert_eq!(p, q);
    assert!(p < Pixel { x: 3, y: 5 });
    // Eq + Hash: usable as a HashMap key.
    let mut counts: HashMap<Pixel, u32> = HashMap::new();
    *counts.entry(p).or_insert(0) += 1;
    assert_eq!(counts[&p], 1);
    // Default: an empty value composes with `..` and `_or_default` users.
    assert_eq!(Pixel::default(), Pixel { x: 0, y: 0 });
}
```

## Non-idiomatic

```rust
// The same data, shipped without a single impl.
struct Pixel {
    x: u16,
    y: u16,
}

fn same_pixels(a: &Pixel, b: &Pixel) -> bool {
    a.x == b.x && a.y == b.y
}

fn main() {
    let p = Pixel { x: 3, y: 4 };
    let q = Pixel { x: 3, y: 4 };
    // No Debug: printing needs hand-written field access.
    println!("pixel ({}, {})", p.x, p.y);
    // No PartialEq/Eq: comparison is a hand-rolled helper.
    assert!(same_pixels(&p, &q));
}
```

Worse: this type cannot be `{:?}`-logged, compared with `==`, sorted, put in a
`HashMap`, or cloned — and the damage is permanent outside the defining crate.
Rust has no orphan impls: a downstream crate that imports `std`'s `Display` and
this `Pixel` can add neither, because it defines neither; api-guidelines'
C-COMMON-TRAITS is built entirely on that asymmetry — implement all applicable
common traits eagerly, because "later" is a rule the compiler enforces, not a
deadline you can miss. Newtypes are the escape hatch, and the guideline itself
calls them "an efficient, but inconvenient workaround". idiomatic-rust-book's
examples show the habit at both sizes: `Pumpkin` derives `Clone, Debug` and
hand-writes `Default`; the ch06 `LinkedList` hand-rolls `Clone` (bounded on
`T: Clone`) and `Debug` (bounded on `T: Debug`) so its iterators, `for` loops,
and `debug_list` formatting all work.

The other camp, fairly stated: api-guidelines lists `Copy` first among the
traits to implement eagerly, and a literal reading slaps it on everything — but
the operative word in the guideline is *applicable*, and the boundary is where a
type holds a resource. idiomatic-rust-book's ch04 `raii` example is exactly that
case: `mutex.lock()` hands back a guard whose entire purpose is to release the
lock exactly once at scope exit; a bitwise-copyable guard would mean two
releases (or an early one), so resource types need `Drop`, and one type cannot
have `Drop` and `Copy` — the compiler refuses the pair. That is why neither book
example derives `Copy`: `Pumpkin` may be pure data but the `LinkedList`'s
`Rc<RefCell<…>>` topology (reference-counted shared nodes) must not be memcpy'd,
and a guard must not be copied at all. Treat the eager list as "all applicable
traits": derive the batch reflexively, then delete `Copy` the moment the type
owns something — the apparent dispute is a fence line, not a contradiction.

## Related

- [no-redundant-trait-bounds-on-data-structs](no-redundant-trait-bounds-on-data-structs.md) — the same guideline family,
  read from the other end: implement these traits where used without duplicating
  them as generic bounds
- [release-resources-in-drop](release-resources-in-drop.md) — the guards whose `Drop` requirement makes
  `Copy` impossible: eager impls stop at resource ownership
- [implement-iterator-trio-for-collections](implement-iterator-trio-for-collections.md) — a collection's share of trait
  eagerness: the `iter`/`iter_mut`/`into_iter` trio
- [implement-fromiterator-and-extend](implement-fromiterator-and-extend.md) — the collection interop traits a
  ch06-style list should add next
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — the "efficient but
  inconvenient" repair for a foreign type that shipped without its impls
- [implement-from-and-tryfrom-not-into](implement-from-and-tryfrom-not-into.md) — the conversion traits that round out
  the eager batch

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines> ,
<https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://doc.rust-lang.org/std/fmt/trait.Display.html>

- api-guidelines — src/interoperability.md (C-COMMON-TRAITS): no orphans, so
  defining crates "should eagerly implement all applicable, common traits"; the
  list, led by `Copy`, plus the newtype workaround
- api-guidelines — src/debuggability.md (C-DEBUG, C-DEBUG-NONEMPTY): all public
  types implement `Debug` (exceptions are rare) and never empty
- std — fmt::Display docs: `Display` is "for user-facing output, and so cannot
  be derived" — the one member of the common-traits batch that is always
  hand-written
- idiomatic-rust-book — ch02/pumpkin/src/main.rs: a data struct deriving
  `Clone, Debug` with a hand-written `Default`
- idiomatic-rust-book — ch06/linkedlist/src/lib.rs: `Clone` and `Debug`
  hand-implemented behind `T: Clone` / `T: Debug` — a collection with no `Copy`
  in sight
- idiomatic-rust-book — ch04/raii/src/main.rs (counter-position on `Copy`):
  `mutex.lock().unwrap()` yields a guard whose job is the exactly-once release
  at scope exit — the resource-holding shape that `Copy` cannot describe
