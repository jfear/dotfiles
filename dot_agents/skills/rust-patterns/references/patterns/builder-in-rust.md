<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/builder-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Builder in Rust — thrives: the consuming builder is Rust's answer to named and optional arguments

> TL;DR: far from being eaten, Builder is the most-used creational pattern in
> Rust — accumulating `Option` fields with by-value setters and a terminal
> `build(self)` that validates, so the product type only ever holds valid values
> — while GoF's multi-implementation form, a separate `Director` driving several
> builders, shrinks to a niche.

## The pattern (OOP origin)

### Intent

Separate the construction of a complex object from its representation so that
the same construction process can create different representations.[^1]

### Motivation

A constructor with ten parameters invites placeholder arguments, telescoping
overloads, and objects that are invalid until someone remembers the second half
of initialization. GoF's answer splits construction into steps: a `Builder`
interface declares `buildPartA/B/C`, a `Director` invokes them in the right
order, and each `ConcreteBuilder` assembles its own product — one script, many
products.[^1]

### Structure

```text
             +---------------+  constructs stepwise
             |   Director    |------------------------------------+
             +---------------+                                    v
                                                    +--------------------------+
                                                    |   Builder  («interface») |
                                                    | + buildPartA()           |
                                                    | + buildPartB()           |
                                                    | + getResult(): Product   |
                                                    +--------------------------+
                                                        ^                ^
                                            +-----------+--+    +---------+--------+
                                            |ConcreteBuilder1|  |ConcreteBuilder2  |
                                            +----------------+  +------------------+
                                                  |                  | assembles
                                                  v                  v
                                             +--------+         +--------+
                                             |Product1|         |Product2|
                                             +--------+         +--------+
```

### Consequences

It gave fine-grained control over a multi-stage process, kept construction code
out of the product, and allowed genuinely different products from the same call
sequence. Costs: a parallel class hierarchy even for objects with three fields,
and GoF's own caveat that products too different from each other share no
builder interface worth having.[^1]

## The Rust rendering

Rust keeps the step-by-step accumulation but drops the Director and the builder
*trait* for the common case: the call chain itself is the script a Director used
to drive. What replaces them is a convention so widely used it reads as language
syntax: a `Foo::builder()` entry point returns a builder struct of `Option`
fields; each setter consumes and returns `self` so values move through the
chain; the terminal `build(self)` checks the required parts and yields
`Result<Foo, E>` — invalid `Foo` values never exist.[^2] The Community book's
page spells out the same parts: the `builder` method exists "to help users to
discover the builder", setters return the builder "by value", and because
`build` consumes it, a builder can also sit around as a template for
constructing many objects.[^2]

```rust,warn
#[derive(Debug, PartialEq)]
struct AlignRun {
    reference: String,
    threads: usize,
    min_mapq: u8,
}

#[derive(Default)]
struct AlignRunBuilder {
    reference: Option<String>, // required: build fails while it is None
    threads: Option<usize>,    // optional: build substitutes a default
    min_mapq: Option<u8>,
}

impl AlignRun {
    // One discoverable entry point; the builder type stays an
    // implementation detail of construction.
    fn builder() -> AlignRunBuilder {
        AlignRunBuilder::default()
    }
}

impl AlignRunBuilder {
    // By-value setters: the chain moves the builder along, so a
    // half-configured one cannot be reused by accident.
    fn reference(mut self, reference: &str) -> Self {
        self.reference = Some(reference.to_string());
        self
    }

    fn threads(mut self, n: usize) -> Self {
        self.threads = Some(n);
        self
    }

    fn min_mapq(mut self, q: u8) -> Self {
        self.min_mapq = Some(q);
        self
    }

    // The gate: required parts checked, defaults applied; AlignRun
    // is valid by construction from here on.
    fn build(self) -> Result<AlignRun, String> {
        let reference = self.reference.ok_or("reference is required")?;
        Ok(AlignRun {
            reference,
            threads: self.threads.unwrap_or(4),
            min_mapq: self.min_mapq.unwrap_or(20),
        })
    }
}

fn main() {
    // Missing required part: caught at runtime at the gate, not as a
    // silently half-built run.
    assert!(AlignRun::builder().build().is_err());

    let run = AlignRun::builder()
        .reference("GRCh38")
        .min_mapq(30)
        .build()
        .expect("valid");
    assert_eq!(run.threads, 4); // default applied at build
    assert_eq!(run.min_mapq, 30);

    let tuned = AlignRun::builder()
        .threads(16)
        .reference("GRCh38")
        .build()
        .expect("valid");
    assert_eq!(tuned.threads, 16);
    assert_eq!(tuned.min_mapq, 20);
    println!("{run:?} / {tuned:?}");
}
```

