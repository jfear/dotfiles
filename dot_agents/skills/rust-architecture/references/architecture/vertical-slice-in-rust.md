<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/vertical-slice-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Vertical slice architecture in Rust — the cut is by use case, not by direction: a slice is one module owning its request, logic, handler, and tests; the language gives the cohesion for free and polices the isolation only where a slice becomes a crate

> TL;DR: a vertical slice puts every concern of one request in one place and
> shares as little as possible between requests (Bogard, 2018); in Rust a slice
> is literally just a module — handlers are plain functions, the router is a
> match, and no mediator or container ever shows up — but the feature tree is
> convention, not compiler: the cross-slice rule becomes enforceable the day a
> slice becomes a workspace crate — a step none of the three evidence repos
> takes.

## The design (origin)

Jimmy Bogard named Vertical Slice Architecture in an April 2018 post, and the
origin story is a conversion: a long-lived project started on onion
architecture, "within a couple of months, the cracks started to show", and the
team moved to CQRS and to "building our architectures around vertical slices
instead of layers (whether flat or concentric, it's still layers)".[^1] His
diagnosis of the whole layer family (layered, onion, clean): monolithic in
approach, mock-heavy, with rigid dependency rules that are "rarely useful" in
practice and produce abstractions that shouldn't exist — "Controller MUST talk
to a Service that MUST use a Repository".[^1]

The replacement: an architecture "built around distinct requests, encapsulating
and grouping all concerns from front-end to back" — you take the n-tier or
hexagonal diagram and remove the gates and barriers across those layers,
coupling instead along the axis of change.[^1] The whole rule in one bolded
line: **minimize coupling between slices, and maximize coupling in a
slice**.[^1]

```text
      layers: cut across features          slices: cut along features

      ┌───────────────────────────┐        ┌─────────┐ ┌─────────┐
      │        HTTP layer         │        │   add   │ │  list   │
      ├───────────────────────────┤        │   task  │ │  tasks  │
      │        domain layer       │        ├─────────┤ ├─────────┤
      ├───────────────────────────┤        │ handler │ │ handler │
      │         data layer        │        │  logic  │ │  logic  │
      └───────────────────────────┘        │  store  │ │  store  │
                                           └─────────┘ └─────────┘
        one feature change edits             one feature change
        all three rows                       edits one column
```

Each slice decides for itself how best to fulfill its request: start simple
(Fowler's Transaction Script), refactor toward a richer pattern only when code
smells appear *in that slice's* business logic — so a new feature "only adds
code, you're not changing shared code and worrying about side effects".[^1]

## The dependency rule

Bogard's rule is about coupling *direction*: maximize it inside a slice,
minimize it between slices.[^1] Note what it is not: no inward arrow, no
concentric rings, no statement that UI may know domain but not the reverse.
Vertical slice is a grouping rule answering "what lives in one folder", while
[dependency-rule-family-compared](dependency-rule-family-compared.md) answers "where do arrows point" — the two
axes are independent, and one codebase holds opinions on both. For Rust that
split decides everything about enforcement:

- **Slice as a module in one crate — honorary.** Visibility gives the cohesion
  half for free: a slice exposes one handler, its internals stay private
  ([modules-as-interfaces-in-rust](../../../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md)). Nothing stops a sibling slice from
  `use`-ing those internals; "don't import across slices" lives in code review.
- **Slice as a workspace crate — enforced.** The dependency lists *are* the
  allowed-coupling table: a cross-slice edge requires editing `Cargo.toml` and
  passing a build, and the `cargo metadata` edge test from
  [dependency-rule-family-compared](dependency-rule-family-compared.md) §The Rust Shape can forbid even slices
  that depend on the same shared kernel from importing each other.

The Rust amendment Bogard never needed: his ecosystem ships the design with a
mediator (his own MediatR) because per-request handler classes must be wired
through interfaces by a container. Rust's mediator is `enum Command` plus a
match — dispatch is code, not registration — so the shape below has one fewer
moving part than the .NET original. The evidence repos agree: both ship route
tables that name handler functions directly, no registry anywhere.[^2] [^3]

## The Rust Shape

A FASTQ tool with two commands is the smallest honest case for the running
example — the same *filter + QC summary* pipeline the pipes-and-filters note
streams, here cut by use case instead of by stage:

```rust,warn
// Two vertical slices over one shared kernel. Each slice owns its
// request type, its logic, and its output; the router is a match, not
// a mediator. In a real crate, `shared` and the two `run` functions
// would be the only public surface.

mod shared {
    /// Parse-don-validate: parsed records are the only value slices
    /// exchange; malformed input never reaches a slice.
    #[derive(Debug, Clone, PartialEq)]
    pub struct Record {
        pub id: String,
        pub bases: String,
        pub quals: Vec<u8>, // Phred+33, length-checked at parse
    }

    /// Snippet FASTQ: one line "id ACGT !!!!", lengths matched.
    pub fn parse(line: &str) -> Option<Record> {
        let mut fields = line.split_whitespace();
        let id = fields.next()?.to_string();
        let bases = fields.next()?.to_string();
        let quals = fields.next()?.as_bytes().to_vec();
        if quals.len() != bases.len() {
            return None;
        }
        Some(Record { id, bases, quals })
    }
}

mod filter {
    use crate::shared::Record;

    pub struct Request {
        pub min_quality: u8,
    }

    /// The slice's functional core. The same min-quality test also
    /// appears in the qc slice, on purpose — see the prose below.
    fn passes(record: &Record, min_quality: u8) -> bool {
        record
            .quals
            .iter()
            .map(|q| q.saturating_sub(33)) // stored Phred+33
            .min()
            .unwrap_or(0)
            >= min_quality
    }

    pub fn run(request: &Request, records: Vec<Record>) -> Vec<Record> {
        records
            .into_iter()
            .filter(|record| passes(record, request.min_quality))
            .collect()
    }
}

mod qc {
    use crate::shared::Record;

    #[derive(Debug, PartialEq)]
    pub struct Summary {
        pub records: usize,
        pub low_quality_records: usize,
    }

    pub fn run(records: Vec<Record>) -> Summary {
        let mut summary = Summary {
            records: 0,
            low_quality_records: 0,
        };
        for record in records {
            summary.records += 1;
            let min = record
                .quals
                .iter()
                .map(|q| q.saturating_sub(33)) // the same test, in this slice
                .min()
                .unwrap_or(0);
            if min < 20 {
                summary.low_quality_records += 1;
            }
        }
        summary
    }
}

enum Command {
    Filter { min_quality: u8 },
    Qc,
}

/// The router: explicit dispatch, zero registrations, no crate for it.
fn dispatch(command: Command, records: Vec<shared::Record>) -> String {
    match command {
        Command::Filter { min_quality } => {
            let request = filter::Request { min_quality };
            format!("kept {}", filter::run(&request, records).len())
        }
        Command::Qc => format!("{:?}", qc::run(records)),
    }
}

fn main() {
    let records = || {
        ["a ACGT !!!!", "b ACGT 5555", "c GG !!"]
            .into_iter()
            .filter_map(shared::parse)
            .collect::<Vec<_>>()
    };

    // '!' is Phred 0, '5' is Phred 20: filter keeps exactly record b.
    assert_eq!(
        dispatch(Command::Filter { min_quality: 20 }, records()),
        "kept 1"
    );
    assert_eq!(
        dispatch(Command::Qc, records()),
        "Summary { records: 3, low_quality_records: 2 }"
    );
    // A malformed record is rejected by the kernel, not by a slice.
    assert_eq!(shared::parse("d ACGT !!"), None);
}
```

Why Rust takes this shape: a slice's public surface is one `pub fn run`, and
visibility already enforces it, so the idiomatic rendering of "encapsulate all
concerns of a request" is a plain module with a plain function.[^2] The
duplicated min-quality test in `filter::passes` and `qc::run` is the doctrine,
not sloppiness: Bogard's rule prefers tolerating duplication to premature
between-slice sharing, and prescribes the fix as a refactor when the duplication
starts lying — push it down into the kernel as a `Record` method.[^1] When the
kernel is parse-don-validate types ([parse-dont-validate-in-rust](../../../rust-patterns/references/patterns/parse-dont-validate-in-rust.md)) rather than
raw strings, slices can't even re-check what the parse proved.

## Where it shows up

- **func-core-feature-example** — the slice as shipped, at `75986f0`: the README
  describes "Rust with a vertical slice architecture" and the tree says the same
  — everything the `track_asset` feature needs lives in
  `src/features/track_asset/`: `model.rs` (request/response DTOs and the
  geofence enums), `logic.rs` (the two pure decision functions the FCIS note
  cites), `handler.rs` (the actix endpoint with its SQL inline), and `tests.rs`
  collocated with the logic it tests; `mod.rs` re-exports exactly
  `track_endpoint`, and `src/features/mod.rs` registers the slice's route
  directly under a `/track` scope — the router is a function naming a
  handler.[^2] Between-slice coupling: `src/shared/` (a db pool and an error
  type) and nothing else. (MIT; the snippet above is original, no code adapted.)
- **vertical-slice-rust** — the brand at honorary grade, at `b037aaa`, read
  honestly (unlicensed: describe and cite only). The README announces "Vertical
  Slice Architecture with Rust … plus a basic CQRS", but the opened tree is
  *layer-first*: `src/application`, `src/domain`, `src/infrastructure`,
  `src/presentation`, plus generated sea-orm `entity` and `migration` crates;
  the feature axis (auth, user) reappears **one level down inside every
  layer**.[^3] What is genuinely slice-shaped is the file granularity: one use
  case per file — `src/application/user/commands/create_user_command.rs` holds
  `CreateUserCommand`, its response type, and a
  `CreateUserCommandHandler::handle` that reaches into the ORM directly — with a
  thin `#[post("")] execute` controller in `presentation/rest/user/`, a shared
  `BaseQueryHandler` trait in infrastructure, and every route wired by name in
  `src/routes.rs`. Per-request encapsulation, yes; per-request folders, no: here
  the doctrine degenerated to "one class per command" while the layer gates
  stayed exactly where the onion left them.[^3]
- **todo-cli-rs** — the screaming-architecture grade, at `07d7b2b` (unlicensed:
  describe and cite only). The crate root's first word is the feature:
  `src/lib.rs` exposes only `pub mod tasks`, and inside `src/tasks/` the slice
  carries its own complete hexagonal microstructure — `domain/`,
  `application/use_cases/` (each use case a command struct, a trait, and a
  generic-over-repository service, e.g. `add_task.rs` over the `TaskRepository`
  port in `ports/outputs/`), `adapters/{cli,persistence,tui}` around it.[^4]
  `docs/architecture.md` self-describes as "Hexagonal + Screaming
  Architecture"[^4] — the top level screams the domain, not the layers — and the
  slice reading follows directly: a second feature adds another `src/<feature>/`
  folder owning its own layers, so layers are an *intra-slice convention*. The
  wave-1 hexagonal note cites the same repo for its ports; same tree, different
  axis.[^5]

Three repos, three grades of one idea — folder-per-feature, feature-named root,
file-per-use-case — and none of them makes cross-slice imports fail to compile.
That's the honest headline of this design in every language.

## When NOT to use it

- **The domain is genuinely shared.** If every command works over one model
  under one set of invariants — coordinates, genomic intervals, specimen
  identifiers — per-slice logic duplicates rules that must change in lockstep,
  and the duplication Bogard blesses becomes the bug source. His own caveat
  travels: the style "assumes that your team understands code smells and
  refactoring" and is "likely not for you" if it doesn't.[^1] When the domain
  model *is* the product, cut domain-first and let features be packages inside
  it — the family's home turf ([dependency-rule-family-compared](dependency-rule-family-compared.md)).
- **Small tools.** One feature means one slice means the whole program; the
  grouping decision is vacuous. [modules-as-interfaces-in-rust](../../../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md) already covers
  how to lay out a single-use-case CLI.
- **When you won't pay for isolation.** If slices stay modules, the
  between-slice rule is a review norm that the next deadline overrules;
  crate-per-slice plus the edge test ([dependency-rule-family-compared](dependency-rule-family-compared.md),
  [prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md)) is the only compiler-visible version.
  Adopt the vocabulary without the crates knowingly, not by drift.
- **Uniformity has value you give up.** The family's rigid "every handler looks
  the same" is onboarding-friendly and audit-friendly; slices deliberately trade
  it for per-slice freedom — a reviewer must now read each slice to know its
  style. Teams navigating by architecture-uniformity lose something real.

## Neighbors

- vs. **the dependency-rule family**: orthogonal questions, combinable answers —
  the family orders arrows inward; slices order folders along the change axis.
  Bogard named his design by quitting onion, but the Rust evidence shows the
  merge (todo-cli-rs: layers inside a feature). One-paragraph differences:
  [dependency-rule-family-compared](dependency-rule-family-compared.md).
- combines-with **FCIS**: the slice is where you put a functional core —
  func-core-feature-example is precisely a vertical-slice layout *of* FCIS
  modules ([fcis-in-rust](fcis-in-rust.md)).
- vs. **hexagonal**: hexagonal builds the gate between domain and mechanisms
  (ports); the slice doctrine is removing gates *within* a use case and trusting
  cohesion; the two disagree about `shared/` growth more than about anything
  ([hexagonal-in-rust](hexagonal-in-rust.md)).
- combines-with **CQRS**: command and query types per use case is the slice's
  natural unit; modeled as value effects, that's [command-in-rust](../../../rust-patterns/references/patterns/command-in-rust.md).
- vs. **plugin/microkernel**: both cut by feature; the microkernel puts a hard
  runtime boundary (a loaded plugin) between features, the slice puts a folder
  ([plugin-microkernel-in-rust](plugin-microkernel-in-rust.md)).

## Related

- [modules-as-interfaces-in-rust](../../../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md) — the slice's public surface is one handler;
  visibility is the only half of the rule Rust actually enforces
- [dependency-rule-family-compared](dependency-rule-family-compared.md) — the orthogonal axis, and the edge-test
  machinery a serious slice isolation would reuse
- [fcis-in-rust](fcis-in-rust.md) — the recommended inside-of-a-slice shape
- [command-in-rust](../../../rust-patterns/references/patterns/command-in-rust.md) — the per-slice request type, as a value
- [prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md) — the slice→crate decision, priced

## References

[^1]: Jimmy Bogard, *Vertical Slice Architecture*, jimmybogard.com, 2018-04-19 —
    onion-origin story, the coupling rule quoted verbatim, Transaction Script
    start-simple, "new features only add code", and the refactoring-skill
    caveat; fetched and opened:
    <https://www.jimmybogard.com/vertical-slice-architecture/>.

[^2]: ricofritzsche, *func-core-feature-example* (MIT) — `README.md`
    (vertical-slice claim), `src/features/mod.rs`,
    `src/features/track_asset/{mod,model,logic,handler,tests}.rs`,
    `src/shared/`, `src/lib.rs` at commit `75986f0`, cited and opened:
    <https://github.com/ricofritzsche/func-core-feature-example>.

[^3]: akachida, *vertical-slice-rust* — **no license (all rights reserved)**;
    structure described only, zero code copied: `README.md`,
    `src/{application,domain,infrastructure,presentation}`,
    `src/application/user/commands/create_user_command.rs`,
    `src/presentation/rest/user/create_user_controller.rs`,
    `src/infrastructure/rest/base_query_handler.rs`, `src/routes.rs`, workspace
    `Cargo.toml` (entity/migration members) at commit `b037aaa`:
    <https://github.com/akachida/vertical-slice-rust>.

[^4]: rafafrdz, *todo-cli-rs* — **no license (all rights reserved)**; paths
    cited, structure paraphrased, zero code copied: `src/lib.rs`,
    `src/tasks/mod.rs`, `src/tasks/application/use_cases/add_task.rs`,
    `src/tasks/ports/outputs/`, `src/tasks/adapters/`, `docs/architecture.md` at
    commit `07d7b2b`: <https://github.com/rafafrdz/todo-cli-rs>.

[^5]: The same repo's ports/adapters reading: [hexagonal-in-rust](hexagonal-in-rust.md) §Where it
    shows up (wave 1).
