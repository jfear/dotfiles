<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/strategy-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Strategy in Rust — the most alive of the GoF patterns and the least in need of naming: the strategy is a generic bound, a stored `fn`, or a closure, never a class hierarchy *(contested)*

> TL;DR: pluggable behavior is so native to Rust — pass a type parameter, store
> a `dyn Fn`, hand a closure to `filter` — that the pattern's intent is in every
> iterator pipeline, while its Gang of Four (GoF) scaffolding (abstract strategy
> base, concrete strategy classes, context holding a pointer) is dead furniture.
> Whether that makes Strategy "alive in Rust" or "eaten by the language" is the
> honest disagreement.

## The pattern (OOP origin)

### Intent

Define a family of algorithms, encapsulate each one, and make them
interchangeable, so the algorithm varies independently of the clients that use
it.[^1]

### Motivation

Sorting has dozens of algorithms with different trades; a widget renderer has
layout policies; a report has output formats. Hard-coding one choice welds
policy into mechanism. Declare a Strategy interface, give each algorithm a
class, let the Context hold a pointer and swap at runtime.[^1]

### Structure

```text
   +-----------+   holds    +--------------------+
   |  Context  |----------->|      Strategy      |  abstract
   |           |            |  + algorithm_interface() |
   | + op()    |            +--------------------+
   +-----------+               ^       ^       ^
                     +---------+       |       +---------+
              +-----------+     +-----------+     +-----------+
              | ConcreteA |     | ConcreteB |     | ConcreteC |
              | sort_by_A |     | sort_by_B |     | sort_by_C |
              +-----------+     +-----------+     +-----------+
```

### Consequences

Behaviors swap without touching the context, algorithms are testable in
isolation, and clients pick policies at construction or per call. Costs GoF
acknowledged: the client must *know* the family to choose from, and a class per
strategy even for one-line algorithms.[^1]

## The Rust rendering

Rust makes every rung of binding static or dynamic, and none of them is a class
hierarchy. The Community book renders Strategy (it flags the alias *Policy*,
which is the truer Rust name) with a `Formatter` trait and a generic
`fn generate<T: Formatter>(...)`: the report machinery is written once,
monomorphized per format (one specialized copy per implementing type), and the
strategies are ordinary structs implementing the trait — dependency inversion
without inheritance.[^2] Design-patterns-rust's two-file chapter goes straight
to the lighter forms: the conceptual trait version, then a functional version
where closures are injected as behavior with no interface definition at all —
observing that in modern Rust the pattern is everywhere *implicitly*, exactly
the way `iter().filter(|x| x.is_positive())` injects a predicate.[^3] Williams
keeps the full object form where runtime swapping is the point: the evaluator
context holds `Box<dyn EvaluationStrategy>` (recursive descent vs shunting
yard), a `Box<dyn TokenizationStrategy>`, and a `Box<dyn PrecisionStrategy>`,
with `set_*` methods to swap them after construction.[^4]

The everyday shape, with closures as the strategies:

```rust,warn
struct QRead {
    bases: String,
    mean_qual: f64,
}

// No Strategy trait needed: the policy is a parameter. `dyn Fn` keeps the
// choice dynamic; a generic `impl Fn` would monomorphize instead.
fn keep<'a>(reads: &'a [QRead], policy: &dyn Fn(&QRead) -> bool) -> Vec<&'a QRead> {
    reads.iter().filter(|read| policy(read)).collect()
}

fn main() {
    let reads = vec![
        QRead {
            bases: "ACGTACGT".to_string(),
            mean_qual: 38.0,
        },
        QRead {
            bases: "ACGTN".to_string(),
            mean_qual: 21.5,
        },
        QRead {
            bases: "AC".to_string(),
            mean_qual: 40.0,
        },
    ];

    // Two policies, both just closures over thresholds.
    let by_quality: Vec<&QRead> = keep(&reads, &|r| r.mean_qual >= 30.0);
    let by_length: Vec<&QRead> = keep(&reads, &|r| r.bases.len() >= 5);

    assert_eq!(by_quality.len(), 2);
    assert_eq!(by_length.len(), 2);
    // Same context call, different survivors — the pattern's whole intent.
    assert_eq!(by_quality[0].bases, "ACGTACGT");
    assert_eq!(by_length[1].bases, "ACGTN");
    println!("the strategy is a parameter, not a class");
}
```

Why the rendering takes this shape: functions are values in Rust, so GoF's
"encapsulate each algorithm in an object" step disappears — the algorithm was
always passable. The real design decisions are *when the choice is made*: a
generic bound (`fn generate<T: Formatter>`, chosen at each call site, zero
overhead, code bloat as the trade)[^2]; a stored trait object (chosen at
runtime, swappable, one vtable — the runtime dispatch table)[^4]; a boxed
closure (chosen per call, state captured freely)[^3]; or, for a small fixed
family, an enum with a method — config-file-driven, no trait at all. The
write-time rule — trait bound or stored `fn`/closure, never an abstract-class
hierarchy — is [render-strategy-as-trait-or-closure](../../../rust-review/references/idioms/render-strategy-as-trait-or-closure.md), with the
callback-parameter mechanics in [accept-callbacks-as-generic-fn-traits](../../../rust-review/references/idioms/accept-callbacks-as-generic-fn-traits.md).

