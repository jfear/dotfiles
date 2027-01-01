<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/newtype-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Newtype in Rust — a one-field tuple struct does a module's worth of safety work at zero runtime cost; the contested part is where `Deref` stops being a view *(contested)*

> TL;DR: wrapping a value in a private-field `struct Wrapper(T)` creates a
> genuinely distinct type — same layout, no runtime cost, interface under your
> control — which is why std is built out of them; the pattern is uncontested,
> but the Community book flags `Deref`-to-inner as an inheritance imitation
> while the freeze-with-`Deref` idiom relies on exactly that method lookup, and
> the two positions differ on intent, not mechanics.

## The problem in unidiomatic Rust

Primitive obsession: functions that take `(f64, f64)` where one is depth and the
other coverage, `String` parameters where one is a sample name and another is a
barcode, and callers swap them because the compiler sees identical types. A
`type Depth = f64;` alias catches nothing — an alias is a synonym, the same type
under a second name.[^1] The same exposure runs the other way too: a public API
that hands back the compound generic type it assembled lets callers name and
lean on an implementation detail.

What is wanted is a type that (a) the compiler cannot confuse with anything
else, (b) costs nothing at runtime, and (c) exposes only the interface the
author chose. That is the newtype.

## The Rust rendering

A tuple struct with one private field.[^1] Privacy is half the pattern: with the
field private, callers cannot read, write, or forge the wrapper — every value
must come through a constructor the author controls (the validation question is
the next step, [validate-newtypes-at-construction](../../../rust-review/references/idioms/validate-newtypes-at-construction.md)), and every exit goes
through an accessor the author chose to write.

```rust,warn
#[derive(Debug, PartialEq)]
struct Depth(f64);

#[derive(Debug, PartialEq)]
struct Coverage(f64);

impl Depth {
    fn new(reads: u64, read_len_bp: u32, genome_bp: u64) -> Self {
        Depth(reads as f64 * read_len_bp as f64 / genome_bp as f64)
    }
}

fn summarize(depth: Depth, coverage: Coverage) -> String {
    format!("{:.1}x / {:.0}%", depth.0, coverage.0 * 100.0)
}

fn main() {
    let depth = Depth::new(60_000_000, 150, 3_000_000_000);
    let coverage = Coverage(0.62);
    assert_eq!(depth, Depth(3.0));
    assert_eq!(summarize(depth, coverage), "3.0x / 62%");
    println!("two f64s, two types, no mix-ups");
}
```

```text
   alias    type Depth = f64;      Depth, Coverage ── both f64; swaps compile
   newtype  struct Depth(f64);     Depth ≠ Coverage; field private; same size
```

Why the rendering takes this shape: the wrapper is a distinct nominal type while
its layout is the inner value's — the Community book's accounting is "zero-cost
abstraction — there is no runtime overhead", with the privacy system ensuring
"users cannot access the wrapped type".[^1] The cost is elsewhere: no language
support, so every exposed operation is a pass-through method or a hand-written
trait impl — the book's listed disadvantage, and the reason `derive_more` exists
to derive the wrapper boilerplate.[^1] Williams' ch10 wraps the pub/sub
identifiers exactly this way — `TopicId(String)`, `ConsumerId(String)`,
`MessageId(u64)` — each with `as_str` (`value` for `MessageId`) as the chosen
exit and `Display` as a defined surface rather than an inherited one.[^2] Std is
the pattern's strongest endorsement: `NonZeroU64` is a `u64` whose type carries
"not zero",[^3] `Duration` and `SocketAddr` are why networking and timing code
cannot confuse a port with an epoch second.

Ecosystem lens: blessed.rs recommends the newtype-shaped wrappers directly —
`ordered-float`, "float types that don't allow NaN and are therefore orderable";
`bitflags`, "strongly typed bitflag types"; `uuid`, which wraps the 128-bit
value with its own parse and display.[^4]

### `Deref`: view or inheritance *(contested)*

