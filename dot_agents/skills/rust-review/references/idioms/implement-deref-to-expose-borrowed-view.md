<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/implement-deref-to-expose-borrowed-view.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Implement `Deref` on an owning collection to expose its borrowed view

> TL;DR: an owned collection should `Deref` to its borrowed view
> (`Vec<T>`→`[T]`, `String`→`str`), so every method of the view is available on
> the owner and `&Owner` deref-coerces where `&view` is expected.

## Use when / avoid when

Use when:

- You are implementing a data structure that owns its data and callers mostly
  want the operations of a borrowed view — a slice, a `str` — over it.
- Functions already take `&[T]` or `&str`: implementing `Deref` lets
  `&MyCollection` coerce into them without an accessor call at every site.
- You want most methods written only once, on the borrowed view, instead of
  re-forwarded on the owning type.

Avoid when:

- The `Target` is an unrelated type rather than a borrowed view of the data you
  own — that is the pseudo-inheritance/coercion anti-pattern, not this idiom.
- Generic code needs to *bound* on the view: methods reachable only through
  dereferencing are not considered in bounds checking, so offer explicit
  conversion (`AsRef`/`Borrow`-style accessors) for polymorphic use.

## Idiomatic

```rust,run
use std::ops::Deref;

struct Text(String);

impl Text {
    fn new(text: &str) -> Self {
        Self(text.to_string())
    }
}

impl Deref for Text {
    type Target = str;

    fn deref(&self) -> &str {
        &self.0
    }
}

struct Scores(Vec<u32>);

impl Scores {
    fn new(values: Vec<u32>) -> Self {
        Self(values)
    }
}

impl Deref for Scores {
    type Target = [u32];

    fn deref(&self) -> &[u32] {
        &self.0
    }
}

fn average(values: &[u32]) -> f64 {
    let sum: u32 = values.iter().sum();
    sum as f64 / values.len() as f64
}

fn main() {
    let text = Text::new("rust owns its strings");
    assert!(text.contains("strings"));
    assert_eq!(text.split_whitespace().count(), 4);

    let scores = Scores::new(vec![3, 1, 4, 1]);
    assert_eq!(scores.len(), 4);
    assert_eq!(average(&scores), 2.25);
    let middle = &scores[1..3];
    assert_eq!(middle, [1, 4]);
    println!("owned wrappers answer every str/slice method through Deref");
}
```

`Text` and `Scores` define no behavior of their own beyond construction:
`contains`, `split_whitespace`, `len`, indexing, slicing syntax, and coercion of
`&scores` into `average(values: &[u32])` all come from the views `str` and
`[u32]`. That is the book's point — a `Vec<T>` is the owning collection and
`&[T]` the borrowed one, implementing `Deref` for `Vec` puts the relationship in
auto-dereference searches, and most `Vec` methods are really slice methods.
`Vec` also implements `DerefMut` so mutating slice methods reach the owner;
leave it out when the wrapper should stay read-only
([freeze-ownership-with-deref-only-newtype](freeze-ownership-with-deref-only-newtype.md)).

## Non-idiomatic

```rust,run
struct Scores(Vec<u32>);

impl Scores {
    fn new(values: Vec<u32>) -> Self {
        Self(values)
    }
    fn len(&self) -> usize {
        self.0.len()
    }
    fn first(&self) -> Option<&u32> {
        self.0.first()
    }
    fn to_vec(&self) -> Vec<u32> {
        self.0.clone()
    }
}

fn average(values: &[u32]) -> f64 {
    let sum: u32 = values.iter().sum();
    sum as f64 / values.len() as f64
}

fn main() {
    let scores = Scores::new(vec![3, 1, 4, 1]);
    assert_eq!(scores.len(), 4);
    let copied = scores.to_vec();
    assert_eq!(average(&copied), 2.25);
    println!("every view method forwarded or cloned, one by one");
}
```

Worse: without `Deref` the wrapper must forward each slice method by hand —
`len`, `first`, and every method the next caller wants adds another three lines
in perpetuity — and generic consumers still cannot accept `&Scores` where
`&[u32]` is expected, so the escape hatch is either leaking `.0` past
encapsulation or cloning the whole buffer per call, as `to_vec()` shows. `Deref`
to the view gives the entire method set and the coercion once.

## Related

- [reserve-deref-for-smart-pointers](reserve-deref-for-smart-pointers.md) — the same trait's dark side: `Deref` to
  an unrelated type for pseudo-inheritance, rather than a borrowed view of what
  you own
- [freeze-ownership-with-deref-only-newtype](freeze-ownership-with-deref-only-newtype.md) — the same mechanism, `Deref`
  without `DerefMut`, used to hand out a permanently read-only view
- [store-values-borrow-at-use-site](store-values-borrow-at-use-site.md) — the same owning/borrowed split applied
  to fields and signatures instead of pointer traits

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/idioms/deref.md: "Collections are smart pointers" —
  `impl Deref for Vec<T> { type Target = [T] }`; motivation (an owning data
  structure offering a borrowed view gives flexible APIs), advantages (methods
  implemented only on the borrowed view; clients choose borrow or own), the
  `String`/`&str` analogy, the bounds-checking caveat, and the note that common
  ordered collections also implement `Index` for `Range`s to give slicing syntax
