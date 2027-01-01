<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/factory-method-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Factory Method in Rust — a trait method replaces the subclass; a plain function or enum eats the rest

> TL;DR: the pattern survives exactly where a framework must create types it
> cannot see — as a required creation hook under a default algorithm written
> once in a trait — but Rust has no constructors to defer, so single-shot
> creation choices need no pattern at all.

## The pattern (OOP origin)

### Intent

Define an interface for creating one product, but let subclasses decide which
class to instantiate; Factory Method lets a class defer instantiation to its
subclasses.[^1]

### Motivation

A framework operates on objects it must also create, but the framework author
cannot know the concrete types its users will introduce. GoF's maze example
builds a `MazeGame` whose `createMaze`/`createRoom`/`createWall` factory methods
the game algorithm calls in a fixed order; subclassing the game swaps in
`MagicMaze` or `ColoredRoom` without touching the algorithm.[^1] The rest of the
Creator's code depends only on the `Product` interface, so the product family
stays open for extension while the flow stays written once.

### Structure

```text
     Creator («abstract»)                Product («interface»)
   +--------------------------+        +------------------+
   | + factoryMethod():Product|·······>| + operation()    |
   | + anOperation()          |        +------------------+
   +--------------------------+               ^
        ^    anOperation() calls              | implements
        |    factoryMethod(), then uses       |
        |    Product through its interface    |
   +--------------------------+     +---------------------+
   | ConcreteCreator          |     | ConcreteProduct     |
   | + factoryMethod()        |     +---------------------+
   |     -> new ConcreteProduct|
   +--------------------------+
```

### Consequences

It bought the framework/extender split: product choice is localized in one
method, and new products arrive as new subclasses with the algorithm untouched.
It cost an extra class hierarchy whose only job is creation — GoF themselves
note the "paradox" that factory methods are called on `Creator`, not on
products, and recommend a *parameterized* factory method (one method, a string
argument) when creating whole hierarchies of creators is too much.[^1] In
Java-classic code that cost is real: you must subclass a type merely to change
what it news up.

## The Rust rendering

Subclassing does not exist, so the deferral point moves from the class hierarchy
to a trait. The split that carries over is precise: **the flow that consumes the
product is a default trait method written once; product creation is the one
required method every impl overrides**.[^2] Rendering.Guru's Rust adaptation
keeps the GoF `Dialog`/`Button` example in exactly this shape: the creator trait
declares `create_button` returning `Box<dyn Button>`, and the rendering
algorithm is written once against it while `WindowsGui` and `HtmlGui` supply
different impls.[^2] Below the same roles play out in a sequencing context: the
read-processing flow is written once, and each impl supplies its own filter.

```rust,warn
// The Product interface: everything the algorithm is allowed to know.
trait ReadFilter {
    fn describe(&self) -> String;
}

struct PolyATrimmer;
struct AdapterClipper;

impl ReadFilter for PolyATrimmer {
    fn describe(&self) -> String {
        String::from("poly-A trimmer")
    }
}

impl ReadFilter for AdapterClipper {
    fn describe(&self) -> String {
        String::from("adapter clipper")
    }
}

// The Creator: the algorithm is a default method written once; creating
// the product is the single required hook. `impl` replaces subclassing.
trait Pipeline {
    fn create_filter(&self) -> Box<dyn ReadFilter>;

    fn run(&self) -> String {
        let filter = self.create_filter();
        format!("pipeline applies: {}", filter.describe())
    }
}

struct RnaPipeline;
struct DnaPipeline;

impl Pipeline for RnaPipeline {
    fn create_filter(&self) -> Box<dyn ReadFilter> {
        Box::new(PolyATrimmer)
    }
}

impl Pipeline for DnaPipeline {
    fn create_filter(&self) -> Box<dyn ReadFilter> {
        Box::new(AdapterClipper)
    }
}

fn main() {
    let pipelines: Vec<Box<dyn Pipeline>> =
        vec![Box::new(RnaPipeline), Box::new(DnaPipeline)];
    let out: Vec<String> = pipelines.iter().map(|p| p.run()).collect();
    assert_eq!(out[0], "pipeline applies: poly-A trimmer");
    assert_eq!(out[1], "pipeline applies: adapter clipper");
    println!("{}", out.join(" | "));
}
```

The second shape answers "must the consumer know the concrete product at compile
time?". Returning `Box<dyn Product>` keeps the set open (anyone can impl
`Pipeline` later) at the price of a vtable (the runtime dispatch table) and a
heap allocation; an **associated product type** binds each impl to one concrete
product, so generic callers are specialized per concrete product and need
neither box nor vtable — the same choice Factory Method faces as dynamic vs
static dispatch in the adaptation:[^2]

