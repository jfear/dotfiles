<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/pipeline-composition-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Pipeline composition in Rust — the pipeline is an iterator chain, not a framework: lazy combinators fuse the stages, generic `Fn` bounds are the stage slots, and a generic parameter re-specializes the whole program at compile time

> TL;DR: OOP pipelines are class hierarchies wired at runtime; Rust's rendering
> is a chain of lazy iterator adapters whose slots are `Fn`-family bounds, with
> custom combinators added as extension traits and stored boxed stages only when
> the stage list is genuinely runtime data — and the same generics that power
> the chain re-cut the API per variant, type-class style.

## The problem in unidiomatic Rust

The textbook pipeline is a `Processor` interface with a `process(data)` method,
one class per stage, a `Pipeline` class holding a `List<Processor>`, and a full
intermediate collection materialized between every pair of stages because each
`process` returns a finished batch. Ported to any language with classes, that
design costs an interface file, one struct file, and a virtual call per element
— and every project reinvents the same plumbing, with stage ordering fixed in
code that treats order as control flow rather than data.[^1]

Rust has no class hierarchy to bolt this onto, and the port's costs are all
optional here: collections are values, so "stage" means *function*, and the
language ships the composition vocabulary in std — lazy adapters that compose
*per element* and never allocate the intermediates.[^3] The unidiomatic failure
in Rust is the other direction: hand-rolled accumulator loops that rebuild the
combinators badly, a `Processor` trait hierarchy kept out of habit, or generic
code that pretends all instantiations are interchangeable when half the API
applies to only one variant.[^2]

## The Rust rendering

Three composition layers, smallest first:

```text
 adapter chain      reads.into_iter().filter(q).map(trim).count_by_sample()
                       │  lazy, per element, fused; slots are closures
 custom combinators trait ReadProcessing: Iterator { … }  + blanket impl
                       │  named domain stages, still zero-cost
 stored stages      Vec<Box<dyn Fn(Vec<R>) -> Vec<R>>>   fold at execute
                          runtime-configured order; this is where the
                          Pipeline "framework" is actually justified
```

The chain itself is std's: `Iterator` combinators (`filter`, `map`, `fold`,
`flat_map`) each wrap the previous iterator, do their work when the next item is
pulled, and — because they are generic over the closure types — monomorphize
(compile a specialized copy per closure type) to one fused loop.[^3] The chain's
slots take closures, which is only pleasant because combinator-style APIs are
generic over the `Fn` family rather than `fn` pointers
([accept-callbacks-as-generic-fn-traits](../../../rust-review/references/idioms/accept-callbacks-as-generic-fn-traits.md)).

Domain vocabulary comes back by writing *custom combinators as extension traits
on `Iterator`* ([extension-trait-in-rust](extension-trait-in-rust.md)) — the book's chapter-11 pipeline
module is built exactly this way: a trait bounded on `Iterator<Item = …>` whose
methods return `impl Iterator`, then one blanket `impl` for every qualifying
iterator, so the domain methods appear on plain iterators with no wrapper
type.[^1] The QC analogue — named, composable, still lazy:

```rust,warn
use std::collections::HashMap;

struct Read {
    sample: String,
    quality: u8,
}

impl Read {
    fn passes(&self, min_q: u8) -> bool {
        self.quality >= min_q
    }
}

// Custom combinators as an extension trait over Iterator: domain names,
// std laziness. Blanket impl below grants the methods to every read iterator.
trait ReadProcessing: Iterator<Item = Read> + Sized {
    fn passing(self, min_q: u8) -> impl Iterator<Item = Read> {
        self.filter(move |read| read.passes(min_q))
    }

    fn count_by_sample(self) -> HashMap<String, usize> {
        self.fold(HashMap::new(), |mut counts, read| {
            *counts.entry(read.sample).or_insert(0) += 1;
            counts
        })
    }
}

impl<I: Iterator<Item = Read>> ReadProcessing for I {}

fn main() {
    let reads = vec![
        Read {
            sample: "S1".into(),
            quality: 37,
        },
        Read {
            sample: "S1".into(),
            quality: 12,
        },
        Read {
            sample: "S2".into(),
            quality: 30,
        },
    ];
    let counts = reads.into_iter().passing(20).count_by_sample();
    assert_eq!(counts.get("S1"), Some(&1));
    assert_eq!(counts.get("S2"), Some(&1));
    println!("named stages, zero wrappers, one fused pass");
}
```

When the stage list is decided at run time — a service whose transforms come
from configuration — the lazy-type trick no longer applies (each stage has a
different closure type), and the honest rendering is a `Vec` of boxed batch
operations folded at execution. This is the only shape that pays the framework's
cost, and std's answer to it is *heterogeneous storage*
([use-dyn-for-heterogeneous-collections](../../../rust-review/references/idioms/use-dyn-for-heterogeneous-collections.md)), not an interface:

