<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/clean-architecture-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Clean architecture in Rust — one rule and no container: traits are the boundaries, constructors are the injection, and the bill arrives as a trait-per-use-case tax

> TL;DR: the salvageable core of Clean Architecture is its Dependency Rule —
> source dependencies point inward — and Rust expresses it natively with three
> constructs (inner trait, outer impl, wiring `main`) needing none of the
> framework machinery the brand grew up with; what you actually pay is
> granularity: one trait per use case and a DTO at every boundary, which pays
> off when use cases are many and independently owned, and is dead weight when a
> tool has three commands.

## The design (origin)

Robert C. Martin named it in *The Clean Architecture* essay (2012) and built it
out in the 2017 book: concentric rings — **entities** (enterprise policy), **use
cases** (application-specific workflow), **interface adapters** (controllers,
presenters, gateways), **frameworks & drivers** (HTTP, DB, UI) — with the claim
that hexagonal, onion, and dependency-injection styles are all variations of the
same rule.[^1] The essay's own contribution over its ancestors is naming the
direction *the* rule and declaring the outer rings plugins.[^1]

```text
   +-----------------------------------------------------+
   |  frameworks & drivers    HTTP, SQL, CLI, test rigs  |
   |  +-----------------------------------------------+  |
   |  |  interface adapters   controllers, presenters |  |
   |  |  +-----------------------------------------+  |  |
   |  |  |  use cases    one operation the app offers | |  |
   |  |  |  +-------------------------------------+  |  |  |
   |  |  |  |  entities   enterprise invariants    |  |  |  |
   |  |  |  +-------------------------------------+  |  |  |
   |  |  +-----------------------------------------+  |  |
   |  +-----------------------------------------------+  |
   +-----------------------------------------------------+
              source dependencies: only inward
```

A **use case** is the unit: `SendMoneyToAccount`, `CreateTodo` — workflow with
slots where mechanisms plug in. Family differences vs onion and hexagonal are
sorted once in [dependency-rule-family-compared](dependency-rule-family-compared.md).

## The dependency rule

Source-code dependencies may point only toward inner circles; nothing in an
inner circle may name anything outer.[^1] Control flow still enters from outside
and returns — the rule constrains artifacts, not calls. The classic crossing
trick is dependency inversion: the inner side declares the interface, the outer
side implements it, so the source arrow reverses while the control flow stays
natural. Martin states the rule absolutely: nothing inner may depend on anything
outer, and he presents that as the common rule of the whole family.[^1] Where
the members diverge in practice is how strictly *data* crosses the boundary —
DTOs per boundary, boundary models, or whatever rides along — and the table in
[dependency-rule-family-compared](dependency-rule-family-compared.md) sorts that.

The Rust translation is short because the language already has the parts:

- **The boundary is a `trait`.** Declared by the inner ring (use case or domain
  crate), implemented by an outer crate. No annotations, no scanning, no
  container.
- **The injection is a constructor.** `RunQcImpl::new(Arc<dyn RecordStore>)`;
  the composition root (`main`, or one `build_app` function) is the whole DI
  story — a factory function, not a framework.
- **The enforcement is the crate edge.** Modules inside one crate make the rule
  honorary — any module can `use` any other module's `pub` surface;
  crate-per-ring makes violations uncompilable, and a `cargo metadata` test pins
  the table ([dependency-rule-family-compared](dependency-rule-family-compared.md) §The Rust Shape).

## The Rust Shape

The running example — filter FASTQ records, produce a QC report — as a Clean
application core: an entity, one use case with its input/output types, a port, a
mechanism, and a wiring point:

```rust,warn
// Clean architecture's Rust idiom: the use case declares the trait of what
// it needs (port), is implemented around it, and receives mechanisms from a
// wiring point. This is the entire DI story — no container.
mod entities {
    #[derive(Debug, Clone, PartialEq)]
    pub struct Record {
        pub name: String,
        pub mean_q: u8,
    }

    impl Record {
        /// The invariant lives with the data, not in a service.
        pub fn passes(&self, min_q: u8) -> bool {
            self.mean_q >= min_q
        }
    }
}

mod use_cases {
    use crate::entities::Record;
    use std::sync::Arc;

    /// Output DTO: callers get a report, never domain objects.
    #[derive(Debug, PartialEq)]
    pub struct QcReport {
        pub kept_names: Vec<String>,
    }

    /// A port: the use case's name for the mechanism it needs.
    pub trait RecordStore {
        fn all(&self) -> Vec<Record>;
    }

    /// A use case: one operation the application offers the world.
    pub trait RunQc {
        fn run(&self, min_q: u8) -> QcReport;
    }

    pub struct RunQcImpl {
        store: Arc<dyn RecordStore>,
    }

    impl RunQcImpl {
        pub fn new(store: Arc<dyn RecordStore>) -> Self {
            Self { store }
        }
    }

    impl RunQc for RunQcImpl {
        fn run(&self, min_q: u8) -> QcReport {
            QcReport {
                kept_names: self
                    .store
                    .all()
                    .iter()
                    .filter(|r| r.passes(min_q))
                    .map(|r| r.name.clone())
                    .collect(),
            }
        }
    }
}

mod mechanism {
    use crate::entities::Record;
    use crate::use_cases::RecordStore;

    pub struct MemStore(Vec<Record>);

    impl MemStore {
        pub fn new(records: Vec<Record>) -> Self {
            Self(records)
        }
    }

    impl RecordStore for MemStore {
        fn all(&self) -> Vec<Record> {
            self.0.clone()
        }
    }
}

fn main() {
    use crate::entities::Record;
    use crate::use_cases::{QcReport, RunQc, RunQcImpl};
    use std::sync::Arc;

    let store = Arc::new(mechanism::MemStore::new(vec![
        Record { name: "r1".into(), mean_q: 40 },
        Record { name: "r2".into(), mean_q: 5 },
    ]));
    let qc = RunQcImpl::new(store);
    assert_eq!(qc.run(20), QcReport { kept_names: vec!["r1".into()] });
}
```

