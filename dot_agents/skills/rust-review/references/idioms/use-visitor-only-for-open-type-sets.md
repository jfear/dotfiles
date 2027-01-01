<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/use-visitor-only-for-open-type-sets.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Use Visitor only for open or foreign type sets; prefer `match` on your enums

> TL;DR: if you own the enum, the operation is a method and `match` gives
> exhaustiveness for free; the Visitor pattern earns its double dispatch
> (element type and visitor type each pick a method) only where the set of
> producers or element types is open or foreign — the serde data-model shape.

## Use when / avoid when

Use Visitor when:

- The producer side is open or foreign (owned outside this crate): many formats
  must drive one operation, as in serde's data model — a `Visitor` is
  implemented for the deserializable type and passed to a `Deserializer`, which
  "accepts and drives" it (design-patterns-rust).
- The elements are trait objects or heterogeneous trees you cannot enumerate in
  one `match`, and the walk must accumulate state between nodes — the patterns
  book: a visitor object "allows the visitor to be stateful and thus communicate
  information between nodes".

Avoid when:

- You own every variant of an enum: write an inherent method (a plain method
  defined directly on the enum, not in a trait) with `match` — exhaustiveness
  checking points at every site when a variant changes
  ([match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md)); the Visitor alternative routes the
  same dispatch through `&mut dyn` and per-visitor methods that cannot return a
  value, so results ride on visitor state.
- The data is homogeneous — the patterns book itself: "If data is homogeneous,
  you can use an iterator-like pattern".
- Watch the hollow core either way: the patterns book's own AST visitor does its
  real work inside `match *e`, and its suggested "noop default methods" let a
  new node type pass silently instead of failing the build; Design Patterns and
  Best Practices in Rust (DPBP) ch8's accept-based Visitor still dispatches
  through an `as_any().downcast_ref::<…>()` ladder — the match retold at runtime
  ([avoid-downcasting-trait-objects](avoid-downcasting-trait-objects.md)).

## Idiomatic

```rust
// Owned, closed set: the enum is the dispatch, a method is the operation,
// and `match` keeps exhaustiveness.
enum Price {
    Fixed(u32),
    Hourly { rate: u32, hours: u32 },
}

impl Price {
    fn total(&self) -> u32 {
        match self {
            Price::Fixed(cents) => *cents,
            Price::Hourly { rate, hours } => rate * hours,
        }
    }
}

// Open, foreign set (the serde shape, std-only mirror): many producers drive
// one operation. A new format touches no visitor; a new operation touches no
// producer.
trait Visitor {
    fn visit_number(&mut self, value: i64);
    fn visit_text(&mut self, text: &str);
}

fn from_hash_prefixed(input: &str, visitor: &mut dyn Visitor) {
    match input.strip_prefix('#') {
        Some(digits) => visitor.visit_number(digits.parse().unwrap_or(0)),
        None => visitor.visit_text(input),
    }
}

fn from_quoted(input: &str, visitor: &mut dyn Visitor) {
    match input.strip_prefix('"').and_then(|s| s.strip_suffix('"')) {
        Some(inner) => visitor.visit_text(inner),
        None => visitor.visit_number(input.parse().unwrap_or(0)),
    }
}

struct Describe {
    out: String,
}

impl Visitor for Describe {
    fn visit_number(&mut self, value: i64) {
        self.out.push_str(&format!("number {value}; "));
    }
    fn visit_text(&mut self, text: &str) {
        self.out.push_str(&format!("text {text}; "));
    }
}

fn main() {
    assert_eq!(Price::Fixed(1_000).total(), 1_000);
    assert_eq!(Price::Hourly { rate: 50, hours: 3 }.total(), 150);

    let mut describe = Describe { out: String::new() };
    from_hash_prefixed("#42", &mut describe);
    from_quoted("\"hi\"", &mut describe);
    assert_eq!(describe.out, "number 42; text hi; ");
    println!("{}", describe.out.trim_end());
}
```

## Non-idiomatic