**Position one — `Deref`-to-inner is an anti-pattern.** The Community book files
"Deref polymorphism" under anti-patterns: implementing `Deref` on a wrapper so
method lookup falls through to the inner value emulates the inheritance Rust
refuses to have. It is "a surprising idiom"; `Deref` "is designed for the
implementation of custom pointer types", pointer-to-`T` → `T`, not conversion
between unrelated types; and it interacts badly with generics because traits on
the inner type are not implemented by the wrapper.[^5] On this reading, reach
for facade methods, traits, or a delegation crate (`delegate`, `ambassador`)
instead of implicit fall-through.[^5]

**Position two — `Deref` (without `DerefMut`) is how you freeze a newtype.**
Elements of Rust prescribes a newtype with a private inner value that implements
`Deref` but not `DerefMut` as *the* pattern for deactivating mutability of
"finalized" objects: after `build(self) -> Immutable<Config>`, nothing — not
even the owner in a `mut` binding — can obtain `&mut` to the inner value, while
all read access flows through `Deref`.[^6] The idiom note
[freeze-ownership-with-deref-only-newtype](../../../rust-review/references/idioms/freeze-ownership-with-deref-only-newtype.md) is built on it.

The positions are reconcilable because they are about different motives: the
anti-pattern implements `Deref` to *reuse methods and fake an IS-A relationship*
over a type you might swap; the freeze idiom implements `Deref` as an honest
read-only *view of the wrapped value itself*, with the mutation denial as the
point. The shared mechanic — implicit method fall-through — is exactly what one
position warns will surprise readers and what the other relies on for
ergonomics; which side a given wrapper is on is a question about intent, and the
rule is to keep the relationship smart-pointer-shaped.
[freeze-ownership-with-deref-only-newtype](../../../rust-review/references/idioms/freeze-ownership-with-deref-only-newtype.md)

The freeze rendering, compiled:

```rust,warn
use std::ops::Deref;

struct QcThresholds {
    min_quality: u8,
    max_duplicates: f64,
}

struct Frozen(QcThresholds);

impl QcThresholds {
    fn finalize(self) -> Frozen {
        Frozen(self)
    }
}

impl Deref for Frozen {
    type Target = QcThresholds;

    fn deref(&self) -> &QcThresholds {
        &self.0
    }
}

fn audit(thresholds: &Frozen) -> (u8, bool) {
    (thresholds.min_quality, thresholds.max_duplicates > 0.0)
}

fn main() {
    let thresholds = QcThresholds { min_quality: 30, max_duplicates: 0.05 }.finalize();
    assert_eq!(audit(&thresholds), (30, true));
    println!("read access, no mutation path");
}
```

## When it earns its keep

- Two same-shaped values confusing them would be a bug — units, roles,
  identifiers: the write-time rule
  [use-newtype-to-distinguish-same-shaped-values](../../../rust-review/references/idioms/use-newtype-to-distinguish-same-shaped-values.md)
- A public API must not expose its representation type — hide the assembled
  compound behind a wrapper or `impl Trait`.
  [hide-return-representation-behind-newtype-or-impl-trait](../../../rust-review/references/idioms/hide-return-representation-behind-newtype-or-impl-trait.md) The Community
  book's example is precisely this: `Foo(Bar<T1, T2>)` where the users should
  never learn `Bar`, `T1`, or `T2`.[^1]
- A trait surface must change: redacting `Display` for a secret, or restricting
  functionality to a chosen set of impls.[^1]
- A value finalizes and must stay read-only afterward: the `Deref`-only freeze
  above. [freeze-ownership-with-deref-only-newtype](../../../rust-review/references/idioms/freeze-ownership-with-deref-only-newtype.md)
- A `bool`/positional parameter could mean several things: a named tiny type
  says what the call site chose. [replace-bool-params-with-named-types](../../../rust-review/references/idioms/replace-bool-params-with-named-types.md)

## When the language ate it

