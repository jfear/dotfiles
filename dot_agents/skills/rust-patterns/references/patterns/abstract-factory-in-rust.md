<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/abstract-factory-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Abstract Factory in Rust — nearly intact: associated types make the product family a compile-time guarantee

> TL;DR: the pattern transfers almost unchanged — one factory trait whose
> associated types tie a product family together, so mixing families fails to
> compile — and only the runtime-selected family needs the erased (`dyn`) boxed
> second shape.

## The pattern (OOP origin)

### Intent

Provide an interface for creating families of related or dependent objects
without specifying their concrete classes.[^1]

### Motivation

A GUI toolkit sells buttons *and* checkboxes that must come from the same
platform theme: a Windows dialog that accidentally mixes in a macOS checkbox is
a bug the type system should refuse. Abstract Factory declares one
`createButton`, one `createCheckbox`, etc. on a single factory interface; a
`WindowsGUI` factory produces the Windows family, a `MacOSGUI` factory the Mac
family, and client code is written once against the interface.[^1] Where Factory
Method creates *one* product, Abstract Factory is a factory *of* factories — GoF
notes its instances are usually Singleton and that it is the creational backbone
of many toolkits.[^1]

### Structure

```text
      AbstractFactory («interface»)          ProductA / ProductB («interface»)
   +-----------------------------+         +-----------------+  +-----------------+
   | + createProductA(): ProductA|········>| ProductA        |  | ProductB        |
   | + createProductB(): ProductB|········ +-----------------+  +-----------------+
   +-----------------------------+                  ^                   ^
             ^     client codes only against        |                   |
             |     these two interfaces             |                   |
   +-----------------------------+     +---------------------+  +---------------------+
   | ConcreteFactory1            |     | ConcreteProductA1   |  | ConcreteProductB1   |
   | + createProductA() / (B)    |     +---------------------+  +---------------------+
   +-----------------------------+
   | ConcreteFactory2            |     | ConcreteProductA2   |  | ConcreteProductB2   |
   +-----------------------------+     +---------------------+  +---------------------+
```

### Consequences

It enforced family consistency by construction and localized a whole platform
implementation in one object; swapping themes is passing a different factory.
The known cost: adding a *new kind of product* means touching the factory
interface and every concrete factory — open for new families, closed to new
products. The OOP machinery leaned on singletons and casts; Rust removes both.

## The Rust rendering

The adaptation is strikingly direct: the factory becomes a trait with **one
associated type per product**, each constrained to the product trait, and one
creation method per associated type. Because a single `impl` fixes all
associated types at once, a caller *cannot* mix products from different families
— the consistency GoF enforced by discipline is now a type check.[^2] [^3] The
generic client monomorphizes (one specialized copy per concrete factory): no
vtable (the runtime method-dispatch table), no allocation, no casts.

```rust,warn
// The product interfaces: a record reader and the index that agrees with it.
trait Record {
    fn describe(&self) -> String;
}

trait Index {
    fn lookup(&self, locus: &str) -> String;
}

struct PlainRecord;
struct PlainIndex;
struct IndexedRecord;
struct IndexedIndex;

impl Record for PlainRecord {
    fn describe(&self) -> String {
        String::from("plain record")
    }
}

impl Index for PlainIndex {
    fn lookup(&self, locus: &str) -> String {
        format!("linear scan for {locus}")
    }
}

impl Record for IndexedRecord {
    fn describe(&self) -> String {
        String::from("indexed record")
    }
}

impl Index for IndexedIndex {
    fn lookup(&self, locus: &str) -> String {
        format!("B-tree hit for {locus}")
    }
}

// The Abstract Factory: associated types tie the family together. One impl
// picks ONE Record and ONE Index; pairing a reader with the wrong index is
// not expressible.
trait SeqFactory {
    type R: Record;
    type I: Index;

    fn create_record(&self) -> Self::R;
    fn create_index(&self) -> Self::I;
}

struct PlainFactory;
struct IndexedFactory;

impl SeqFactory for PlainFactory {
    type R = PlainRecord;
    type I = PlainIndex;

    fn create_record(&self) -> PlainRecord {
        PlainRecord
    }

    fn create_index(&self) -> PlainIndex {
        PlainIndex
    }
}

impl SeqFactory for IndexedFactory {
    type R = IndexedRecord;
    type I = IndexedIndex;

    fn create_record(&self) -> IndexedRecord {
        IndexedRecord
    }

    fn create_index(&self) -> IndexedIndex {
        IndexedIndex
    }
}

// The client, written once against the factory interface only.
fn read_stack<F: SeqFactory>(factory: &F) -> Vec<String> {
    vec![
        factory.create_record().describe(),
        factory.create_index().lookup("chr1:100-200"),
    ]
}

fn main() {
    assert_eq!(
        read_stack(&PlainFactory),
        ["plain record", "linear scan for chr1:100-200"]
    );
    assert_eq!(
        read_stack(&IndexedFactory),
        ["indexed record", "B-tree hit for chr1:100-200"]
    );
    println!("one impl, one family: mixing fails to compile");
}
```

