<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/adapter-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Adapter in Rust — fully alive and almost trivial: own the foreign value, implement your trait over it

> TL;DR: the trait system makes the classic Adapter the default fix for an
> interface mismatch — a thin local struct that owns the adaptee (the existing
> type being adapted) and implements the client's trait, converting per method;
> Rust even allows skipping the wrapper sometimes, which is the only part of the
> pattern the language eats.

## The pattern (OOP origin)

### Intent

Convert the interface of a class into another interface clients expect, so
classes with incompatible interfaces can work together.[^1]

### Motivation

A client is written against one interface — say a reporting function that
accepts anything answering `request()`. An existing class, often third-party or
legacy — the Adaptee in the Gang of Four (GoF) patterns book — offers exactly
the needed capability under different names, argument shapes, or data
conventions. Editing either side is off the table, so a converter object is
inserted: the client calls the target interface, the adapter translates and
delegates to the adaptee.[^1]

### Structure

```text
      +--------------------+          +--------------------+
      |      Client        |          |      Target        |
      |  op(t: Target)    --------->  |  + request()       |  the interface
      +--------------------+          +--------------------+  the code wants
                                             ^    interface
                       implements            |
      +------------------------------------------+
      |                Adapter                   |
      |  - adaptee: Adaptee                      |  holds the
      |  + request() { adaptee.specificReq() }   |  translation
      +------------------------------------------+
                       delegates
                       (converts)    +--------------------+
                                     |      Adaptee       |
                                     |  + specificReq()   |  right work,
                                     +--------------------+  wrong name
```

### Consequences

Neither the client nor the adaptee is touched, and adapters are composable and
testable in isolation. The cost is a permanent extra class per mismatch and one
more hop on every call; GoF also note the design tends to proliferate little
converter types once the team learns the trick.[^1]

## The Rust rendering

Rust's interfaces are traits, declared independently of every type — so the
mismatch Adapter exists to heal is exactly what `impl` was built for. The client
demands a bound (`impl Trait`, `&dyn Trait`); the adapter is any local type that
satisfies it. Design-patterns-rust's canonical shape: a client
`fn call(target: impl Target)` refuses the adaptee whose method is named
`specific_request`, so `TargetAdapter` holds the adaptee and implements
`Target`, doing the conversion inside the delegated call.[^2] Williams renders
the same pattern as a seam around a dependency: a local `ScientificOperations`
trait with adapters per backing library, so unit conversion lives in one `impl`
and no call site notices the swap.[^3]

The idiomatic shape — a local quality interface, a dependency whose quality
scores are Phred+33 ASCII bytes:

```rust,warn
// The interface this crate's code is written against.
trait QualityScores {
    fn phred(&self, i: usize) -> u8;
    fn len(&self) -> usize;

    fn mean_phred(&self) -> f64 {
        (0..self.len())
            .map(|i| f64::from(self.phred(i)))
            .sum::<f64>()
            / self.len() as f64
    }
}

// The dependency's record type: right data, wrong interface —
// its quality values are Phred+33 ASCII bytes.
struct RawFastqRecord {
    quality_bytes: Vec<u8>,
}

impl RawFastqRecord {
    fn quality_bytes(&self) -> &[u8] {
        &self.quality_bytes
    }
}

// The adapter: owns the adaptee, implements the local trait,
// converts per method (subtracts the Phred+33 offset).
struct QualityAdapter {
    record: RawFastqRecord,
}

impl QualityScores for QualityAdapter {
    fn phred(&self, i: usize) -> u8 {
        self.record.quality_bytes()[i] - b'!'
    }

    fn len(&self) -> usize {
        self.record.quality_bytes().len()
    }
}

// The client: can only accept something that is a QualityScores.
fn low_quality(scores: &impl QualityScores, cutoff: f64) -> bool {
    scores.mean_phred() < cutoff
}

fn main() {
    let raw = RawFastqRecord {
        quality_bytes: vec![b'I', b'I', b'4', b'+'], // 40, 40, 19, 10
    };

    // low_quality(&raw, 30.0);  // won't compile: not a QualityScores

    let adapted = QualityAdapter { record: raw };
    assert_eq!(adapted.phred(0), 40);
    assert_eq!(adapted.mean_phred(), 27.25);
    assert!(low_quality(&adapted, 30.0));
    println!("the adapter made a foreign shape satisfy the client's bound");
}
```

