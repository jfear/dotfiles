<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/onion-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Onion architecture in Rust — the rings become crates: Palermo's 2008 fix for leaky .NET layers translates to a workspace and a CI test, and the domain-services ring vanishes

> TL;DR: the onion is the Clean Architecture vocabulary that arrived four years
> early; in Rust its rings are either honorary (modules) or enforced (workspace
> crates with one-way edges), the best demonstration (dddrs) ships the
> enforcement as a unit test over `cargo metadata` — and Palermo's middle
> "domain services" ring has no Rust counterpart worth building, because
> entities here carry their behavior in inherent impls.

## The design (origin)

Jeffrey Palermo named the Onion Architecture in a July 2008 blog series, aimed
squarely at enterprise .NET applications whose "layered" architecture had
leaked: business logic tangled into the UI and the database, untestable without
both.[^1] His fix: concentric rings, dependencies pointing toward the center —

```text
        +---------------------------------------+
        |   service infrastructure              |  UI, DB, web services
        |   +-------------------------------+   |
        |   |   application services        |   |  workflow, orchestration
        |   |   +-----------------------+   |   |
        |   |   |   domain services     |   |   |  interfaces for the model
        |   |   |   +---------------+   |   |   |
        |   |   |   | domain model  |   |   |   |  entities, no dependencies
        |   |   |   +---------------+   |   |   |
        |   |   +-----------------------+   |   |
        |   +-------------------------------+   |
        +---------------------------------------+
              classes in inner layers know
              nothing about outer layers
```

— implemented with dependency inversion, before DIP was common vocabulary: the
inner layers *define* the interfaces (including persistence), the outer layers
implement them.[^1] Martin's 2012 essay presents Clean as the generalization of
this and hexagonal; the family sorting is done once in
[dependency-rule-family-compared](dependency-rule-family-compared.md).

## The dependency rule

Classes in inner rings know nothing about outer rings; where an inner ring needs
a mechanism, it declares an interface and an outer ring implements it, so all
source dependencies point inward.[^1] The one paragraph that matters for Rust:
**a ring is only a real ring if it is a crate.** The grades:

- **Rings as modules in one crate** — honorary. Every module can reach every
  other module's `pub` surface; "domain knows nothing about infrastructure" is a
  wish, restated in `// comments`.
- **Rings as workspace crates** — enforced. A ring crate's `Cargo.toml` lists
  its inward edges; an outward edge closes a dependency cycle and cargo refuses
  to build. The rule needs no test for its *direction*, only for its *table*
  (which crate may name which — the `cargo metadata` check,
  [dependency-rule-family-compared](dependency-rule-family-compared.md) §The Rust Shape).

The Rust-native amendment Palermo never had to face: the **domain-services ring
has nothing to do**. In C# the entity was an anaemic data bag and behavior
needed a home, so the ring of service interfaces was the design's spine. Rust
entities carry their behavior in inherent `impl` blocks — a method on the struct
is not considered infrastructure[^2] — so the rings that survive translation are
three: domain / application / adapters(+wiring). Both repos below ship exactly
that, without a services crate anywhere.

## The Rust Shape

The onion, translated: ring names become crate names, entity behavior stays with
the entity, the application ring declares its ports as traits, and a wiring
point injects mechanisms. Example honesty: a stateful use case doesn't fit the
FASTQ running example, so this shape uses a small task-tracking scenario — the
same kind of app both evidence repos are.

