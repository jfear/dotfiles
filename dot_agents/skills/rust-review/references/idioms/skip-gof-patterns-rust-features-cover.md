<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/skip-gof-patterns-rust-features-cover.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Drop the GoF pattern scaffold a Rust feature already covers

> TL;DR: before writing pattern-named machinery, name the language feature that
> carries the intent — traits, enums, closures, iterators, `Drop`; keep the
> vocabulary for review, drop the ceremony from the code.

## Use when / avoid when

Use (drop the scaffold) when:

- You are defining `trait SomeStrategy` plus a boxed `Context` and the type
  names come from the Gang of Four (GoF) pattern book, not the domain: the
  upstream patterns chapter's own example is "there is no need for the strategy
  pattern in Rust because we can just use traits".
- The machinery answers a future requirement no caller pays for today — YAGNI,
  quoted in the same chapter: "The best code I ever wrote was code I never
  wrote."
- A bare `match`, one closure parameter, or one trait impl already expresses the
  variability, and the pattern adds only indirection and role-named types.

Avoid (keep the pattern, and its name) when:

- The vocabulary is doing the work: the same chapter calls patterns "a great way
  to describe the culture of a programming language" and "a great way to share
  intermediate and advanced level knowledge" — name the pattern in prose,
  reviews, and docs while the code stays domain-shaped.
- The extension point is real (plugin APIs, downstream implementors): then the
  trait-object scaffold is the requirement, and skipping it "because Rust" is
  the same mistake mirrored ([render-strategy-as-trait-or-closure](render-strategy-as-trait-or-closure.md)).

## Idiomatic

```rust
// The need: two report formats. The feature: an enum whose variants carry
// their own data. No Strategy trait, no boxed context; the closed choice
// already lives in the type system.
enum Format {
    Text,
    Json { pretty: bool },
}

impl Format {
    fn render(&self, key: &str, value: u32) -> String {
        match self {
            Format::Text => format!("{key}={value}"),
            Format::Json { pretty } => {
                if *pretty {
                    format!("{{\n  \"{key}\": {value}\n}}")
                } else {
                    format!("{{\"{key}\": {value}}}")
                }
            }
        }
    }
}

fn main() {
    assert_eq!(Format::Text.render("one", 1), "one=1");
    assert_eq!(Format::Json { pretty: false }.render("one", 1), "{\"one\": 1}");
    println!("the enum is the variability, minus the ceremony");
}
```

## Non-idiomatic

```rust
// Names taken straight from the pattern book: `Context`, `Strategy`,
// `ConcreteStrategy*`. The domain concept (report format) disappears.
trait Strategy {
    fn do_algorithm(&self, key: &str, value: u32) -> String;
}

struct ConcreteStrategyA;
struct ConcreteStrategyB;

impl Strategy for ConcreteStrategyA {
    fn do_algorithm(&self, key: &str, value: u32) -> String {
        format!("{key}={value}")
    }
}

impl Strategy for ConcreteStrategyB {
    fn do_algorithm(&self, key: &str, value: u32) -> String {
        format!(r#"{{"{key}": {value}}}"#)
    }
}

struct Context {
    strategy: Box<dyn Strategy>,
}

impl Context {
    fn set_strategy(&mut self, strategy: Box<dyn Strategy>) {
        self.strategy = strategy;
    }
    fn run(&self, key: &str, value: u32) -> String {
        self.strategy.do_algorithm(key, value)
    }
}

fn main() {
    let mut context = Context {
        strategy: Box::new(ConcreteStrategyA),
    };
    assert_eq!(context.run("one", 1), "one=1");
    context.set_strategy(Box::new(ConcreteStrategyB));
    assert_eq!(context.run("one", 1), r#"{"one": 1}"#);
    println!("same output, eight more items and one allocation per choice");
}
```

Worse: eight items — a trait, two unit structs, two impls, `Context` with its
impl and setter — plus a heap allocation per strategy, where one enum and one
`match` said everything. Nothing is extensible here (both strategies are named
in `main`), so `set_strategy` guards a door nobody walks through: exactly the
"unnecessary complexity" the chapter warns patterns add "if overused". The
reader also loses the domain: `ConcreteStrategyB` must be decoded as "the JSON
one", while `Format::Json { pretty }` is self-documenting and keeps its data
next to its name.

Both positions in this note come from one chapter, and both survive: the
sentence indicts overuse and named ceremony, not vocabulary — "they are a great
way to share intermediate and advanced level knowledge about a programming
language". The reading that keeps both: reach for the feature first (traits,
enums, closures, iterators, `Drop` — "the features of Rust allow us to throw out
many patterns"), and spend the pattern's name where it communicates, not where
it allocates. The feature list is the chapter's generalization; its own worked
example is exactly Strategy-collapsed-into-traits.

## Related

- [render-strategy-as-trait-or-closure](render-strategy-as-trait-or-closure.md) — when the extension point is real,
  the shape this note's rule still permits
- [prefer-enum-state-machines-over-state-objects](prefer-enum-state-machines-over-state-objects.md) — same move for State: enum
  over state-object classes
- [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) — a plain function where
  Factory Method would be ceremony
- [release-resources-in-drop](release-resources-in-drop.md) — RAII: cleanup "patterns" the language runs for
  you
- [implement-std-iterator-trait](implement-std-iterator-trait.md) — traversal vocabulary std already owns
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — the open/closed test that
  decides whether scaffolding earns its keep
- [use-builder-for-complex-construction](use-builder-for-complex-construction.md) — YAGNI's mirror: builders pay off
  only when construction is genuinely complex

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/patterns/index.md: both positions in one chapter — patterns as
  "a great way to describe the culture of a programming language" and to "share
  intermediate and advanced level knowledge", "If overused, design patterns can
  add unnecessary complexity to programs", and the YAGNI section: "the features
  of Rust allow us to throw out many patterns", "there is no need for the
  strategy pattern in Rust because we can just use traits"
