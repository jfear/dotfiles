<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/share-behavior-via-traits-not-struct-hierarchies.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Share behavior across structs with trait impls, not emulated type hierarchies

> TL;DR: Rust has no struct-to-struct inheritance — when "Square is a
> Rectangle", define a trait and implement it per struct instead of embedding
> one struct in the other and forwarding.

## Use when / avoid when

Use a trait per implementor when:

- You are about to write `struct Square(Rectangle)` to "reuse" the parent's
  methods — each real struct should implement the shared behavior against its
  own fields.
- Several unrelated structs must expose one API (`area`, `width`) or sit behind
  one generic bound or in one heterogeneous collection.
- The "subtype" carries an invariant the parent does not (a square keeps width
  equal to height) — forwarding the parent's setters would quietly break it.

Avoid the trait-per-struct shape when:

- The relation is genuine has-a composition: a private field used as an internal
  component, with no method forwarding and no substitutability, is composition,
  not a fake hierarchy — keep it.
- The set of types is closed and small and you own it — an enum with `match`
  beats both shapes ([use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md)).
- You want shared code but no shared type: a default method body on the trait
  reuses the implementation without asserting any `is-a` relation.

## Idiomatic

```rust
struct Rectangle {
    width: i32,
    height: i32,
}

impl Rectangle {
    fn new(width: i32, height: i32) -> Self {
        Self { width, height }
    }
}

struct Square {
    length: i32,
}

impl Square {
    fn new(length: i32) -> Self {
        Self { length }
    }
    fn get_length(&self) -> i32 {
        self.length
    }
}

// The shared behavior is a trait; each struct answers for its own fields.
trait Rectangular {
    fn get_width(&self) -> i32;
    fn get_height(&self) -> i32;
    fn get_area(&self) -> i32;
}

impl Rectangular for Rectangle {
    fn get_width(&self) -> i32 {
        self.width
    }
    fn get_height(&self) -> i32 {
        self.height
    }
    fn get_area(&self) -> i32 {
        self.width * self.height
    }
}

impl Rectangular for Square {
    fn get_width(&self) -> i32 {
        self.length
    }
    fn get_height(&self) -> i32 {
        self.length
    }
    fn get_area(&self) -> i32 {
        self.length * self.length
    }
}

fn total_area(shapes: &[&dyn Rectangular]) -> i32 {
    shapes.iter().map(|s| s.get_area()).sum()
}

fn main() {
    let rect = Rectangle::new(2, 3);
    let square = Square::new(5);
    assert_eq!(rect.get_area(), 6);
    assert_eq!(square.get_area(), 25);
    assert_eq!(total_area(&[&rect, &square]), 31);
    println!(
        "rect {}x{} area {}, square length {} area {}",
        rect.get_width(),
        rect.get_height(),
        rect.get_area(),
        square.get_length(),
        square.get_area()
    );
}
```

## Non-idiomatic

```rust
struct Rectangle {
    width: i32,
    height: i32,
}

impl Rectangle {
    fn new(width: i32, height: i32) -> Self {
        Self { width, height }
    }
    fn width(&self) -> i32 {
        self.width
    }
    fn height(&self) -> i32 {
        self.height
    }
    fn area(&self) -> i32 {
        self.width * self.height
    }
    fn set_width(&mut self, width: i32) {
        self.width = width;
    }
}

// "Square is a Rectangle": embed the parent, forward every method.
struct Square(Rectangle);

impl Square {
    fn new(length: i32) -> Self {
        Self(Rectangle::new(length, length))
    }
    fn width(&self) -> i32 {
        self.0.width()
    }
    fn height(&self) -> i32 {
        self.0.height()
    }
    fn area(&self) -> i32 {
        self.0.area()
    }
    // The inherited setter is a hole in the square's invariant.
    fn set_width(&mut self, width: i32) {
        self.0.set_width(width);
    }
}

fn main() {
    let mut square = Square::new(7);
    square.set_width(10);
    // A 10x7 "square": the forwarded setter broke the invariant silently.
    assert_eq!(square.width(), 10);
    assert_eq!(square.area(), 70);
    println!("the square is now {}x{}", square.width(), square.height());
}
```

Worse on three counts. First, the forwarding: `width`, `height`, `area`,
`set_width` are each a copy whose only logic is "ask the embedded parent" — the
delegation list grows one boilerplate method per parent method, forever. Second,
it buys no substitutability: `Square` satisfies no bound and cannot join a
`Vec<Box<dyn Rectangular>>`, so the "hierarchy" is pure copy-paste — Rust's
actual tools for sharing an API are traits, and without one nothing anywhere
accepts "either shape". Third, the Liskov trap the comment shows: inheriting
`set_width` hands a `Square` an operation its invariant forbids, and the call
succeeds — the trait version cannot produce this bug, because each `Rectangular`
impl answers from its own fields and the square's width and height are the same
`length`. idiomatic-rust-book ch02 draws exactly this line: `Rectangle` and
`Square` are separate structs, each implementing `Rectangular`; neither contains
the other.

## Related

- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — what to reach for when mixed
  shapes must share one collection, instead of pretending one is the other
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — how the shared-behavior
  trait gets consumed: generic bound for known types, `dyn` for open sets
- [avoid-downcasting-trait-objects](avoid-downcasting-trait-objects.md) — the opposite smell: a trait too thin to
  carry the behavior consumers actually need
- [reserve-deref-for-smart-pointers](reserve-deref-for-smart-pointers.md) — forwarding through an embedded value is
  a smart-pointer move, not inheritance sugar

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch02/rectangle-square/src/main.rs: `Rectangle` and
  `Square` are separate structs, each implementing `Rectangular`
  (`get_width`/`get_height`/`get_area`) against its own fields; no struct nests
  inside another