The associated types buy static dispatch — and cost it back exactly when the
pattern's own motivation (choose the family at *runtime*) applies. A trait whose
methods return associated types is not dyn-compatible — it cannot be used behind
`dyn` — so a runtime-selected family erases differently: a second trait whose
methods return `Box<dyn Record>` / `Box<dyn Index>` directly. Rendering.Guru
ships both apps side by side for precisely this reason — generics for the static
client, boxed trait objects when the concrete factory is only known at
runtime.[^2]

```rust,ignore
trait Record {
    fn describe(&self) -> String;
}

trait SeqFactory {
    type R: Record;

    fn create_record(&self) -> Self::R;
}

struct PlainRecord;

impl Record for PlainRecord {
    fn describe(&self) -> String {
        String::from("plain record")
    }
}

struct PlainFactory;

impl SeqFactory for PlainFactory {
    type R = PlainRecord;

    fn create_record(&self) -> PlainRecord {
        PlainRecord
    }
}

fn main() {
    // Runtime-selected family: `dyn` over the associated-type trait —
    // the compiler refuses, because the product type is unresolved.
    // fails: the value of the associated type `R` in `SeqFactory` must be specified
    let _f: Box<dyn SeqFactory> = Box::new(PlainFactory);
}
```

The runtime shape instead hands out boxes from the start (returning
`Box<dyn Record>`), losing the family type-level link in exchange for one `dyn`
pointer to the factory:

```rust,warn
trait Record {
    fn describe(&self) -> String;
}

trait Index {
    fn lookup(&self, locus: &str) -> String;
}

struct IndexedRecord;
struct IndexedIndex;

impl Record for IndexedRecord {
    fn describe(&self) -> String {
        String::from("indexed record")
    }
}

impl Index for IndexedIndex {
    fn lookup(&self, locus: &str) -> String {
        format!("B-tree hit for {locus}")
    }
}

// The erased factory: family consistency is back to being the impl's
// promise, and every product costs a box — the price of choosing the
// factory at runtime.
trait DynSeqFactory {
    fn create_record(&self) -> Box<dyn Record>;
    fn create_index(&self) -> Box<dyn Index>;
}

struct IndexedFactory;

impl DynSeqFactory for IndexedFactory {
    fn create_record(&self) -> Box<dyn Record> {
        Box::new(IndexedRecord)
    }

    fn create_index(&self) -> Box<dyn Index> {
        Box::new(IndexedIndex)
    }
}

fn pick(use_index: bool) -> Box<dyn DynSeqFactory> {
    // in real code: match on the file extension, the config, a plugin
    // registry; both arms would name different factories
    if use_index {
        Box::new(IndexedFactory)
    } else {
        Box::new(IndexedFactory)
    }
}

fn main() {
    let factory = pick(true);
    assert_eq!(factory.create_record().describe(), "indexed record");
    assert_eq!(
        factory.create_index().lookup("chr1:100-200"),
        "B-tree hit for chr1:100-200"
    );
    println!("dyn factory: one pointer to the family, boxes for products");
}
```

## When it earns its keep

- More than one product kind must vary together: two or three product traits
  whose combinations are meaningful only along family lines (themes, storage
  backends, wire protocols). With one product kind, use
  [factory-method-in-rust](factory-method-in-rust.md) instead.
- The client is generic (a component, a serialization layer) and should pay no
  vtable — associated types make that the default.
- Plugin registries that hand out a whole backend: return
  `Box<dyn DynSeqFactory>` and accept the boxed shape only at that seam.

## When the language ate it

Partially — and the residue is worth naming. The GoF singleton factory instance
is gone: Rust factories are zero-sized structs passed by value, no `getInstance`
needed. The cast-everything ceremony is gone: trait objects and associated types
are the casts. What survives the language's attacks is the *family consistency*
guarantee, which Rust actually strengthens (associated types) rather than
weakens. The collapse case is a closed product set in one crate: an enum of
families with match arms is simpler than two traits — the same verdict Factory
Method reaches for closed sets.

## Related

- [abstract-factory-via-associated-types](../../../rust-review/references/idioms/abstract-factory-via-associated-types.md) — the agent-rule version: families
  as one trait with associated types
- [factory-method-in-rust](factory-method-in-rust.md) — the one-product sibling, and its enum collapse
- [simple-factory-function-returns-enum-or-dyn](../../../rust-review/references/idioms/simple-factory-function-returns-enum-or-dyn.md) — when the choice is a runtime
  value, not a type parameter
- [prefer-static-dispatch-trait-objects-when-open](../../../rust-review/references/idioms/prefer-static-dispatch-trait-objects-when-open.md) — the open/closed test
  deciding `impl Trait` vs `dyn`
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — the prior question: name the
  feature before naming the pattern

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, GUI-family motivation, open-for-families-closed-for-products
    consequence.)

[^2]: RefactoringGuru/design-patterns-rust — `creational/abstract-factory`:
    `gui` interfaces plus `windows-gui`/`macos-gui` families, the
    associated-type trait for static dispatch and the boxed
    `GuiFactoryDynamic`-style trait for runtime selection:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/creational/abstract-factory>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch5 — the
    `TokenFactory` trait with associated `Number`/`Operator` product types over
    Standard/Scientific calculator families; repo (MIT), adapted idea with
    attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust/blob/main/ch5/correct-calculator/src/factory.rs>.