```rust,warn
// The onion translated to Rust: the domain ring carries behavior, the
// application ring orchestrates against ports it declares, a mechanism
// implements them, and the wiring point injects. In a real workspace each
// `mod` is a crate and cargo enforces the arrows.
mod domain {
    #[derive(Debug, Clone, PartialEq)]
    pub struct Task {
        title: String,
        done: bool,
    }

    impl Task {
        pub fn new(title: String) -> Self {
            Self { title, done: false }
        }

        /// Behavior lives on the entity — no domain-services ring needed.
        pub fn complete(&mut self) -> bool {
            let changed = !self.done;
            self.done = true;
            changed
        }

        pub fn title(&self) -> &str {
            &self.title
        }
    }

    /// The domain's name for its persistence mechanism.
    pub trait TaskStore {
        fn find(&self, title: &str) -> Option<Task>;
        fn save(&mut self, task: &Task);
    }
}

mod application {
    use crate::domain::TaskStore;

    pub struct CompleteTask<'a> {
        store: &'a mut dyn TaskStore,
    }

    impl<'a> CompleteTask<'a> {
        pub fn new(store: &'a mut dyn TaskStore) -> Self {
            Self { store }
        }

        /// Returns whether the task flipped to done.
        pub fn execute(&mut self, title: &str) -> bool {
            match self.store.find(title) {
                Some(mut task) => {
                    let changed = task.complete();
                    self.store.save(&task);
                    changed
                }
                None => false,
            }
        }
    }
}

mod mechanism {
    use crate::domain::{Task, TaskStore};

    #[derive(Default)]
    pub struct MemStore(Vec<Task>);

    impl TaskStore for MemStore {
        fn find(&self, title: &str) -> Option<Task> {
            self.0.iter().find(|t| t.title() == title).cloned()
        }

        fn save(&mut self, task: &Task) {
            match self.0.iter_mut().find(|t| t.title() == task.title()) {
                Some(slot) => *slot = task.clone(),
                None => self.0.push(task.clone()),
            }
        }
    }
}

fn main() {
    use crate::application::CompleteTask;
    use crate::domain::{Task, TaskStore};
    use crate::mechanism::MemStore;

    let mut store = MemStore::default();
    store.save(&Task::new("freeze the recipe".into()));

    let first = CompleteTask::new(&mut store).execute("freeze the recipe");
    let second = CompleteTask::new(&mut store).execute("freeze the recipe");
    assert_eq!((first, second), (true, false));
}
```

Why Rust takes this shape: the trait `TaskStore` declared by the domain ring
*is* the inversion Palermo had to argue for in 2008 — a vtable and a lifetime,
not a container and an assembly scan. The application ring's dependency on
`dyn Trait` keeps it compilable with zero knowledge of the mechanism crate. And
the wiring point — Palermo's "service infrastructure" outermost ring — is a
plain function or `main`; a dedicated `di` crate is a vocabulary choice, not a
mechanism.

## Where it shows up

- **dddrs** — the onion, enforced, at `435f182`: a five-crate workspace
  (`domain`, `application`, `infrastructure`, `presentation`, `server`) whose
  README describes it as a DDD + Onion Architecture sample in Rust.[^3] The
  rings are crate edges, and CI checks the table:
  `crates/server/tests/layers.rs` runs `cargo metadata`, keeps a per-crate
  allow-list (`domain` on nothing, `application` on `domain` only,
  `infrastructure`/`presentation` on `application`+`domain`, `server` on all)
  and confines frameworks — `axum` only in presentation/server, `sqlx` only in
  infrastructure.[^3] Ports sit where they're needed: `TodoRepository` in
  `crates/domain/src/todo/repository.rs`, the transactional
  `UnitOfWork`/`UnitOfWorkFactory` in `crates/application/src/uow.rs`.[^3] No
  domain-services crate exists: the entity owns its lifecycle — `Todo::new` and
  the `TodoState` enum in `crates/domain/src/todo/entity.rs`.[^3]
- **rust-onion-example** — the ring recipe spelled out, at `bf79c8a`: five
  crates named `domain` (models + repository traits), `infra` (implementations
  behind a provider, concrete types unexposed), `use_case` (application logic
  plus DTOs so domain objects never cross into outer layers), `presentation`
  (HTTP handlers), and `di` — a dedicated composition crate whose container
  builds ready use cases over boxed repository implementations.[^4] The README
  assigns exactly these roles ring by ring.[^4] (Unlicensed: link and paraphrase
  only — structure described, zero code copied.)

