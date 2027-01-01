<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/dependency-rule-family-compared.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Dependency-rule family compared — Layered, Onion, Clean, Hexagonal are one argument in four vocabularies, and the only difference a compiler can see is which boundaries are crate edges

> TL;DR: all four designs state the same invariant — source dependencies point
> at policy, away from mechanism — and differ mainly in ring names, interface
> ownership, and year of publication; Rust gives that invariant exactly one
> mechanical enforcement, the crate edge, so the productive decision is which
> boundaries earn crates ([prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md)), not which
> brand to adopt.

## The family (origins)

Four designs, a decade of naming, one argument:

  | Design    | Named     | By                    | Answering                                      |
  | ---       | ---       | ---                   | ---                                            |
  | Hexagonal | mid-2000s | Alistair Cockburn[^1] | test an app without its UI or database         |
  | Layered   | 2002      | Fowler, *PoEAA*[^2]   | organize enterprise apps into responsibilities |
  | Onion     | 2008      | Jeffrey Palermo[^3]   | .NET layers that leaked the database upward    |
  | Clean     | 2012      | Robert C. Martin[^4]  | generalize hexagonal/onion/DIP into one rule   |

The later members positioned themselves against their predecessors — Onion
against leaky Layered, and Clean against *all of them*: the Clean Architecture
essay presents hexagonal, onion, and dependency-injection styles as variations
that share a single rule, the Dependency Rule.[^4] The four vocabularies over
one shape:

```text
      layered          onion            clean             hexagonal
   (Fowler '02)     (Palermo '08)    (Martin '12)       (Cockburn '05)

  +------------+   +------------+   +------------+   +--------------+
  |     UI     |   | svc infra  |   | frameworks |   |   drivers    |-->
  +------------+   +------------+   +  & drivers |   | (UI, tests,  |
  |  business  |   | app svc    |   +------------+   |  HTTP, cron) |
  +------------+   +------------+   | use cases  |   +------+-------+
  |   domain   |   | domain svc |   +------------+          |
  +------------+   +------------+   |  entities  |   +------v-------+
  |   storage  |   |   domain   |   +------------+   |    core      |
  +------------+   +------------+                    +--------------+
       down            inward          inward         inward, both
                                                       port directions
```

The words are near-synonyms: *domain / entities / domain model* are one thing;
*application services / use cases* are one thing; *adapters / drivers /
infrastructure / gateways / ports* all name the seam where the inner code
touches the outer world. The family comparison notes ([layered-in-rust](layered-in-rust.md),
[onion-in-rust](onion-in-rust.md), [clean-architecture-in-rust](clean-architecture-in-rust.md), [hexagonal-in-rust](hexagonal-in-rust.md)) each
defer their "how is this different from the other three" paragraph here.

## The dependency rule

The family invariant: **source-code dependencies point inward, toward policy and
away from mechanism; the inner side may name what it needs as an abstraction,
and the outer side implements it.** Control flow may run outward to inward and
back (a click ends up in the core either way) — the rule is about which
*artifacts* may reference which, not about call direction.

What actually differs, once synonyms are stripped:

  | Axis               | Layered                              | Onion                                            | Clean                                          | Hexagonal                                |
  | ---                | ---                                  | ---                                              | ---                                            | ---                                      |
  | Inversion required | **no** — layers just call down       | yes — outer implements inner-declared interfaces | yes — stated as the rule                       | yes — core declares both port directions |
  | Shape              | stack (open or closed)               | rings                                            | rings + "frameworks outermost"                 | core + adapters, no hierarchy            |
  | Interface owner    | nobody in particular                 | inner rings                                      | the boundary's inner side                      | the core                                 |
  | Data crosses as    | whatever it wants                    | service models                                   | DTOs at boundaries                             | boundary models (anti-corruption)        |
  | Real contribution  | vocabulary for responsibility slices | DIP for the masses, rings-as-deployment units    | naming the direction *the* rule, plugin policy | both-direction ports, testability first  |

So: Layered without inversion is the odd one out — its bottom layer is allowed
to be the database, which is precisely the leak Onion and Clean were named to
fix. Onion vs Clean differ by year and by an extra claim (frameworks are
plugins, outermost); Hexagonal differs by refusing the ring picture at all — two
things (core, adapters) instead of four rings. The rest is vocabulary.

The Rust epilogue: all four reduce to **three constructs** — a trait declared by
the inner side, an impl in an outer crate, a wiring point (usually `main`) that
injects. No DI container, no annotations, no base classes; the Rust language
never needed the framework ecosystem the brands were sold with.

## The Rust Shape

Two snippets: the common denominator, and the artifact that actually
distinguishes a serious family project from a vocabulary choice — the
enforcement test.

