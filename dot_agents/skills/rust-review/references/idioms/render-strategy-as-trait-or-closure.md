<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/render-strategy-as-trait-or-closure.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Render Strategy as a trait bound or a stored `fn`/closure, not an abstract-class hierarchy

> TL;DR: pluggable behavior enters a Rust API as a generic bound or a stored
> `fn` pointer/closure; the Gang of Four (GoF) abstract-class-plus-subclasses
> scaffolding is what traits and function values already give you for free.

## Use when / avoid when

Use when:

- You are porting a GoF sketch and reach for an abstract base class with one
  subclass per algorithm: the Rust rendering takes `F: Formatter` at the call
  site and lets the compiler specialize per caller (the patterns book's
  `Report::generate<T: Formatter>`).
- The context must carry or swap the behavior per instance:
  design-patterns-rust's `Navigator` stores a plain `fn(from, to)` pointer, and
  a non-capturing closure coerces into the same field — no interface type
  defined at all.
- The set of algorithms is tiny and closed and you own every variant: a single
  enum with `match` is one type, zero allocation, exhaustiveness-checked
  ([simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md),
  [match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md)).

Avoid when:

- Nothing is extensible but you still box a base trait — a `Box<dyn Strategy>`
  field for two algorithms named in `main` pays an allocation and a vtable hop
  (the runtime method lookup a `dyn` trait object performs) for openness nobody
  consumes ([prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md)).
- You are transliterating the GoF "abstract class" itself: Rust has no
  subclassing, so the base trait grows an `as_any` downcast hatch for
  subclass-specific knobs ([avoid-downcasting-trait-objects](avoid-downcasting-trait-objects.md),
  [share-behavior-via-traits-not-struct-hierarchies](share-behavior-via-traits-not-struct-hierarchies.md)).

## Idiomatic

```rust
// The strategy is a capability, taken as a bound (patterns book):
trait Formatter {
    fn format(&self, key: &str, value: u32) -> String;
}

struct Text;
struct Json;

impl Formatter for Text {
    fn format(&self, key: &str, value: u32) -> String {
        format!("{key} {value}")
    }
}

impl Formatter for Json {
    fn format(&self, key: &str, value: u32) -> String {
        format!(r#"{{"{key}":"{value}"}}"#)
    }
}

fn report<F: Formatter>(formatter: &F, rows: &[(&str, u32)]) -> String {
    rows.iter()
        .map(|(k, v)| formatter.format(k, *v))
        .collect::<Vec<String>>()
        .join("\n")
}

// Or the strategy is a value the context stores (design-patterns-rust
// functional.rs): a fn pointer, no trait in sight.
struct Navigator {
    route: fn(from: &str, to: &str) -> String,
}

fn walking(from: &str, to: &str) -> String {
    format!("walk {from} -> {to}")
}

fn main() {
    let rows = [("one", 1), ("two", 2)];
    assert_eq!(report(&Text, &rows), "one 1\ntwo 2");
    assert_eq!(report(&Json, &rows), "{\"one\":\"1\"}\n{\"two\":\"2\"}");

    let nav = Navigator { route: walking };
    assert_eq!((nav.route)("Home", "Club"), "walk Home -> Club");

    let nav = Navigator {
        route: |from, to| format!("ride {from} -> {to}"),
    };
    assert_eq!((nav.route)("Home", "Club"), "ride Home -> Club");
    println!("strategy as a bound or a function value, no scaffolding");
}
```

## Non-idiomatic