Why Rust takes this shape: `dyn Trait` behind `Arc` is exactly the "dependency
on an abstraction" the rule demands, and a trait-object vtable is the runtime
crossing; the `Box`/`Arc` is the boundary itself — you cannot name the concrete
type without the outer crate, so the arrow is visible in the type. The DTO is
the anti-corruption boundary: the HTTP layer consuming `QcReport` never learns
what a `Record` is.

The tax, stated with numbers: at the orthodox granularity every operation buys a
trait, an impl struct, a constructor, and — when the app has a web edge —
extraction glue. dddrs' Todo entity has **seven** use-case traits
(`CreateTodoUseCase` … `DeleteTodoUseCase`) plus a container struct holding all
seven `Arc<dyn …>` and a `FromRef` impl each so axum handlers can extract just
the one they need.[^2] For seven operations on one entity that is nine kinds of
plumbing; the same behavior as functions in a module is two.

## Where it shows up

- **buckpal-rust** — the Java *buckpal* reference project (itself a worked
  example of Martin's book; this port's README: "Inspired by
  thombergs/buckpal")[^3] rendered in Rust, so the tree is the essay drawn:
  aggregates under `domain/src/ar/` (`account.rs`, `activity.rs`) and value
  objects under `domain/src/vo/` (`Money`, `ActivityWindow`); the middle
  declares *both* port directions — `application/src/inbound_ports.rs` (what the
  world may ask) and `application/src/outbound_ports.rs` (what the app needs
  from mechanisms) — with `application/src/send_money_use_case.rs` implementing
  the first against the second; `adapters-inbound/rest/` (Salvo HTTP) and
  `adapters-outbound/persistence/` (SQLx) implement them; `main/` wires all four
  crates and hosts the end-to-end test.[^3] Mockall appears as an application
  dev-dependency and an optional domain feature — the mock-per-port testing
  style the essay assumes, priced in the manifest.[^3] (AGPL-3.0: structure
  described, zero code copied or adapted.)
- **clean-architecture-with-rust** — the vocabulary taken literally: use cases
  are files, one per action (`crates/application/src/usecase/thought/create.rs`,
  `update.rs`, … and the parallel `usecase/area_of_life/` set); ports are called
  **gateways** (`crates/application/src/gateway/repository/thought.rs`,
  `pub trait Repo`); presenters are a first-class directory
  (`crates/adapter/src/presenter/cli.rs`, `presenter/http_json_api/`); storage
  ships two driven adapters (`crates/db/src/in_memory.rs`,
  `crates/db/src/json_file/`) and three binaries (CLI, warp web, egui desktop)
  drive the same application crates.[^4] The second-adapter test this note
  charges you before adopting the style: this repo passes it three times over.
  (Unlicensed: link and paraphrase only — structure described, zero code
  copied.)
- **cookiecutter-rust-actix-clean-architecture** — the brand as scaffold:
  Microsoft's actix template names its modules for the rings
  (`src/domain/{models,services,repositories}`, `src/services/`,
  `src/infrastructure/`, `src/api/`); `src/services/todo.rs` holds
  `TodoServiceImpl { repository: Arc<dyn TodoRepository> }` over a trait
  declared in `src/domain/services/todo.rs`, with the SQLx repository in
  `src/infrastructure/repositories/todo.rs` and wiring in `src/container.rs`
  consumed by `src/create_app.rs`.[^5] Single crate, so the whole dependency
  rule is convention — the honorary grade shipped as a starting point for every
  user of the template.

## When NOT to use it

- **Few use cases.** Trait-per-operation plus DTO-per-boundary is worth it when
  operations multiply and different teams own them; at three commands it is nine
  artifacts for two functions. (Plain functions and enums: [command-in-rust](../../../rust-patterns/references/patterns/command-in-rust.md)
  says exactly when actions-as-values earn their keep — stored, queued, undone;
  "exposed as an operation" is not on that list.)
- **One adapter, ever.** A port with one implementation is indirection with a
  brand name; the mock-per-port test suite replaces the integration tests you no
  longer need and adds a mockall-shaped dependency tree — the second adapter
  (storage format, transport, test double that is *really* a second
  implementation) is what pays.
- **The app is I/O.** Converters, searchers, and pipelines have little
  enterprise policy to ring-fence; composition beats rings
  ([pipeline-composition-in-rust](../../../rust-patterns/references/patterns/pipeline-composition-in-rust.md), [pipes-and-filters-in-rust](pipes-and-filters-in-rust.md)).
- **Small tools with no web edge.** `main` already is the composition root; the
  FCIS split gives the testability win at a fraction of the file count
  ([fcis-in-rust](fcis-in-rust.md)).
- **Feature-first teams.** If features change more often than mechanisms, the
  horizontal rings scatter one feature across four rings; vertical slices keep
  the direction rule inside each feature ([vertical-slice-in-rust](vertical-slice-in-rust.md)).

## Neighbors

- Family: Clean vs Onion vs Layered vs Hexagonal — one paragraph's difference
  lives in [dependency-rule-family-compared](dependency-rule-family-compared.md); short version: Clean is Onion
  (2008) restated in 2012 with the direction made the headline and frameworks
  demoted to plugins.
- vs. **hexagonal**: hexagonal speaks ports and adapters and refuses the ring
  picture; Clean keeps rings and adds use cases as the application's unit of
  behavior ([hexagonal-in-rust](hexagonal-in-rust.md)).
- vs. **FCIS**: an FCIS core decides; a Clean use case *orchestrates* decisions
  plus the workflow around them — a use case that only decides is an FCIS core
  with extra files ([fcis-in-rust](fcis-in-rust.md)).
- combines-with **actor/single-writer**: the use-case handler is a natural
  message handler for one owner task ([actor-single-writer-in-rust](actor-single-writer-in-rust.md)).

## Related

- [command-in-rust](../../../rust-patterns/references/patterns/command-in-rust.md) — the use case *is* a command value; this note's tax
  clause is that note's "when not to bother" list
- [adapter-in-rust](../../../rust-patterns/references/patterns/adapter-in-rust.md) — the outer-ring adapter in language terms: own the
  foreign value, implement your trait over it
- [dependency-rule-family-compared](dependency-rule-family-compared.md) — the family table and the enforcement
  test this note defers to
- [hexagonal-in-rust](hexagonal-in-rust.md) — the sibling that says the same thing with two things
- [onion-in-rust](onion-in-rust.md) — the predecessor brand, same tree

## References

[^1]: Robert C. Martin, *The Clean Architecture* (blog, 2012-08-13) — rings, the
    Dependency Rule, use cases as the unit, frameworks-as-plugins; developed in
    *Clean Architecture: A Craftsman's Guide to Software Structure and Design*
    (Prentice Hall 2017).
    <https://blog.cleancoder.com/uncle-bob/2012-08-13/the-clean-architecture.html>
    (canonical href as linked from the blog's own index. Re-checked at project
    Close 2026-12-31: the endpoint still 404s from the author's network and
    Wayback holds no snapshot of the article page — but live web-search indexes
    serve the page at this URL with the Dependency Rule text verbatim, and the
    2017 book carries the same rule, so the citation stands as bibliographic and
    the quoted rule is corroborated, never solely sourced).

[^2]: iktakahiro, *dddrs* (MIT) — `crates/application/src/todo/` (the seven
    use-case modules) and `crates/presentation/src/todo/handlers.rs`
    (`TodoUseCases` container + `FromRef` impls) at commit `435f182`, cited and
    opened: <https://github.com/iktakahiro/dddrs>.

[^3]: schneidersteve, *buckpal-rust* — **AGPL-3.0**: directory structure
    described only, zero code copied or adapted; `domain/src/ar/`,
    `domain/src/vo/`, `application/src/inbound_ports.rs`,
    `application/src/outbound_ports.rs`,
    `application/src/send_money_use_case.rs`, `adapters-inbound/rest/`,
    `adapters-outbound/persistence/`, `main/` and
    `main/tests/send_money_integration_test.rs` at commit `7999ad3`:
    <https://github.com/schneidersteve/buckpal-rust>.

[^4]: flosse, *clean-architecture-with-rust* — **no license (all rights
    reserved)**; structure described only: `crates/application/src/usecase/`,
    `crates/application/src/gateway/repository/thought.rs`,
    `crates/adapter/src/presenter/`, `crates/db/src/in_memory.rs`,
    `crates/db/src/json_file/`, `src/bin/` at commit `3a2f2ba`:
    <https://github.com/flosse/clean-architecture-with-rust>.

[^5]: Microsoft, *cookiecutter-rust-actix-clean-architecture* (MIT) —
    `{{cookiecutter.repo_name}}/src/services/todo.rs`,
    `src/domain/services/todo.rs`, `src/infrastructure/repositories/todo.rs`,
    `src/container.rs`, `src/create_app.rs` at commit `9cedb0a`, cited and
    opened:
    <https://github.com/microsoft/cookiecutter-rust-actix-clean-architecture>.