```rust,warn
type Stage = Box<dyn Fn(Vec<String>) -> Vec<String>>;

struct JobPipeline {
    stages: Vec<Stage>,
}

impl JobPipeline {
    fn new() -> Self {
        Self { stages: Vec::new() }
    }

    fn add<F>(mut self, stage: F) -> Self
    where
        F: Fn(Vec<String>) -> Vec<String> + 'static,
    {
        self.stages.push(Box::new(stage));
        self
    }

    fn execute(self, reads: Vec<String>) -> Vec<String> {
        self.stages.into_iter().fold(reads, |acc, stage| stage(acc))
    }
}

fn main() {
    let pipeline = JobPipeline::new()
        .add(|reads| reads.into_iter().filter(|r| !r.contains('N')).collect())
        .add(|reads| reads.into_iter().map(|r| r.to_ascii_uppercase()).collect());
    let out = pipeline.execute(vec!["acgt".into(), "acNt".into()]);
    assert_eq!(out, vec!["ACGT".to_owned()]);
    println!("stage order as runtime data; each stage still applies std combinators inside");
}
```

Point-free composition — `compose(f, g)`, two functions joined without naming
the value between them — is the book's other helper, and it exists in Rust only
as a three-line local function; std has no composition operator, and the
method-chain style makes it rare in practice.[^1]

```rust,warn
fn compose<A, B, C, F, G>(f: F, g: G) -> impl Fn(A) -> C
where
    F: Fn(A) -> B,
    G: Fn(B) -> C,
{
    move |x| g(f(x))
}

fn main() {
    let trim_n = |read: String| read.trim_end_matches('N').to_owned();
    let upper = |read: String| read.to_ascii_uppercase();
    let normalize = compose(trim_n, upper);
    assert_eq!(normalize("acgtnN".to_owned()), "ACGTN");
    println!("function composition is expressible; the chain is still the idiom");
}
```

The absorbed half of the pipeline pattern is the deeper claim: Rust generics
behave like Haskell *type classes* (interfaces keyed on the type parameter), not
Java generics. A generic parameter creates a "type class constraint", and each
filled-in parameter "actually changes the type" — `Vec<isize>` and `Vec<char>`
are two different types to every part of the type system, instantiated by
monomorphization.[^2] The practical payoff is the *split API*: put the variant
in a generic parameter, share the common `impl<P: Kind>` block, and give each
variant its own `impl` block with only the methods that variant may have —
misusing a variant-specific method is a type error, not an `Option` every caller
must unwrap.[^2] The `PhantomData<P>` field is a zero-sized placeholder: it puts
`P` in the struct's type without storing a value.

```rust,warn
use std::marker::PhantomData;

mod prep {
    pub trait PrepKind {
        fn reads_per_fragment() -> usize;
    }
    pub struct SingleEnd;
    pub struct PairedEnd;

    impl PrepKind for SingleEnd {
        fn reads_per_fragment() -> usize {
            1
        }
    }
    impl PrepKind for PairedEnd {
        fn reads_per_fragment() -> usize {
            2
        }
    }
}

use prep::{PairedEnd, PrepKind, SingleEnd};

struct Library<P: PrepKind> {
    fragments: u64,
    _kind: PhantomData<P>,
}

// Common API: one block, generic over the type class.
impl<P: PrepKind> Library<P> {
    fn reads(&self) -> u64 {
        self.fragments * P::reads_per_fragment() as u64
    }
}

// Variant-only API: exists on exactly one instantiation.
impl Library<PairedEnd> {
    fn insert_size(&self) -> u64 {
        self.fragments * 300
    }
}

fn main() {
    let paired: Library<PairedEnd> = Library {
        fragments: 10,
        _kind: PhantomData,
    };
    let single: Library<SingleEnd> = Library {
        fragments: 10,
        _kind: PhantomData,
    };
    assert_eq!(paired.reads(), 20);
    assert_eq!(single.reads(), 10);
    assert_eq!(paired.insert_size(), 3000);
    println!("the generic parameter prunes the API at compile time");
}
```

The wrong instantiation fails to compile — the single-end library has no insert
size to ask about:

```rust,ignore
use std::marker::PhantomData;

mod prep {
    pub trait PrepKind {
        fn reads_per_fragment() -> usize;
    }
    pub struct SingleEnd;

    impl PrepKind for SingleEnd {
        fn reads_per_fragment() -> usize {
            1
        }
    }
}

use prep::PrepKind;

struct Library<P: PrepKind> {
    fragments: u64,
    _kind: PhantomData<P>,
}

impl<P: PrepKind> Library<P> {
    fn reads(&self) -> u64 {
        self.fragments * P::reads_per_fragment() as u64
    }
}

fn main() {
    let single: Library<prep::SingleEnd> = Library {
        fragments: 10,
        _kind: PhantomData,
    };
    // fails: no method named `insert_size` found for struct `Library<P>` in the current scope
    println!("{}", single.insert_size());
}
```

