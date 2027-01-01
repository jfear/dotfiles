<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/layered-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Layered architecture in Rust — the shape you fall into by default: cargo makes a layer real the day it becomes a crate edge, and the stacks worth studying invert at the bottom

> TL;DR: layers partition code by responsibility with dependencies pointing one
> way, down; as modules inside one crate the direction is a convention nobody
> can violate loudly, as crate edges cargo enforces it at compile time — and the
> two best Rust stacks (ripgrep, jj) put their interfaces in the bottom layer
> with implementations plugging in from the side, which is the moment pure
> layering quietly becomes hexagonal.

## The design (origin)

The presentation / domain-logic / data-source partition is the structure Martin
Fowler's *Patterns of Enterprise Application Architecture* (2002) is built on —
he later wrote it up as the bliki pattern *Presentation Domain Data Layering*,
noting the dependencies "generally run from top to bottom through the layer
stack".[^1] The abstract Layered Architecture pattern, including the
open-vs-closed distinction, was catalogued earlier by Buschmann et al. (POSA 1,
1996).[^1] The three-tier web boom made it the default mental model of
application structure — and "layered" the word every team uses whether or not
anyone chose it. The two classic grades:

- *Open layering*: layer `i` may call any layer below it.
- *Closed layering*: layer `i` may call only layer `i-1`.

```text
   +-------------------------------+
   |          presentation         |   HTTP handlers, TUI, CLI parsing
   +-------------------------------+
                 |  calls down only
   +-------------------------------+
   |         domain logic          |   policy, workflow, decisions
   +-------------------------------+
                 |
   +-------------------------------+
   |         data source           |   databases, files, wire formats
   +-------------------------------+
```

The name is a claim about arrows, not about boxes: any stack of crates is
layered in the trivial sense. What the design promises — and what deserves
scrutiny — is the direction rule. The family differences (inversion, ring names)
are sorted in [dependency-rule-family-compared](dependency-rule-family-compared.md).

## The dependency rule

Layer `i` may depend only on layers at or below it (open) or exactly on `i-1`
(closed); never upward. In Rust the rule has three grades, and the compiler only
appears at the second:

- **Modules in one crate**: every module can `use` every other module's `pub`
  surface, so "the domain never imports the API layer" is pure convention —
  nothing fails when it does. The `pub` surface is the real interface; layer
  discipline on top of it is manual ([modules-as-interfaces-in-rust](../../../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md)).
- **Crate per layer**: cargo edges are acyclic by construction — a lower-layer
  crate literally cannot name an upper-layer crate, because that closes a cycle
  and the build dies. The rule becomes compile-enforced for free.
- **Crate per layer plus a direction test**: a CI test over `cargo metadata`
  pins *which* crate may depend on *which* (the dddrs pattern;
  [dependency-rule-family-compared](dependency-rule-family-compared.md) §The Rust Shape). Only needed once "below"
  is no longer a total order.

Rust's escape from the classic trap — the bottom layer needing to call back up —
is generics: a lower layer can be written against a trait it *defines* and
parameterized over the implementor, monomorphized at each call site. The engine
knows no concrete type; the concrete types know the engine. Both repos below do
exactly this, and it is where "layered" converges toward hexagonal
([hexagonal-in-rust](hexagonal-in-rust.md)).

## The Rust Shape

The running example: a FASTQ filter with a QC summary, three layers — `record`
(parsing) below `qc` (aggregation) below `report` (rendering):

```rust,warn
// Layered FASTQ tool in one crate: record <- qc <- report, dependencies
// strictly downward. As modules the direction is a convention; as three
// workspace crates cargo enforces it — the code does not change.
mod record {
    pub struct Record {
        pub name: String,
        pub mean_quality: u8,
    }

    /// Phred+33: each quality byte's ASCII value minus 33 is its score.
    pub fn parse(name: &str, quality: &str) -> Option<Record> {
        if quality.is_empty() {
            return None;
        }
        let sum: u32 = quality.bytes().map(|b| b as u32).sum();
        Some(Record {
            name: name.to_string(),
            mean_quality: (sum / quality.len() as u32 - 33) as u8,
        })
    }
}

mod qc {
    use crate::record::Record;

    pub struct Summary {
        pub kept: usize,
        pub total: usize,
    }

    pub fn summarize(records: &[Record], min_q: u8) -> Summary {
        Summary {
            kept: records.iter().filter(|r| r.mean_quality >= min_q).count(),
            total: records.len(),
        }
    }
}

mod report {
    use crate::qc::Summary;

    pub fn render(summary: &Summary) -> String {
        format!("kept {} of {}", summary.kept, summary.total)
    }
}

fn main() {
    let records: Vec<record::Record> = ["r1 IIIII", "r2 !!!!"]
        .iter()
        .filter_map(|line| {
            let mut parts = line.split_whitespace();
            record::parse(parts.next()?, parts.next()?)
        })
        .collect();
    assert_eq!(records[0].name, "r1");
    let summary = qc::summarize(&records, 20);
    assert_eq!(report::render(&summary), "kept 1 of 2");
}
```