```rust
use std::any::Any;

// GoF's Strategy is an abstract class whose subclasses add private knobs.
// Transliterated, the "base class" trait must grow a downcast hatch.
trait CompressionStrategy {
    fn compress(&self, data: &[u8]) -> Vec<u8>;
    fn as_any(&self) -> &dyn Any;
}

struct ZipStrategy {
    level: u8,
}

struct StoreStrategy;

impl CompressionStrategy for ZipStrategy {
    fn compress(&self, data: &[u8]) -> Vec<u8> {
        data.iter().copied().filter(|b| *b != b' ').collect()
    }
    fn as_any(&self) -> &dyn Any {
        self
    }
}

impl CompressionStrategy for StoreStrategy {
    fn compress(&self, data: &[u8]) -> Vec<u8> {
        data.to_vec()
    }
    fn as_any(&self) -> &dyn Any {
        self
    }
}

struct Compressor {
    strategy: Box<dyn CompressionStrategy>,
}

impl Compressor {
    fn set_strategy(&mut self, strategy: Box<dyn CompressionStrategy>) {
        self.strategy = strategy;
    }
    fn compress(&self, data: &[u8]) -> Vec<u8> {
        self.strategy.compress(data)
    }
    // The caller upcast away a concrete type, so it downcasts back.
    fn strategy_note(&self) -> String {
        if let Some(zip) = self.strategy.as_any().downcast_ref::<ZipStrategy>() {
            format!("zip level {}", zip.level)
        } else {
            "store".to_string()
        }
    }
}

fn main() {
    let mut compressor = Compressor {
        strategy: Box::new(ZipStrategy { level: 6 }),
    };
    assert_eq!(compressor.compress(b"t w o"), b"two");
    assert_eq!(compressor.strategy_note(), "zip level 6");
    compressor.set_strategy(Box::new(StoreStrategy));
    assert_eq!(compressor.compress(b"t w o"), b"t w o");
    assert_eq!(compressor.strategy_note(), "store");
}
```

Worse: the shape compiles, but the abstract-class assumption — subclasses may
add surface the base does not know — forced `as_any` into the "interface" and
downcast-ref at the call site, replacing the compiler's type check with a
runtime `if` on identity (see [avoid-downcasting-trait-objects](avoid-downcasting-trait-objects.md)). Each
strategy also costs three items plus a heap allocation and a vtable hop, while
the set is closed: `main` names both types. The sources push the other way — "we
don't need to use traits in order to design this pattern" (patterns), and
functions and closures "inject behavior right into the object without complex
interface definition" (design-patterns-rust).

The counter-position, fairly stated: trait-object Strategy is right when the set
is genuinely open. Design Patterns and Best Practices in Rust (DPBP) ch7's
calculator keeps `Box<dyn EvaluationStrategy>` and `Box<dyn PrecisionStrategy>`
fields on `ExpressionEvaluator` with
`set_evaluation_strategy`/`set_precision_strategy` setters, because it swaps a
recursive-descent parser for a shunting-yard one and the precision policy at
runtime. The trade-off in one place: closures and `fn` items — zero ceremony,
static dispatch at the call site, captures need `Box<dyn Fn>`; enum + `match` —
one type, data per variant, exhaustiveness, but every consumer recompiles when a
variant changes; `Box<dyn Trait>` — independent extensibility, per-call
indirection, and no return of `Self` from the trait
([keep-public-traits-object-safe](keep-public-traits-object-safe.md)).

## Related

- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — the dyn-vs-generics rule
  this note applies to pluggable algorithms
- [accept-callbacks-as-generic-fn-traits](accept-callbacks-as-generic-fn-traits.md) — the signature side: take `F: Fn…`
  bounds, not `&dyn Fn`
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — when a queue of strategies forces
  erasure (hiding the concrete types behind `dyn`)
- [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) — where the closed enum choice
  gets constructed
- [match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md) — the checking enum-as-strategy keeps
- [share-behavior-via-traits-not-struct-hierarchies](share-behavior-via-traits-not-struct-hierarchies.md) — the reflex this note's
  anti-pattern indulges
- [avoid-downcasting-trait-objects](avoid-downcasting-trait-objects.md) — the `as_any` hatch marks the
  transliteration
- [skip-gof-patterns-rust-features-cover](skip-gof-patterns-rust-features-cover.md) — the prior question: whether to
  name the pattern at all
- [render-command-objects-for-deferred-undo](render-command-objects-for-deferred-undo.md) — stored behavior again, but
  queued with undo

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- patterns — src/patterns/behavioural/strategy.md:
  `Report::generate<T: Formatter>` renders Strategy as a generic bound; the
  `Adder::add` closure example and "we don't need to use traits in order to
  design this pattern"
- design-patterns-rust — behavioral/strategy/README.md: "Functions and closures
  simplify Strategy implementation", behavior injected "without complex
  interface definition"; `iter().filter(...)` as implicit, pervasive Strategy
- design-patterns-rust — behavioral/strategy/functional.rs: `Navigator` stores a
  plain `fn(from, to)` route strategy; a non-capturing closure is passed where
  the fn pointer is expected
- Design-Patterns-and-Best-Practices-in-Rust —
  ch7/correct-calculator/src/strategy.rs: evaluation, tokenization, and
  precision as separate small traits; `ExpressionEvaluator` holds `Box<dyn …>`
  strategy fields with `set_*` methods for runtime swapping