```rust,warn
// The common denominator of all four brands: the inner side declares the
// trait and the policy, the outer side implements, the wiring point injects.
mod policy {
    pub struct Qc {
        pub kept: usize,
        pub dropped: usize,
    }

    /// A port: policy's name for the mechanism it needs.
    pub trait RecordSource {
        fn next_mean_quality(&mut self) -> Option<f64>;
    }

    pub fn summarize(source: &mut dyn RecordSource, min_q: f64) -> Qc {
        let mut qc = Qc { kept: 0, dropped: 0 };
        while let Some(mean) = source.next_mean_quality() {
            if mean >= min_q {
                qc.kept += 1;
            } else {
                qc.dropped += 1;
            }
        }
        qc
    }
}

mod mechanism {
    use crate::policy::RecordSource;

    pub struct MemSource {
        means: std::vec::IntoIter<f64>,
    }

    impl MemSource {
        pub fn new(means: Vec<f64>) -> Self {
            Self { means: means.into_iter() }
        }
    }

    impl RecordSource for MemSource {
        fn next_mean_quality(&mut self) -> Option<f64> {
            self.means.next()
        }
    }
}

fn main() {
    let mut source = mechanism::MemSource::new(vec![35.0, 12.0, 28.0]);
    let qc = policy::summarize(&mut source, 20.0);
    assert_eq!((qc.kept, qc.dropped), (2, 1));
}
```

Write that file today and you have all four architectures — and none of them.
Nothing stops `policy` from also using `std::fs`: inside one crate the family
rule is honorary. The enforced grade is the same three constructs spread over
crate edges, plus a test that checks the edges stay that way. The miniature
below is the shape of dddrs' real CI test; a brand without an edge check is a
vocabulary choice with a diagram.[^5]

```rust,warn
// The enforcement test, miniaturized: the dependency rule as data. The real
// one (dddrs `crates/server/tests/layers.rs`) runs `cargo metadata` and
// asserts this table for every workspace crate, plus framework confinement.
#[derive(PartialEq)]
struct Edge {
    from: &'static str,
    to: &'static str,
}

fn allowed(by: &'static str) -> &'static [&'static str] {
    match by {
        "domain" => &[],
        "application" => &["domain"],
        "adapters" => &["application", "domain"],
        "server" => &["domain", "application", "adapters"],
        other => panic!("define the dependency boundary for {other}"),
    }
}

fn violations(edges: &[Edge]) -> Vec<&'static str> {
    edges
        .iter()
        .filter(|e| !allowed(e.from).contains(&e.to))
        .map(|e| e.from)
        .collect()
}

fn main() {
    let ok = [
        Edge { from: "application", to: "domain" },
        Edge { from: "server", to: "adapters" },
    ];
    assert!(violations(&ok).is_empty());
    let bad = [Edge { from: "domain", to: "adapters" }];
    assert_eq!(violations(&bad), vec!["domain"]);
}
```

The no-catch-all `panic!("define the dependency boundary for {other}")` arm is
the same trick the FCIS rejection tables use ([fcis-in-rust](fcis-in-rust.md)): a new crate is
a compile/test failure until someone decides which ring it lives in. Which
boundaries deserve crate edges at all is the reuse question, not the brand
question — [prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md).

## Where they show up

- **dddrs** — the enforced grade: `crates/server/tests/layers.rs` at `435f182`
  is a unit test named `workspace_dependencies_point_inward`: it runs
  `cargo metadata`, keeps a per-crate allow-list (`domain` may depend on nothing
  in the workspace, `application` only on `domain`,
  `infrastructure`/`presentation` on `application`+`domain`, `server` on all),
  and additionally confines frameworks — `axum` may only appear in
  presentation/server, `sqlx` only in infrastructure.[^5]
- **buckpal-rust** — the naming evidence: its README title describes the same
  tree as a "Hexagonal/Onion/Clean Architecture" example.[^6] The tree is
  Martin's diagram: aggregates and value objects under `domain/src/ar/` and
  `domain/src/vo/`; both port directions declared by the middle
  (`application/src/inbound_ports.rs`, `application/src/outbound_ports.rs`,
  `application/src/send_money_use_case.rs`); `adapters-inbound/rest/` and
  `adapters-outbound/persistence/` implementing them; `main/` wires and owns the
  integration test.[^6] (AGPL-3.0: structure described, no code copied.)
- **clean-architecture-with-rust** — the third name for the port:
  `crates/application/src/gateway/repository/thought.rs` calls its persistence
  interface a *gateway* (`pub trait Repo`), use cases live one file per action
  under `crates/application/src/usecase/`, and the storage crate ships two
  driven adapters (`crates/db/src/in_memory.rs`,
  `crates/db/src/json_file/`).[^7] Three brands, three vocabularies, one
  pattern. (Unlicensed: link and describe only.)
- **rust-onion-example** — rings as crates: five workspace crates (`domain`,
  `infra`, `use_case`, `presentation`, `di`), with a dedicated composition crate
  that hands out ready use cases, and DTOs in `use_case` so domain types never
  cross into `presentation`.[^8] (Unlicensed: link and describe only.)
- **cookiecutter-rust-actix-clean-architecture** — the honorary grade, as a
  template: one crate whose modules are named `domain`, `services`,
  `infrastructure`, `api`, plus `src/container.rs` for wiring; the direction is
  a convention every user of the template must keep by hand, because any module
  can `use` any other module in the same crate.[^9]

## When NOT to use the family argument