```rust,warn
trait Assembler {
    fn name(&self) -> &'static str;
}

struct RnaAssembler;
struct DnaAssembler;

impl Assembler for RnaAssembler {
    fn name(&self) -> &'static str {
        "transcriptome assembler"
    }
}

impl Assembler for DnaAssembler {
    fn name(&self) -> &'static str {
        "genome assembler"
    }
}

// Same hook structure, associated type instead of a box: each Workflow
// hands out one concrete product, and generic callers monomorphize.
trait Workflow {
    type A: Assembler;

    fn create(&self) -> Self::A;

    fn describe(&self) -> String {
        format!("workflow uses {}", self.create().name())
    }
}

struct RnaWorkflow;
struct DnaWorkflow;

impl Workflow for RnaWorkflow {
    type A = RnaAssembler;

    fn create(&self) -> RnaAssembler {
        RnaAssembler
    }
}

impl Workflow for DnaWorkflow {
    type A = DnaAssembler;

    fn create(&self) -> DnaAssembler {
        DnaAssembler
    }
}

fn describe_all<W: Workflow>(w: &W) -> String {
    w.describe()
}

fn main() {
    assert_eq!(describe_all(&RnaWorkflow), "workflow uses transcriptome assembler");
    assert_eq!(describe_all(&DnaWorkflow), "workflow uses genome assembler");
    println!("associated product type: no vtable, product fixed per impl");
}
```

Why this shape: traits replaced implementation inheritance, so the "algorithm in
the superclass" survives only as a *default method*, and the only deferral a
trait can express is a required method the impl fills in. That is the whole
pattern re-expressed in Rust's vocabulary — see
[factory-method-as-default-trait-method](../../../rust-review/references/idioms/factory-method-as-default-trait-method.md) for the rule-level version.

## When it earns its keep

- A plugin or framework seam: downstream crates impl your trait, so the creation
  point must be a method the framework calls on types it has never seen. No enum
  or plain function can extend across a crate boundary that way.
- Tests swap fakes for the product: `impl Pipeline for TestPipeline` returns a
  recording filter while `run()` (the flow under test) stays untouched.
- The creation *order* matters (the algorithm decides when to create; the impl
  decides what) — that separation is the pattern's residual value.

## When the language ate it

Rust throws out constructors, and with them the premise that creation is a
language-level hook a subclass must override: an associated function `new` is
already a user-defined static creation method, chosen by convention, not
syntax.[^3] The Community book states the same idiom plainly: Rust "does not
have constructors as a language construct", `new` is just a conventional
associated function.[^4] So the everyday cases collapse:

- **The product choice is a value** (a config string, a CLI flag): one plain
  function with a conditional returning an enum or `Box<dyn Trait>` — the simple
  factory — is the whole mechanism; a Creator trait re-wraps the same `if` in
  ceremony.[^2]
- **The product set is closed** (all variants known in one crate): an enum with
  the variants as products; the `match` is the factory.

```rust
enum Library {
    SingleEnd,
    PairedEnd,
}

// The product choice is data, so the choice point is one function, not a
// hierarchy of creators: this is the whole pattern once subclasses are gone.
fn pipeline_for(library: Library) -> &'static str {
    match library {
        Library::SingleEnd => "single-end pipeline",
        Library::PairedEnd => "paired-end pipeline",
    }
}

fn main() {
    assert_eq!(pipeline_for(Library::SingleEnd), "single-end pipeline");
    assert_eq!(pipeline_for(Library::PairedEnd), "paired-end pipeline");
    println!("no Creator: the enum variant is the subclass");
}
```

## Related

- [factory-method-as-default-trait-method](../../../rust-review/references/idioms/factory-method-as-default-trait-method.md) — the agent-rule version of the
  hook shape
- [simple-factory-function-returns-enum-or-dyn](../../../rust-review/references/idioms/simple-factory-function-returns-enum-or-dyn.md) — the runtime-value case the
  trait is ceremony for
- [abstract-factory-in-rust](abstract-factory-in-rust.md) — the sibling that creates whole families, not
  one product
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — the prior question: name the
  feature before naming the pattern
- [abstract-factory-via-associated-types](../../../rust-review/references/idioms/abstract-factory-via-associated-types.md) — associated-type dispatch spelled
  out as a rule

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, maze motivation, parameterized factory method.)

[^2]: RefactoringGuru/design-patterns-rust — `creational/factory-method` (trait
    hook + default algorithm, generic vs `Box<dyn>` dispatch) and
    `creational/simple-factory` (plain function with a conditional):
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/creational>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: RefactoringGuru/design-patterns-rust — `creational/static-creation-method`
    README: constructors are "thrown away" in Rust; what OOP calls a static
    creation method is an ordinary associated function (`new`, `default`):
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/creational/static-creation-method>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^4]: rust-unofficial. *Patterns* — "Constructors" idiom: "Rust does not have
    constructors as a language construct"; the convention is an associated
    function `new`, with `Default` for zero-argument construction:
    <https://rust-unofficial.github.io/patterns/idioms/ctor.html> (MPL-2.0).