The community book is honest about the price: the split API "currently increases
the size of the binary, due to the way monomorphization is implemented", and
offers two escape hatches — a builder if the API split is really about
construction, a strategy if only behavior varies while the API stays one.[^2]
Those hatches are [builder-in-rust](builder-in-rust.md) and
[render-strategy-as-trait-or-closure](../../../rust-review/references/idioms/render-strategy-as-trait-or-closure.md).

Ecosystem lens: blessed.rs recommends `itertools` under "Iterator helpers" — "a
bunch of useful methods on iterators that aren't in the stdlib" (itself an
extension trait, `Itertools` — see [extension-trait-in-rust](extension-trait-in-rust.md)) — and `rayon`
for "Parallel computation… convert sequential computation into parallel
computation with one call - `par_iter` instead of `iter`", which is the pipeline
composition's hidden dividend: a chain written in combinators parallelizes by
renaming one method.[^4]

## When it earns its keep

- Per-record transformation with filtering and reshaping — the adapter chain is
  the whole design, and laziness means no stage runs unless the result is pulled
  ([prefer-iterator-adapters-over-loops](../../../rust-review/references/idioms/prefer-iterator-adapters-over-loops.md)).
- The same domain operations recur across crates or binaries: name them as an
  extension trait on `Iterator` instead of repeating chains.
- Variant APIs known at every call site: split the API with a generic parameter
  (the type-class rendering above) instead of runtime checks or `Option`
  penalties.
- Stage selection/ordering is runtime configuration *and* stages must be stored:
  boxed-stage list, accepted knowingly.

## When the language ate it

- The `Processor`/`Pipeline` class framework: for compile-time-known sequences
  it is strictly worse than the chain — allocation between stages, virtual
  dispatch, one file per stage. Plain sequencing and combinators ate it
  ([skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md)).
- Fixed-order request handling that GoF would chain: when order never varies,
  write the steps in order — see [chain-of-responsibility-in-rust](chain-of-responsibility-in-rust.md).
- Side-effect "pipelines": a lazy adapter chain does nothing until consumed —
  `map()` "is lazy", and for effects a `for` loop is the idiom.[^3]
- Composition-operator appetite: Rust has none; if the chain reads better left
  in order, leave it in order.

## Related

- [render-strategy-as-trait-or-closure](../../../rust-review/references/idioms/render-strategy-as-trait-or-closure.md) — one stage's behavior slot; this note
  is what many slots strung together look like
- [accept-callbacks-as-generic-fn-traits](../../../rust-review/references/idioms/accept-callbacks-as-generic-fn-traits.md) — why every stage slot happily takes
  a capturing closure
- [iterator-in-rust](iterator-in-rust.md) — the trait whose combinator library this note builds on
- [extension-trait-in-rust](extension-trait-in-rust.md) — the mechanism behind every custom combinator
- [chain-of-responsibility-in-rust](chain-of-responsibility-in-rust.md) — the GoF pattern whose runtime-chain
  corner this note's boxed-stage shape shares
- [avoid-intermediate-collections](../../../rust-review/references/idioms/avoid-intermediate-collections.md) — the laziness payoff, as a write-time rule
- [sealed-trait-in-rust](sealed-trait-in-rust.md) — closing a type class's implementation set once the
  generic parameter is the API

## References

[^1]: Evan Williams. *Design Patterns and Best Practices in Rust* (Packt, 2026),
    ch11 "Functional Programming Patterns" — iterator-chain pipelines, custom
    combinators written as extension traits over `Iterator` with blanket impls,
    closure-stage pipelines, and the `compose`/`pipe` helpers; paraphrased, with
    the pipeline and batch code reworked into original examples. Repo (MIT),
    ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^2]: rust-unofficial. *Patterns* (community book) — "Generics as Type Classes":
    generic parameters as type-class constraints, "actually changes the type",
    monomorphization, the protocol-split (`Nfs`/`Bootp`) worked example, the
    binary-size disadvantage, and the builder/strategy alternatives (MPL-2.0,
    attributed paraphrase with short quotes):
    <https://github.com/rust-unofficial/patterns/blob/main/src/functional/generics-type-classes.md>.

[^3]: Rust std docs — `Iterator`: adapters return lazy iterators; `map()` "is
    lazy… If you're doing some sort of looping for a side effect, it's
    considered more idiomatic to use `for` than \`map()":
    <https://doc.rust-lang.org/std/iter/trait.Iterator.html>.

[^4]: blessed.rs — *Crates for experienced Rust developers*: "Iterator helpers:
    itertools — a bunch of useful methods on iterators that aren't in the
    stdlib"; "Parallel computation: rayon — Convert sequential computation into
    parallel computation with one call - `par_iter` instead of `iter`" (accessed
    2026-12-30): <https://blessed.rs/crates>.