*(contested)* **Position one — Strategy is alive; Rust renamed it, it did not
eat it.** The Community book treats it as a first-class, named technique for
separation of concerns and dependency inversion and shows generics as its
preferred binding.[^2] Design-patterns-rust's closing observation is that the
pattern has become *implicit and pervasive* — every `filter`, every comparator
passed to `sort_by` is a strategy injected into a context.[^3] An argument
passed across a trust boundary, selected at runtime, that carries behavior: the
intent is intact; only the furniture changed.[^4]

**Position two — naming it in Rust is a Java reflex.** Once the "strategy" is a
parameter, calling it Strategy describes the language, not a design decision:
there is no family, no hierarchy, no construction-time wiring to get wrong — the
hazards GoF priced (client must know the family, class proliferation) are
features of their tooling, not of the problem. On this reading the honest
verdict is the meta-one: check what Rust already covers, and here it covers the
scaffold completely — the living half is ordinary polymorphism, and the
write-time rule reads as "pass a bound or a closure", i.e. "don't write the
pattern" — [render-strategy-as-trait-or-closure](../../../rust-review/references/idioms/render-strategy-as-trait-or-closure.md) is the rule this reading
yields, and [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) is the meta-verdict it
rests on.

## When it earns its keep

- Policy crossing a trust or crate boundary as a named interface: plugins
  supplying formats, distance functions, scoring rules — a trait *is* the
  contract, and the set stays open.[^2]
- Runtime swapping of a heavyweight strategy: Williams's evaluator replaces
  whole parsing pipelines through `set_evaluation_strategy`.[^4]
- Heterogeneous strategy sets: a `Vec<Box<dyn Strategy>>` of retry or routing
  policies, one per config entry.
- Anything already natural: per-call behavior goes in a closure parameter and
  needs no more design than this note's snippet.[^3]

## When the language ate it

- The abstract base class and its concrete army: a one-line algorithm becomes a
  closure literal, not a `struct PermissivePolicy` with three files.[^3]
- Static call sites: a generic bound gives the same interchangeability with no
  dynamic dispatch — the Community book's report example is Strategy with the
  vtable edited out.[^2]
- A small, closed family chosen from config: an enum with a `match` —
  serializable and exhaustiveness-checked; no objects enter at all.
- Construction-time wiring of collaborators: that is dependency injection, and
  in Rust it is usually just function parameters and struct fields.

## Related

- [render-strategy-as-trait-or-closure](../../../rust-review/references/idioms/render-strategy-as-trait-or-closure.md) — the write-time rule: bound or stored
  callable, never an abstract-class family

- [accept-callbacks-as-generic-fn-traits](../../../rust-review/references/idioms/accept-callbacks-as-generic-fn-traits.md) — the parameter-side mechanics:
  `impl Fn` vs `&dyn Fn` vs stored `Box<dyn Fn>`

- [command-in-rust](command-in-rust.md) — a strategy says *how*; a command says *what, later,
  reversibly*

- [template-method-in-rust](template-method-in-rust.md) — the inverse shape: fixed skeleton, one injected
  step

- [state-in-rust](state-in-rust.md) — the same closed-vs-open dispatch decision on lifecycle
  instead of algorithms

- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — the meta-verdict the contested
  Position two stands on: name the feature first

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, interchangeable-algorithms motivation, Context/Strategy structure,
    client-knowledge and class-proliferation costs.)

[^2]: rust-unofficial. *Patterns* (Community Patterns Idea Book) — *Strategy
    (aka Policy)*: separation of concerns and dependency inversion, the
    `Formatter`-trait report example, and the generics-instead-of-trait-objects
    approach:
    <https://github.com/rust-unofficial/patterns/blob/main/src/patterns/behavioural/strategy.md>
    — attributed paraphrase (MPL-2.0).

[^3]: RefactoringGuru/design-patterns-rust — `behavioral/strategy`: the
    conceptual trait-based example, the functional example where functions and
    closures inject behavior without an interface definition, and the
    observation that Strategy is often used implicitly in modern Rust — as
    iterator `filter` predicates are:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/behavioral/strategy>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^4]: Williams. *Design Patterns and Best Practices in Rust*, ch7 —
    `ch7/correct-calculator/src/strategy.rs`: evaluation strategies (recursive
    descent, shunting yard), tokenization and precision strategy traits, and the
    context exposing `set_evaluation_strategy` / `set_precision_strategy` for
    runtime swapping. Repo (MIT), ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.