Now the honest observation: nothing in that file stops `record` from writing
`use crate::report::render;`. The stack is an *intent*, expressed in comment
form. The Rust-native upgrade is the seam both real repos use — the bottom layer
owns the interface, concrete mechanisms plug in from the side, and the engine is
parameterized instead of dependent:

```rust,warn
// The ripgrep shape: the interface lives at the bottom layer, implementations
// attach sideways. `count_matching` is generic over the interface, so the
// bottom names no implementation and nothing points up.
trait Matcher {
    fn matches(&self, line: &str) -> bool;
}

struct MinQuality(u8);

impl Matcher for MinQuality {
    fn matches(&self, line: &str) -> bool {
        match line.split_once(' ') {
            Some((_, quality)) if !quality.is_empty() => {
                let sum: u32 = quality.bytes().map(|b| b as u32).sum();
                (sum / quality.len() as u32 - 33) as u8 >= self.0
            }
            _ => false,
        }
    }
}

fn count_matching(lines: &[&str], matcher: &dyn Matcher) -> usize {
    lines.iter().copied().filter(|l| matcher.matches(l)).count()
}

fn main() {
    let lines = ["r1 IIIII", "r2 !!!!", "r3 III!"];
    assert_eq!(count_matching(&lines, &MinQuality(20)), 2);
}
```

That is a "layer stack" whose bottom is a trait. Call it layered with inversion,
call it hexagonal — the arrow diagram is the same, which is the point of
[dependency-rule-family-compared](dependency-rule-family-compared.md).

## Where it shows up