Why the rendering takes this shape: the bound is structural in the *trait*, not
nominal in a class hierarchy, so satisfying it is a local decision that touches
no upstream code. Wrapper-over-adaptee plus `impl` is the whole pattern — and it
*is* the GoF object adapter, the composition-and-delegation variant that ports
as-is; what Rust's lack of implementation inheritance rules out is the class
adapter, which inherits from the target and the adaptee alike and so needs
multiple inheritance.[^4] The rule-level version, including when the wrapper is
the wrong tool, is [render-adapter-over-local-target-trait](../../../rust-review/references/idioms/render-adapter-over-local-target-trait.md).

## When it earns its keep

- A dependency, a legacy module, or a wire format has the capability but not the
  name: convert names, units, argument shapes, or error conventions in one
  `impl` instead of renaming every call site.[^2] [^3]
- Swapping backends must be invisible: put the boundary trait in your crate and
  give each candidate backing its own adapter, exactly as Williams does around
  the "external math library" — the rest of the program is generic over the
  trait.[^3]
- Several foreign types need the same treatment: one target trait, one adapter
  each, and the client code never mentions any of the foreign types.

## When the language ate it

Two edges of GoF's Adapter dissolve in Rust. First, when you own both
interfaces, nothing forces a shim — change the signature; the Adapter exists to
heal a mismatch you cannot edit, and most Rust mismatches you can. Second, the
wrapper itself is optional when you only need to claim an interface for a
foreign type: Rust's coherence rules allow `impl LocalTrait for ForeignType` in
your crate whenever the trait is local.[^5] Skip the wrapper there and the
"adapter" collapses into an ordinary impl — kept only as a bounded, named
conversion. Prefer the wrapper back when the claim is a liability: a local impl
on a foreign type is a coherence commitment (if the upstream crate ever
implements that trait itself, or another trait overlaps your impl, your crate
breaks), or when adaptation needs state — a unit mode, a cache — that has no
honest place on a type you do not own. When the whole value just needs reshaping
once rather than per call, convert instead of adapting and let `From` own the
translation:

```rust
struct AbundanceTable(Vec<(String, f64)>);

// One-shot reshaping: no permanent shim, the compiler-known conversion
// carries the whole adaptation.
struct TotalPercents(Vec<f64>);

impl From<&AbundanceTable> for TotalPercents {
    fn from(table: &AbundanceTable) -> Self {
        TotalPercents(
            table
                .0
                .iter()
                .map(|(_, frac)| frac * 100.0)
                .collect(),
        )
    }
}

fn main() {
    let table = AbundanceTable(vec![
        ("bacillus".to_string(), 0.5),
        ("phage".to_string(), 0.25),
    ]);
    let percents = TotalPercents::from(&table);
    assert_eq!(percents.0, [50.0, 25.0]);
    println!("reshape once: From, not an adapter");
}
```

## Related

- [render-adapter-over-local-target-trait](../../../rust-review/references/idioms/render-adapter-over-local-target-trait.md) — the write-time rule this note
  explains: a thin local wrapper implementing the client's trait
- [extend-foreign-types-via-extension-traits](../../../rust-review/references/idioms/extend-foreign-types-via-extension-traits.md) — the alternative when the
  foreign type needs *methods*, not an existing interface's shape
- [decorator-in-rust](decorator-in-rust.md) — same wrapping shape, opposite intent: add behavior
  without changing the interface
- [proxy-in-rust](proxy-in-rust.md) — wraps the same interface too, but to gate access rather
  than translate it
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — what the language ate here is the
  wrapper's necessity, not the pattern

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, incompatible-interface motivation, converter-object structure and
    proliferating-type consequences.)

[^2]: RefactoringGuru/design-patterns-rust — `structural/adapter`: the client
    `fn call(target: impl Target)` that cannot accept `SpecificTarget`, and
    `TargetAdapter` implementing `Target` by delegating to `specific_request`:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/structural/adapter>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch6 —
    `ch6/correct-calculator/src/adapter.rs`: the local `ScientificOperations`
    trait, an adapter standing in for an external math library (angle-mode
    conversion inside the impl), and adapters wiring expression and scientific
    interfaces together. Repo (MIT), ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^4]: RefactoringGuru — Adapter: the pattern splits into a *class adapter*
    (inherits from both the target interface and the adaptee; needs multiple
    inheritance) and an *object adapter* (wraps the adaptee and implements the
    target interface via composition and delegation); the site's Rust example is
    an object adapter: <https://refactoring.guru/design-patterns/adapter>.

[^5]: The Rust Reference — coherence: an inherent impl requires a local type,
    and a trait impl is allowed when the trait is local:
    <https://doc.rust-lang.org/reference/items/implementations.html#trait-implementations>.