Nothing — newtype is the language's *own* construction; std is made of it, and
blessed.rs' recommendations are themselves newtypes: typed bitflags, sortable
floats, a wrapped UUID.[^3] [^4] The honest limits are cost-of-use, not
alternatives:

- The distinction is naming-only (same value, same interpretation): that is what
  `type` aliases are for; a wrapper would add pass-throughs for no safety.[^1]
- The value's whole useful life is the inner type's operations: the boilerplate
  bill grows with every trait you re-implement — measure the confusion risk
  against it, or derive.[^1]
- What you actually want is a restricted *set of values*, not a distinct type:
  that decision belongs to the constructor,
  [validate-newtypes-at-construction](../../../rust-review/references/idioms/validate-newtypes-at-construction.md).

## Related

- [use-newtype-to-distinguish-same-shaped-values](../../../rust-review/references/idioms/use-newtype-to-distinguish-same-shaped-values.md) — the write-time rule: when
  confusion is a bug, wrap
- [validate-newtypes-at-construction](../../../rust-review/references/idioms/validate-newtypes-at-construction.md) — the next step: a constructor that
  returns `Result` so the type means "valid" too
- [freeze-ownership-with-deref-only-newtype](../../../rust-review/references/idioms/freeze-ownership-with-deref-only-newtype.md) — the `Deref`-only idiom inside
  the contested section above
- [parse-dont-validate-in-rust](parse-dont-validate-in-rust.md) — what the constructor should be: a parser
  returning the refined type
- [typestate-in-rust](typestate-in-rust.md) — the lifecycle generalization: several marker types
  where the stage is the parameter
- [sealed-trait-in-rust](sealed-trait-in-rust.md) — the other privacy trick: closing a trait's
  implementation set

## References

[^1]: rust-unofficial. *Patterns* — "Newtype": tuple struct as opaque wrapper;
    abstraction and interface control as the primary motivation, unit
    distinction (`Miles`/`Kilometres`), "zero-cost abstraction — there is no
    runtime overhead", privacy of the wrapped field, the pass-through /
    per-trait boilerplate disadvantage, restricting functionality, and the
    `Foo(Bar<T1, T2>)` internal-types example; `derive_more` named in See also:
    <https://github.com/rust-unofficial/patterns/blob/main/src/patterns/behavioural/newtype.md>
    (MPL-2.0, attributed paraphrase).

[^2]: Williams. *Design Patterns and Best Practices in Rust*, ch10 —
    `ch10/samsa/src/types.rs`: `TopicId(String)`, `ConsumerId(String)`,
    `MessageId(u64)` with checked or trivial constructors, `as_str`/`value`
    exits, and `Display` impls. Repo (MIT), ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^3]: The Rust standard library — `NonZeroU64`, "an integer that is guaranteed
    not to be zero" (constructor returns `None` for zero):
    <https://doc.rust-lang.org/std/num/struct.NonZeroU64.html>.

[^4]: blessed.rs — *Crates for experienced Rust developers*: `ordered-float`
    ("float types that don't allow NaN and are therefore orderable"), `bitflags`
    ("strongly typed bitflag types"), `uuid` ("implementing generating and
    parsing UUIDs"): <https://blessed.rs/crates>.

[^5]: rust-unofficial. *Anti-patterns* — "Deref Polymorphism": `Deref` misused
    to emulate struct inheritance; surprising-ness, `Deref` "designed for the
    implementation of custom pointer types", no trait inheritance, `self`
    surprises, single-inheritance-only; delegation crates as the boilerplate
    alternative:
    <https://github.com/rust-unofficial/patterns/blob/main/src/anti_patterns/deref.md>
    (MPL-2.0, attributed paraphrase).

[^6]: *Elements of Rust* (Ferrous Systems) — "Deactivating Mutability": the
    `Immutable<T>(T)` newtype with private inner value, `Deref` but no
    `DerefMut`, and `Config::build(self) -> Immutable<Config>` as the finalize
    step: <https://github.com/ferrous-systems/elements-of-rust>.