- **Picking the brand before the boundary.** The only question with teeth is
  where crate edges go — reuse and enforcement, both —
  [prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md). The brand is the report you file
  afterwards.
- **No enforcement appetite.** If no CI test or crate edge guards the direction,
  the architecture is the honorary grade and erodes to "mostly points inward"; a
  plain module tree with honest naming ([modules-as-interfaces-in-rust](../../../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md)) has
  the same enforcement and half the files.
- **One use case, one adapter, one client.** Every port you name is an
  indirection with exactly one implementation; the family pays off when the
  second adapter, second client, or second persistence format is real
  ([hexagonal-in-rust](hexagonal-in-rust.md)).
- **Résumé-driven rings.** Projects with `ports/`, `gateways/`, and `adapters/`
  directories that all contain one in-memory map have paid the vocabulary tax
  and bought nothing.

## Neighbors

- This note is the deferral target for the family members' own Neighbors
  sections: [layered-in-rust](layered-in-rust.md), [onion-in-rust](onion-in-rust.md),
  [clean-architecture-in-rust](clean-architecture-in-rust.md), [hexagonal-in-rust](hexagonal-in-rust.md).
- vs. **vertical slice**: the family cuts horizontally by dependency direction;
  slices cut vertically by feature — composable, since each slice can hold its
  own inward-pointing mini-arrows ([vertical-slice-in-rust](vertical-slice-in-rust.md)).
- vs. **core + thin clients**: a topology (how many processes share a core), not
  an internal structure — any family member can live inside it
  ([core-plus-thin-clients-in-rust](core-plus-thin-clients-in-rust.md)).

## Related

- [prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md) — crate edges are the family rule's
  only compiler-visible form, and reuse is the reason to make one
- [modules-as-interfaces-in-rust](../../../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md) — what a family boundary actually is inside
  a single crate (visibility, i.e. nothing automatic)
- [hexagonal-in-rust](hexagonal-in-rust.md) — the family member that refuses rings: core plus
  two-directional ports
- [layered-in-rust](layered-in-rust.md) · [clean-architecture-in-rust](clean-architecture-in-rust.md) · [onion-in-rust](onion-in-rust.md) — the
  member notes, each with its own repo evidence

## References

[^1]: Alistair Cockburn, *Hexagonal Architecture* (ports and adapters, described
    mid-2000s). <https://alistair.cockburn.us/hexagonal-architecture/>.

[^2]: Martin Fowler, *Patterns of Enterprise Application Architecture*
    (Addison-Wesley 2002) — the presentation/domain/data-source layering the
    book is structured around; written up as the bliki pattern *Presentation
    Domain Data Layering*.
    <https://martinfowler.com/bliki/PresentationDomainDataLayering.html>.

[^3]: Jeffrey Palermo, *The Onion Architecture* (blog series, July 2008).
    <https://jeffreypalermo.com/2008/07/the-onion-architecture-(part-1)/>.

[^4]: Robert C. Martin, *The Clean Architecture* (blog, 2012-08-13) — the
    Dependency Rule and its presentation as the common rule of hexagonal, onion,
    and DI styles.
    <https://blog.cleancoder.com/uncle-bob/2012-08-13/the-clean-architecture.html>
    (canonical href as linked from the blog's own index. Re-checked at project
    Close 2026-12-31: the endpoint still 404s from the author's network and
    Wayback holds no snapshot of the article page — but live web-search indexes
    serve the page at this URL with the Dependency Rule text verbatim, and the
    2017 book carries the same rule, so the citation stands as bibliographic and
    the quoted rule is corroborated, never solely sourced).

[^5]: iktakahiro, *dddrs* (MIT) — `crates/server/tests/layers.rs` at commit
    `435f182`, cited and opened; the miniaturized edge-check above adapts its
    idea (a dependency-direction table as data) with original code:
    <https://github.com/iktakahiro/dddrs>.

[^6]: schneidersteve, *buckpal-rust* — **AGPL-3.0**: directory structure and
    README title described, zero code copied or adapted; `domain/`,
    `application/`, `adapters-inbound/rest/`, `adapters-outbound/persistence/`,
    `main/` at commit `7999ad3`:
    <https://github.com/schneidersteve/buckpal-rust>.

[^7]: flosse, *clean-architecture-with-rust* — **no license (all rights
    reserved)**; structure described only: `crates/application/`, `crates/db/`,
    `crates/adapter/` at commit `3a2f2ba`:
    <https://github.com/flosse/clean-architecture-with-rust>.

[^8]: pocket7878, *rust-onion-example* — **no license (all rights reserved)**;
    structure described only: `domain/`, `infra/`, `use_case/`, `presentation/`,
    `di/` at commit `bf79c8a`:
    <https://github.com/pocket7878/rust-onion-example>.

[^9]: Microsoft, *cookiecutter-rust-actix-clean-architecture* (MIT) —
    `{{cookiecutter.repo_name}}/src/` module layout and `src/container.rs` at
    commit `9cedb0a`, cited and opened:
    <https://github.com/microsoft/cookiecutter-rust-actix-clean-architecture>.