- **ripgrep** — the stack is the library, and the layers are crate edges at
  every seam. At `496a9db`: `crates/matcher/src/lib.rs` defines
  `pub trait Matcher` in a crate whose only dependency is `memchr`;
  `crates/regex` and `crates/pcre2` implement it from the side (each depends on
  nothing above `matcher`); the engine `crates/searcher` is generic over
  `M: Matcher` and owns its own outbound interface — `pub trait Sink` in
  `crates/searcher/src/sink.rs` — which `crates/printer` implements with
  concrete printers (`Standard`, `JSON`, `Summary`; there is no printer trait of
  the printer crate's own). The umbrella crate `crates/grep` re-exports the
  pieces as "ripgrep, as a library … a high level facade";[^2] the binary
  `crates/core/main.rs` is just the topmost consumer of the stack.[^2] No edge
  points upward because cargo would refuse to build one.
- **jj** — the same inversion at tool scale. At `4aa458e`: `cli` depends on
  `frontend` + `lib`; `lib` composes the lower crates; `jj-core` depends on
  nothing in the workspace except its own proc-macro crate and owns the storage
  interfaces — `pub trait Backend` in `core/src/backend.rs`.[^3] Implementations
  plug in from the side: `impl Backend for GitBackend` in
  `git-backend/src/git_backend.rs`, plus a redacting `SecretBackend` in
  `git-backend/src/secret_backend.rs`; `lib/src/default_backend_factories.rs`
  wires the defaults.[^3] Between CLI and library sits an explicit shared layer:
  `frontend/src/lib.rs` documents itself as logic shared by user interfaces such
  as the CLI and GUIs, and `cli/src/cli_util.rs` calls down through it.[^3] A
  pure n-tier stack, inverted exactly where storage enters.

Neither repo is the three-box diagram from the origin story — and both are
better for it. This is not a Rust peculiarity: Fowler's own write-up notes that
the common variation where a mapper keeps the domain from depending on its data
sources "is often referred to as a Hexagonal Architecture".[^1] The honest
reading: pure top-down layering survives mostly where tiers genuinely deploy
apart (classic web n-tier); the interesting stacks invert at the bottom,
converging on the family ([dependency-rule-family-compared](dependency-rule-family-compared.md)).

## When NOT to use it

- **Small tools.** Three modules in one crate already *look* layered and enforce
  nothing; adding two more crates buys compile-time proof of something nobody is
  violating yet. [modules-as-interfaces-in-rust](../../../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md) covers when the module
  version is the right answer.
- **Streaming pipelines.** A record-moving tool is a producer stack, not
  horizontal layers; forcing a "domain layer" between reader and writer invents
  a middleman ([pipes-and-filters-in-rust](pipes-and-filters-in-rust.md), [pipeline-composition-in-rust](../../../rust-patterns/references/patterns/pipeline-composition-in-rust.md)).
- **Leaky stacks.** The classic failure: the storage layer's row shapes ride
  upward through the domain layer into the UI because every layer kept a
  reference to the type below instead of a behavior. If domain objects know
  column names, the middle layer is decoration — inversion (Clean/Hexagonal)
  exists precisely to fix it ([clean-architecture-in-rust](clean-architecture-in-rust.md),
  [hexagonal-in-rust](hexagonal-in-rust.md)).
- **Cross-cutting concerns.** Logging, retries, and auth don't live in one
  layer; pretending they do spreads them through all three.

Layering *is* the right default when tiers have different reasons to change and
different owners, and when a crate edge is justified anyway by reuse
([prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md)). The warning is against calling any
vertical arrangement layered and stopping there — the arrows are the design.

## Neighbors

- Family: Layered is the member **without required inversion** —
  [dependency-rule-family-compared](dependency-rule-family-compared.md) sorts that from the renaming.
- vs. **hexagonal**: hexagonal is layering with the bottom inverted so the core
  owns its interfaces ([hexagonal-in-rust](hexagonal-in-rust.md)).
- vs. **core + thin clients**: layers are internal structure; a topology of
  processes sharing one core is a different axis
  ([core-plus-thin-clients-in-rust](core-plus-thin-clients-in-rust.md)).
- combines-with **Clean/Onion**: both keep the stack and add use cases and port
  traits on top of it ([clean-architecture-in-rust](clean-architecture-in-rust.md), [onion-in-rust](onion-in-rust.md)).

## Related

- [modules-as-interfaces-in-rust](../../../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md) — what a layer boundary actually is inside
  one crate: `pub` visibility, kept by convention
- [prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md) — when a layer earns its crate
- [dependency-rule-family-compared](dependency-rule-family-compared.md) — the family table this note's deferrals
  land in
- [hexagonal-in-rust](hexagonal-in-rust.md) — the inversion both evidence repos converge on
- [pipes-and-filters-in-rust](pipes-and-filters-in-rust.md) — the shape that fits streaming tools instead

## References

[^1]: Martin Fowler, *Presentation Domain Data Layering* (bliki) — the
    three-layer partition, top-to-bottom dependencies, and the hexagonal remark
    quoted above; the layering "drives the structure of P of EAA"
    (Addison-Wesley 2002) without being a pattern in its own right there. Open
    vs closed layering: Buschmann, Meunier, Rohnert, Sommerlad, Stal,
    *Pattern-Oriented Software Architecture* vol. 1 (Wiley 1996), "Layered
    Architecture".
    <https://martinfowler.com/bliki/PresentationDomainDataLayering.html>.

[^2]: BurntSushi, *ripgrep* (Unlicense OR MIT) — `crates/matcher/src/lib.rs`,
    `crates/searcher/src/sink.rs`, `crates/printer/src/standard.rs`,
    `crates/grep/src/lib.rs`, `crates/core/main.rs` at commit `496a9db`, cited
    and opened: <https://github.com/BurntSushi/ripgrep>.

[^3]: jj-vcs, *jj* (Apache-2.0) — `core/src/backend.rs`,
    `git-backend/src/git_backend.rs`, `git-backend/src/secret_backend.rs`,
    `lib/src/default_backend_factories.rs`, `frontend/src/lib.rs`,
    `cli/src/cli_util.rs` at commit `4aa458e`, cited and opened:
    <https://github.com/jj-vcs/jj>.

The `MinQuality` seam adapts the idea (trait owned by the bottom layer,
implementors sideways) from ripgrep's `Matcher`/`Sink` layout (MIT); the code is
original.
