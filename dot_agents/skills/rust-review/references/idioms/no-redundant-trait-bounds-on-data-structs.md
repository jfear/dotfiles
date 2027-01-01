<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/no-redundant-trait-bounds-on-data-structs.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Do not duplicate derivable traits as bounds on generic data structures

> TL;DR: `struct Bad<T: Clone + Debug>` forces every caller to prove `Clone` and
> `Debug` even where you only store the `T`; declare the struct over bare `T`,
> derive the traits, and put bounds only on the `impl` blocks that need them.

## Use when / avoid when

Avoid bounds on the struct when:

- You are about to write `struct Bad<T: Clone + Debug + PartialEq>` next to
  `#[derive(Clone, Debug, PartialEq)]` — the bound adds nothing: each derived
  trait already expands "into a separate `impl` block that only applies to
  generic arguments that implement that trait".
- You would copy a method's bound up onto the struct definition "so readers know
  what `T` must be" — a struct-level bound restricts who may even *name*
  `Bad<T>`, not merely which methods work.
- You plan to derive more traits later: adding a derive to an unbounded struct
  is non-breaking, while adding a bound is breaking — every consumer must
  suddenly satisfy the new proof. api-guidelines' never-as-bounds list: `Clone`,
  `PartialEq`, `PartialOrd`, `Debug`, `Display`, `Default`, `Error`,
  `Serialize`, `Deserialize`, `DeserializeOwned`.

Bounds on the struct belong there when:

- One of the three required exceptions applies: the struct names an associated
  type of the trait — `Cow<'a, B>` takes the bound because its `Owned` variant
  stores `<B as ToOwned>::Owned` (api-guidelines' example line says "an
  associated type on the `Borrow` trait", but std declares the bound as
  `B: ToOwned`; the two are linked because `ToOwned::Owned` must itself
  implement `Borrow<Self>`) — the bound is `?Sized` (allowing unsized `T`, as
  `Box` does), or a `Drop` impl needs it — Rust requires every `Drop` bound to
  appear on the struct (`BufWriter`).
- The bound is non-derivable but semantic, like `Read`/`Write`: a grey zone that
  documents intent at the price of future extensibility — "still less
  problematic than including derivable traits as bounds".

## Idiomatic

```rust
#[derive(Clone, Debug, PartialEq, PartialOrd)]
struct Reading<T> {
    value: T,
}

impl<T: PartialOrd> Reading<T> {
    // The method needs `PartialOrd`; the struct promises nothing.
    fn greater<'a>(&'a self, other: &'a Self) -> &'a Self {
        if self.value >= other.value {
            self
        } else {
            other
        }
    }
}

// A user type that implements exactly the traits it means to have:
// comparable, but deliberately not `Clone`, not `Debug`.
struct Coord {
    x: i32,
    y: i32,
}

impl PartialEq for Coord {
    fn eq(&self, other: &Self) -> bool {
        self.x + self.y == other.x + other.y
    }
}

impl PartialOrd for Coord {
    fn partial_cmp(&self, other: &Self) -> Option<std::cmp::Ordering> {
        (self.x + self.y).partial_cmp(&(other.x + other.y))
    }
}

fn main() {
    // `Coord` satisfies no struct-level bound, because there is none.
    let a = Reading { value: Coord { x: 3, y: 0 } };
    let b = Reading { value: Coord { x: 0, y: 9 } };
    // `assert!` rather than `assert_eq!`: this type is only `PartialEq`,
    // and the example honors that.
    assert!(a.greater(&b).value == Coord { x: 0, y: 9 });

    // Derived capabilities still arrive exactly where the argument has them.
    let n = Reading { value: 2u8 }.clone();
    assert_eq!(n.value, 2);
    println!("greater reading at x={}, y={}", b.value.x, b.value.y);
}
```

## Non-idiomatic

```rust,ignore
// fails: the trait bound `Coord: Clone` is not satisfied
#[derive(Clone, Debug, PartialEq, PartialOrd)]
struct Reading<T: Clone + std::fmt::Debug + PartialOrd> {
    value: T,
}

impl<T: PartialOrd> Reading<T> {
    fn greater<'a>(&'a self, other: &'a Self) -> &'a Self {
        if self.value >= other.value {
            self
        } else {
            other
        }
    }
}

struct Coord {
    x: i32,
    y: i32,
}

impl PartialEq for Coord {
    fn eq(&self, other: &Self) -> bool {
        self.x + self.y == other.x + other.y
    }
}

impl PartialOrd for Coord {
    fn partial_cmp(&self, other: &Self) -> Option<std::cmp::Ordering> {
        (self.x + self.y).partial_cmp(&(other.x + other.y))
    }
}

fn main() {
    // `greater` only ever calls `>=`, yet naming `Reading<Coord>` at all
    // demands `Clone` and `Debug` the data never uses.
    let a = Reading { value: Coord { x: 3, y: 0 } };
    let b = Reading { value: Coord { x: 0, y: 9 } };
    println!("{}", a.greater(&b).value.y);
}
```

Worse — the declaration compiles, and that is the trap. The cost appears at
every use site: even writing the `impl` block for `greater` fails, because the
struct demands its parameters satisfy `Clone + Debug` before any method is
chosen, and `Reading<Coord>` then dies with E0277 (`the trait bound `Coord:
Clone` is not satisfied`; `Debug` likewise) for a type that only ever needs
`PartialOrd`. The user gets two bad choices: slap `#[derive(Clone, Debug)]` on
`Coord` — traits it semantically should not advertise — or wrap the value at
every use. And the hazard is asymmetric over time: adding `PartialOrd` to the
derive list of the unbounded struct is a non-breaking change, while the same
derive behind a struct-level bound breaks every existing consumer
(`Bad<T: ... + PartialOrd>` — "breaking change" in the guideline's own
before/after). A bound is an assumption; the struct's fields make none, so the
definition should not either.

## Related

- [derive-common-traits-on-data-types](derive-common-traits-on-data-types.md) — the constructive half: derive
  eagerly; the derive already gates each capability on its argument
- [generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md) — same guideline, same principle:
  fewer assumptions in the signature, wider use of the type
- [bundle-bounds-behind-named-traits](bundle-bounds-behind-named-traits.md) — when an impl genuinely needs a long
  bound list, name the capability set once
- [hide-return-representation-behind-newtype-or-impl-trait](hide-return-representation-behind-newtype-or-impl-trait.md) — api-guidelines'
  future-proofing chapter: promise less up front to stay editable

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- api-guidelines — src/future-proofing.md: C-STRUCT-BOUNDS, "Data structures do
  not duplicate derived trait bounds" — `Good<T>` vs
  `Bad<T: Clone + Debug + PartialEq>`; derive-expansion explanation; the
  non-breaking vs breaking `PartialOrd` before/after; the never-as-bounds trait
  list; the `Read`/`Write` grey zone; the three required exceptions with std
  examples `Cow`, `Box`, `BufWriter`
- std — library/alloc/src/borrow.rs:
  `pub enum Cow<'a, B: ?Sized + 'a> where B: ToOwned`, variant
  `Owned(<B as ToOwned>::Owned)` — the associated type belongs to `ToOwned`, not
  `Borrow`; `ToOwned` declares `type Owned: Borrow<Self>`
