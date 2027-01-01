<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/parse-dont-validate-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Parse, don't validate in Rust — checks that return nothing are dead weight; the living shape is the parser that returns the knowledge it gained

> TL;DR: a validator checks input and returns `()`; a parser checks input and
> returns the *checked* type — Rust's whole boundary stack, `FromStr`,
> `TryFrom`, serde, and smart constructors (validating constructors returning
> `Result`), is parsers, so downstream code takes values that cannot be invalid
> and never asks "was this validated upstream?".

## The problem in unidiomatic Rust

The validating shape is a function `fn check_raw(&str) -> Result<(), Error>`, or
a method `fn validate(&self) -> Result<(), Error>` on a struct of raw `String`
fields, called "somewhere at startup". The slogan behind it — parse, don't
validate — comes from Alexis King's essay on type-driven design, and the
diagnosis is precise: the check's return type throws away what the check
learned.[^1] Consequences the essay enumerates:[^2]

- Downstream code re-checks, or carries
  `expect("should never happen; already checked")` branches for cases the
  invariant says cannot happen — and if the early check is ever weakened, the
  "impossible" branch becomes probable with nothing failing at compile time.
- Language-theoretic security names the distributed variant *shotgun parsing*:
  validation and processing mixed and spread across the program, "hoping... that
  one or another would catch all the 'bad' cases" — so the program can act on
  part of an input before a later check rejects it, with no general way to roll
  back.[^2]
- The program can never tell whether *everything* was validated up front; every
  layer assumes raising "invalid" anywhere is possible.[^2]

The fix is not more checks; it is changing what the checking function returns.

## The Rust rendering

A parser is "a function that consumes less-structured input and produces
more-structured output"; the Rust rendering takes a weak type at the boundary
and returns a type that encodes the checks as its existence.[^1] The essay's two
rules translate directly: use data structures that make illegal states
unrepresentable, and push the burden of proof upward as far as possible — parse
at the boundary, before anything acts on the data.[^2]

  |            | validator                  | parser                                |
  | ---        | ---                        | ---                                   |
  | returns    | `Result<(), E>`            | `Result<Valid, E>`                    |
  | knowledge  | discarded on success       | carried in the returned type          |
  | downstream | re-checks, impossible arms | plain calls; values cannot be invalid |

A parser for a genomic region spec, checked once in `FromStr`:

```rust,warn
use std::str::FromStr;

#[derive(Debug, PartialEq)]
struct Region {
    chromosome: String,
    start: u32,
    end: u32,
}

#[derive(Debug)]
struct ParseRegionError;

impl FromStr for Region {
    type Err = ParseRegionError;

    fn from_str(spec: &str) -> Result<Self, Self::Err> {
        let (chrom, range) = spec.split_once(':').ok_or(ParseRegionError)?;
        if chrom.is_empty() {
            return Err(ParseRegionError);
        }
        let (start, end) = range.split_once('-').ok_or(ParseRegionError)?;
        let start: u32 = start.parse().map_err(|_| ParseRegionError)?;
        let end: u32 = end.parse().map_err(|_| ParseRegionError)?;
        if start >= end {
            return Err(ParseRegionError);
        }
        Ok(Region { chromosome: chrom.to_string(), start, end })
    }
}

// Downstream code takes `Region`, never `&str`: what it receives is already
// checked, so there is no re-validation and no "was this checked upstream?"
// question to answer.
fn overlapping_records(region: &Region) -> usize {
    (region.end - region.start) as usize
}

fn main() {
    let region: Region = "chr17:1000-2500".parse().expect("valid region");
    assert_eq!(region.chromosome, "chr17");
    assert_eq!(overlapping_records(&region), 1500);
    assert!("chr17:2500-1000".parse::<Region>().is_err());
    assert!("chr17:1000".parse::<Region>().is_err());
    println!("checks happen once, at the boundary");
}
```

Why the rendering takes this shape: the type system turns the discipline into a
dependency graph. Because `overlapping_records` demands `Region`, weakening the
parser's checks would have to change `Region` itself or the function's signature
— and the compile fails instead of a runtime invariant quietly rotting; the
essay's own demonstration is that if the parsing function stops guaranteeing
non-emptiness, code using the result "will fail to typecheck".[^1] Rust's stock
pieces all have the parser shape: `FromStr`/`str::parse` turns a string into any
parseable type and `TryFrom` the checked conversion between types;[^3]
`NonZeroU64::new(0)` returns `None` and every existing `NonZeroU64` is proof of
non-zero-ness — std ships the invariant as a type.[^4] Where the invariant
cannot live in the field types, the smart constructor is the parser: Williams'
`TopicId::new` takes `impl AsRef<str>` and returns `Result<TopicId>`, running
the empty/length/charset checks once, and the chapter's demo prints that values
are then "guaranteed valid" and used "without re-validation".[^5] Williams' ch12
config module states the same principle in its module docs and parses buffer
sizes straight into `NonZeroUsize`.[^6]