Two refinements keep the same skeleton. A step that can fail validates
immediately by returning `Result<Self, String>` — the Williams calculator's
`ExpressionBuilder` closes a parenthesis only if one is open, and its `build`
still checks the whole expression at the end.[^3] And when the *sequence itself*
is the invariant, a typestate builder (one whose type parameter encodes the
current stage) makes calling `build()` before `set_source()` fail to compile
(see [typestate-in-rust](typestate-in-rust.md); the rule-level form is
[encode-typestate-in-generic-parameter](../../../rust-review/references/idioms/encode-typestate-in-generic-parameter.md)).

The GoF multi-product form — one build trait, different concrete builders — is
what Rendering.Guru still demonstrates (a `Builder` trait assembles either a car
or a car manual), and it warns against confusing the pattern with the **fluent
interface** idiom: `Car::default().places(5).gas(30)` chains nicely but has no
separate builder product; the everyday Rust "builder" is mostly fluent
construction with a validation gate, and the full GoF shape only appears when
representations genuinely diverge.[^4]

## When it earns its keep

- Three or more construction parameters, most optional — or any required
  invariant the type alone cannot express before the value exists.
- Public API: a builder lets the struct gain fields while call sites keep
  compiling — the Community book lists exactly this backwards-compatibility
  win.[^2]
- Construction with side effects or multi-stage validation, where "don't
  construct it" beats "construct it and check later".
- Genuinely different products from one assembly sequence — the surviving
  GoF/Director case, rare outside code generators and emitters.

## When the language ate it

One or two options do not need a builder: Rust's struct literal already names
fields, and `Default` plus functional update fills the rest. The overload
machinery GoF built the pattern to escape never existed here.

```rust
struct QcOptions {
    min_read_len: u16,
    min_base_qual: u8,
    keep_dups: bool,
}

impl Default for QcOptions {
    fn default() -> Self {
        QcOptions {
            min_read_len: 50,
            min_base_qual: 20,
            keep_dups: false,
        }
    }
}

fn main() {
    // Named fields + functional update: for two optional overrides the
    // struct literal is the builder.
    let opts = QcOptions {
        min_read_len: 100,
        ..Default::default()
    };
    assert_eq!(opts.min_read_len, 100);
    assert_eq!(opts.min_base_qual, 20);
    println!("struct update: no builder type until the fields get opinions");
}
```

## Related

- [use-builder-for-complex-construction](../../../rust-review/references/idioms/use-builder-for-complex-construction.md) — the agent-rule version: when
  construction earns a builder at all
- [builder-setters-consume-self](../../../rust-review/references/idioms/builder-setters-consume-self.md) — by-value setters vs `&mut self` templates,
  spelled out
- [hide-builder-constructor-behind-type-builder](../../../rust-review/references/idioms/hide-builder-constructor-behind-type-builder.md) — why the entry point is
  `Foo::builder()`
- [model-optional-arguments-with-builders-or-options](../../../rust-review/references/idioms/model-optional-arguments-with-builders-or-options.md) — one `Option` param vs
  a builder, the arity cut
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — the meta-question this pattern
  answers "no" to

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, Director motivation, consequences.)

[^2]: rust-unofficial. *Patterns* — "Builder": `Foo::builder()` for
    discoverability, by-value setters, `build(self)` consuming the builder
    (enough to build many `Foo`s from one template), and the field-addition
    backwards-compatibility advantage:
    <https://rust-unofficial.github.io/patterns/patterns/creational/builder.html>
    (MPL-2.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch5 — the
    `ExpressionBuilder` whose `close_paren` returns `Result<Self, String>` and
    whose `build` validates parenthesis balance and token structure; repo (MIT),
    idea adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust/blob/main/ch5/correct-calculator/src/builder.rs>.

[^4]: RefactoringGuru/design-patterns-rust — `creational/builder` README: the
    shared-`Builder`-trait car/car-manual example and the explicit note that
    Builder is not the same as the fluent-interface idiom:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/creational/builder>
    — ideas paraphrased only (CC BY-NC-ND 4.0).
