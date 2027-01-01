<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/prefer-static-dispatch-trait-objects-when-open.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Prefer static dispatch; take `Box<dyn Trait>` only when the set is open

> TL;DR: when call sites already know the concrete types, a generic call
> compiles to a direct call — no heap, no vtable (the runtime function-pointer
> table a `dyn` call goes through); erase the concrete type to `dyn` only for
> sets that must stay heterogeneous or extensible at runtime.

## Use when / avoid when

Use static dispatch (generics) when:

- Each call site knows its type: the idiomatic-rust-book example
  `describe_type::<Dog>()` is a plain specialized call — the type never has to
  be "found" at runtime.
- The set of types is closed because you own every implementation — sealing the
  trait says so out loud ([seal-traits-for-controlled-extension](seal-traits-for-controlled-extension.md)).
- You are rendering structural or creational patterns: design-patterns-rust's
  notes observe they "can be implemented using generics, hence, *static
  dispatch*".

Use `Box<dyn Trait>` when:

- One collection, field, or argument must hold *different* implementors chosen
  at runtime — the open set, like ch10's `Vec<Box<dyn Animal>>` holding a Dog
  and a Cat.
- Callers may add implementors later — behavioral patterns, which
  design-patterns-rust says Rust implements "only via *dynamic dispatch*",
  because "behavior is dynamic in nature and structure is static".

Avoid erasing when:

- Both (or all) types are visible at the call site and no extensibility is
  required — a boxed parameter pays a heap allocation and a vtable lookup to
  advertise openness nobody uses.
- The body is hot and inlinable: dynamic dispatch blocks specialization (a copy
  optimized for the concrete type) — though note rust-analyzer's counter-weight
  below, a large generic body at a crate boundary is also not free.

## Idiomatic

```rust,run
trait Greet {
    fn greet(&self) -> String;
}

struct Robot;
struct Dog;

impl Greet for Robot {
    fn greet(&self) -> String {
        "beep".to_string()
    }
}

impl Greet for Dog {
    fn greet(&self) -> String {
        "woof".to_string()
    }
}

// Types known at compile time: specialized call, no Box, no vtable.
fn greet_once<G: Greet>(guest: G) -> String {
    guest.greet()
}

// A genuinely open set: one erased type stores any current or future impl.
fn welcome_board(guests: Vec<Box<dyn Greet>>) -> String {
    guests
        .iter()
        .map(|guest| guest.greet())
        .collect::<Vec<String>>()
        .join(", ")
}

fn main() {
    assert_eq!(greet_once(Robot), "beep");
    let board = welcome_board(vec![Box::new(Robot), Box::new(Dog)]);
    assert_eq!(board, "beep, woof");
    println!("{board}");
}
```

## Non-idiomatic

```rust
trait Greet {
    fn greet(&self) -> String;
}

struct Robot;
struct Dog;

impl Greet for Robot {
    fn greet(&self) -> String {
        "beep".to_string()
    }
}

impl Greet for Dog {
    fn greet(&self) -> String {
        "woof".to_string()
    }
}

// Both callers always pass these same two concrete types, yet every call
// allocates on the heap and dispatches through a vtable.
fn greet_pair(a: Box<dyn Greet>, b: Box<dyn Greet>) -> String {
    format!("{} then {}", a.greet(), b.greet())
}

fn main() {
    let line = greet_pair(Box::new(Robot), Box::new(Dog));
    assert_eq!(line, "beep then woof");
    println!("{line}");
}
```

Worse: nothing about this call site is open — `Robot` and `Dog` are named in
`main` — yet the signature forces `Box::new` twice (two allocations) and an
indirect vtable call per `greet`, and blocks inlining `greet` into `greet_pair`
along with any specialization of it.
`fn greet_pair<A: Greet, B: Greet>(a: A, b: B)` compiles the same source to
direct calls; api-guidelines lists exactly this as generics' "static dispatch
and optimization" advantage, and idiomatic-rust-book's ch02
`describe_type<T: SelfDescribing>` shows the book's default for
compile-time-known types. Erasure should answer a need — a heterogeneous
collection ([use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md)), a plugin set — not a
reflex inherited from class hierarchies
([share-behavior-via-traits-not-struct-hierarchies](share-behavior-via-traits-not-struct-hierarchies.md)).

The other camp, fairly stated: rust-analyzer warns that even well-chosen static
dispatch is not free at boundaries — specializing "duplicates" the function body
per instantiation, per crate, and "all code has to be compiled"
([avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md)). api-guidelines' own
disadvantage list agrees: "The increase in code size must be weighed against the
performance benefits of static dispatch." For a hot leaf with known types,
specialize; for a large body many crates call, keep the generic surface to a
shim over a `dyn` core; for an open set, erase. This rule and its two siblings
([generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md),
[avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md)) partition one
generics-vs-dyn-and-concrete decision.

## Related

- [generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md) — api-guidelines' side: narrow
  bounds first; this note decides when to stop generalizing and erase
- [avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md) — the compile-time cost of
  specializing, and the shim that keeps both ergonomics and one compiled core
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — the hard case where erasure is not
  optional: mixed elements in one collection
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — `Box<dyn Trait>` requires the trait to
  stay object-safe
- [bind-dyn-trait-in-binding-for-stack-dispatch](bind-dyn-trait-in-binding-for-stack-dispatch.md) — erased dispatch without the
  heap allocation, for local use
- [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) — where the open set gets
  constructed at runtime

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/rust-lang/rust-analyzer>

- idiomatic-rust-book — ch02/describe-type/src/main.rs:
  `describe_type<T: SelfDescribing>` dispatches statically for
  compile-time-known types
- idiomatic-rust-book — ch10/polymorphism-emulation-trait-object/src/main.rs:
  `Vec<Box<dyn Animal>>` with a Dog and a Cat — the book's shape for runtime
  polymorphism over an open set
- design-patterns-rust — README.md, "Notes": structural and creational patterns
  suit generics/static dispatch; most behavioral patterns work "only via dynamic
  dispatch"
- api-guidelines — src/flexibility.md (supporting and counter-weight): generics'
  static dispatch and optimization advantage; code-size disadvantage to be
  weighed against it
- rust-analyzer — docs/book/src/contributing/style.md, "Avoid Monomorphization"
  (counter-position): specialization recompiles per caller type, per crate —
  even static-dispatch-first says "no" to large generic bodies at boundaries