Ecosystem lens: the de facto embodiment is serde — blessed.rs' "de facto
standard serialization library" is at root a boundary parser: `Deserialize`
turns unstructured wire bytes into domain types (or fails) before processing
begins.[^7] CLI arguments follow the same shape through `clap`, blessed.rs'
battle-tested argument parser, which hands typed values to the program rather
than raw `String`s to be checked later.[^7]

## When it earns its keep

- Raw input first becomes a domain value: config, wire messages, CLI args, user
  strings — the boundary is where errors are cheapest and most explainable.
  [validate-newtypes-at-construction](../../../rust-review/references/idioms/validate-newtypes-at-construction.md)
- Anywhere a "should never happen; already checked" comment is about to be
  written: that comment is the parser's missing return type.[^1]
- Anything security-relevant about the input: reject the whole input before
  acting on any of it, rather than processing into a state you cannot roll
  back.[^2]
- A function keeps needing to assert facts about its input (non-empty, unique
  keys, in range): choose the input type that makes the fact structural — a
  non-empty collection type, a `Map`, a parsed wrapper — and let the compiler
  trace the change upward.[^1]

## When the language ate it

The *validator* shape is the part the language eats; the principle survives as
design practice. Concretely:

- `fn validate(&self) -> Result<()>` as a separate lifecycle step called
  "somewhere": dead — construction *is* the check, via `FromStr`, `TryFrom`, or
  a smart constructor returning `Result<Self>`.[^3] [^5]
- Re-validation behind a parsed type: dead — values of the type are the proof;
  re-checking them is the redundant check the essay calls a hole punched in the
  type system.[^1]
- Validation with context the constructor cannot have (a registry, a live
  connection): *not* eaten — that invariant is not a type invariant yet, so it
  belongs to the operation that owns the context.
  [validate-newtypes-at-construction](../../../rust-review/references/idioms/validate-newtypes-at-construction.md)
- Types that admit every value (`MessageId(u64)`): an infallible `new` is the
  honest parser; wrapping `Ok` in `Result` there is noise.[^5]

## Related

- [validate-newtypes-at-construction](../../../rust-review/references/idioms/validate-newtypes-at-construction.md) — the write-time rule at the exact
  boundary this note generalizes
- [newtype-in-rust](newtype-in-rust.md) — the wrapper a smart constructor returns; the type that
  carries the proof
- [typestate-in-rust](typestate-in-rust.md) — the same move for behavior: put what you learned into
  the type parameter so unlearned calls stop compiling
- [memento-in-rust](memento-in-rust.md) — parsed values are snapshots too: plain data you can
  clone and serialize
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — the meta-verdict: `Result` plus
  nominal types cover what validator scaffolds did elsewhere

## References

[^1]: Alexis King. "Parse, don't validate" (Nov 2019) — the validator/parser
    contrast drawn entirely through return types (`validateNonEmpty` returns
    unit, `parseNonEmpty` returns `NonEmpty a`); a parser as "a function that
    consumes less-structured input and produces more-structured output"; the
    strengthened-signature `head :: NonEmpty a -> a` example where weakening the
    parser makes dependent code "fail to typecheck"; the two rules "use a data
    structure that makes illegal states unrepresentable" and "push the burden of
    proof upward as far as possible"; treating `m ()`-returning checkers with
    suspicion; abstract newtypes with smart constructors to make validators
    "look like" parsers:
    <https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/>.

[^2]: Alexis King, citing the LangSec literature — shotgun parsing as "parsing
    and input-validating code is mixed with and spread across processing code"
    from The Seven Turrets of Babel (2016), quoted in the essay, with the
    partial-processing/rollback consequence; the redundancy, performance, and
    "bug waiting to happen" costs of validate-then-recheck:
    <https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/>.

[^3]: The Rust standard library — `std::str::FromStr` (the `parse` mechanism,
    typed failure via `Err`) and `std::convert::TryFrom` (fallible conversion
    between types): <https://doc.rust-lang.org/std/str/trait.FromStr.html>,
    <https://doc.rust-lang.org/std/convert/trait.TryFrom.html>.

[^4]: The Rust standard library — `NonZeroU64`: "an integer that is guaranteed
    not to be zero", `new` returning `None` for zero; the std-shape of a parsed
    invariant: <https://doc.rust-lang.org/std/num/struct.NonZeroU64.html>.

[^5]: Williams. *Design Patterns and Best Practices in Rust*, ch10 —
    `ch10/samsa/src/types.rs` (`TopicId::new`/`ConsumerId::new` validating once,
    `Result<Self>`; infallible `MessageId::new(u64)` by contrast) and
    `ch10/samsa/examples/type_system_patterns.rs`, whose "Parse Don't Validate"
    demo prints that constructed values are "guaranteed valid" and need no
    re-validation. Repo (MIT), ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^6]: Williams. *Design Patterns and Best Practices in Rust*, ch12 —
    `ch12/samsa/src/config.rs`: module docs invoking the "Parse, don't validate
    principle", parsing buffer sizes into `NonZeroUsize`, rejecting the reserved
    port range in the builder. Same repo (MIT).

[^7]: blessed.rs — *Crates for experienced Rust developers*: serde, "de facto
    standard serialization library"; clap, "ergonomic, battle-tested" fully
    featured argument parsing for CLIs: <https://blessed.rs/crates>.