Two repos, same three surviving rings, same wiring-at-the-edge answer; the
difference is dddrs proves its arrows in CI while rust-onion-example declares
them in a README — the honorary/enforced pair again.

## When NOT to use it

- **As a third name for what you already drew.** If the team's vocabulary is
  Clean or hexagonal, onion adds synonyms, not structure —
  [dependency-rule-family-compared](dependency-rule-family-compared.md). Adopt it when *Palermo's* framing (rings,
  "classes in inner layers know nothing") is the picture your team already
  agrees on.
- **Never scaffold the domain-services ring.** It is the C# organ Rust doesn't
  have; a crate full of `trait TodoService` interfaces with one impl each is
  ceremony the language made unnecessary (see §The dependency rule).
- **Small tools.** Five crates for one entity is compile-time tax and import
  gymnastics with one implementation per port; modules carry the same arrows by
  convention until the convention breaks ([modules-as-interfaces-in-rust](../../../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md),
  [prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md)).
- **Feature-first codebases.** Rings scatter one feature across four crates;
  when features change more often than mechanisms, slices keep the mini-arrows
  inside each feature ([vertical-slice-in-rust](vertical-slice-in-rust.md)).
- **Rings you won't enforce.** If crate edges stay modules, the onion is a
  diagram; you were honest as a plain layered stack ([layered-in-rust](layered-in-rust.md)).

## Neighbors

- Family: the one-paragraph difference is in
  [dependency-rule-family-compared](dependency-rule-family-compared.md); short form — Onion (2008) anticipated
  Clean (2012): the same rule with C# vocabulary and a services ring; Martin's
  essay generalizes it.
- vs. **hexagonal**: hexagonal names the seam (ports) instead of the shape
  (rings); an onion outer ring *is* an adapter set ([hexagonal-in-rust](hexagonal-in-rust.md)).
- vs. **layered**: the onion was declared *against* leaky layers — layered
  without inversion is the failure mode Palermo named ([layered-in-rust](layered-in-rust.md)).
- combines-with **clean**: use-case granularity from Clean inside onion rings is
  indistinguishable from Clean ([clean-architecture-in-rust](clean-architecture-in-rust.md)).

## Related

- [prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md) — the ring-as-crate decision is the
  crate-boundary decision: enforce/reuse justifies the edge, brand doesn't
- [dependency-rule-family-compared](dependency-rule-family-compared.md) — the family table, the enforcement test,
  and this note's deferrals
- [clean-architecture-in-rust](clean-architecture-in-rust.md) — the successor brand, same tree
- [layered-in-rust](layered-in-rust.md) — the structure the onion was the fix for
- [modules-as-interfaces-in-rust](../../../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md) — the honorary grade, done well

## References

[^1]: Jeffrey Palermo, *The Onion Architecture* (blog series, July 2008) —
    rings, inward dependencies, inner-declared interfaces, the leaky-layers
    motivation.
    <https://jeffreypalermo.com/2008/07/the-onion-architecture-(part-1)/>.

[^2]: The Rust Programming Language, "Using Struct Methods" (ch. 5) — methods on
    structs are the language's default home for behavior.
    <https://doc.rust-lang.org/book/ch05-03-method-syntax.html>.

[^3]: iktakahiro, *dddrs* (MIT) — `crates/server/tests/layers.rs`,
    `crates/domain/src/todo/repository.rs`, `crates/domain/src/todo/entity.rs`,
    `crates/application/src/uow.rs`, workspace `Cargo.toml` at commit `435f182`,
    cited and opened: <https://github.com/iktakahiro/dddrs>.

[^4]: pocket7878, *rust-onion-example* — **no license (all rights reserved)**;
    structure described only: `domain/`, `infra/`, `use_case/`, `presentation/`,
    `di/` and the README layer roles at commit `bf79c8a`:
    <https://github.com/pocket7878/rust-onion-example>.