```rust
// Visitor ceremony applied to a set this crate owns end to end.
enum Price {
    Fixed(u32),
    Hourly { rate: u32, hours: u32 },
}

trait Visitor {
    fn visit_fixed(&mut self, cents: u32);
    fn visit_hourly(&mut self, rate: u32, hours: u32);
}

impl Price {
    fn accept(&self, visitor: &mut dyn Visitor) {
        match self {
            Price::Fixed(cents) => visitor.visit_fixed(*cents),
            Price::Hourly { rate, hours } => visitor.visit_hourly(*rate, *hours),
        }
    }
}

struct Total {
    value: u32,
}

impl Visitor for Total {
    fn visit_fixed(&mut self, cents: u32) {
        self.value = cents;
    }
    fn visit_hourly(&mut self, rate: u32, hours: u32) {
        self.value = rate * hours;
    }
}

fn main() {
    let mut total = Total { value: 0 };
    Price::Hourly { rate: 50, hours: 3 }.accept(&mut total);
    assert_eq!(total.value, 150);
    let mut fixed = Total { value: 0 };
    Price::Fixed(1_000).accept(&mut fixed);
    assert_eq!(fixed.value, 1_000);
    println!("total {}", total.value);
}
```

Worse: `accept` already contains the one `match` that a `fn total(&self)` would
contain — the visitor splits that dispatch across a trait and one method per
visitor, crosses a `&mut dyn` boundary to call it, and because `visit_*` cannot
return the answer it parks the result in visitor state (`Total.value`). The
operation gained nothing: no producer here is foreign, no variant set is open.
The DPBP ch2 calculator is the counter-example sitting in the same book series:
`Operand`/`Operator` enums with inherent `evaluate`/`apply` methods doing
`match` — operations and data grow together, and the compiler enumerates the
sites. The DPBP ch8 visitor shows where the ceremony collapses: `optimize` and
`validate` pick the concrete node with an
`as_any().downcast_ref::<NumberExpression>()` ladder instead of a match.

Fair to the other side, per the two pattern books: when the element producers
are not yours — every serde format drives one `Visitor`, a plugin tree hands you
`dyn` nodes you cannot enumerate — `match` has nothing to be exhaustive over,
and accept-driven traversal is how core and extension compile without each
other. That is the open/foreign test, not a taste for classes.

## Related

- [match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md) — the default rendering on owned sets
- [avoid-downcasting-trait-objects](avoid-downcasting-trait-objects.md) — what accept-based Visitor degenerates to
  on a closed set
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — `&mut dyn Visitor` requires it to stay
  object-safe
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — the same open/closed
  decision one level up
- [seal-traits-for-controlled-extension](seal-traits-for-controlled-extension.md) — saying out loud that a set is
  closed
- [rebuild-structures-with-fold-trait](rebuild-structures-with-fold-trait.md) — fold when the walk must produce a new
  structure
- [render-composite-as-trait-object-tree](render-composite-as-trait-object-tree.md) — the tree shape where Visitor keeps
  its value
- [render-observer-as-closure-or-trait-bus](render-observer-as-closure-or-trait-bus.md) — notifications by callback
  instead of traversal

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- patterns — src/patterns/behavioural/visitor.md: Visitor over heterogeneous
  data, stateful visitors, "If data is homogeneous, you can use an iterator-like
  pattern"; the AST example's work happens in `match *e` inside `visit_expr`;
  discussion recommends noop default methods and shared `walk_*`
- design-patterns-rust — behavioral/visitor/README.md: serde's data model as the
  living Visitor — "`Visitor` should be implemented for a deserializable type"
  and is "passed to a `Deserializer` … which accepts and drives the `Visitor`"
- Design-Patterns-and-Best-Practices-in-Rust —
  ch8/correct-calculator/src/visitor.rs: accept-based `Visitable` requiring
  `as_any`, and the `downcast_ref` ladders in `OptimizationVisitor::optimize`
  and `ValidationVisitor::validate`
- Design-Patterns-and-Best-Practices-in-Rust —
  ch2/not_so_bad_calculator/src/main.rs: `Operand`/`Operator` enums with
  inherent `evaluate`/`apply`/`precedence` methods — `match` as the
  operations-growth mechanism
