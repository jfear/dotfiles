<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/hexagonal-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Hexagonal architecture (ports and adapters) — the diagram Rust was always drawing: traits are the ports and the crate edge is the dependency arrow — worth its ceremony only when a second driver or adapter is real

> TL;DR: ports are plain traits the domain declares and adapters are the outer
> types that implement them, so Rust gives the architecture its skeleton for
> free and needs no DI container; but with one CLI and one storage format, the
> traits are indirection with no second implementation — the design earns its
> keep the day a TUI, a library consumer, or a swap of the persistence format
> shows up.

## The design (origin)

Alistair Cockburn's **ports and adapters** (mid-2000s): an application is a
hexagon whose edges are *ports* — interfaces for everything it does — with
*driving* (primary) adapters on one side calling in (CLI, HTTP, tests) and
*driven* (secondary) adapters on the other implementing out (database, clock,
filesystem).[^1] The goals Cockburn lists: the app is testable with no UI, no
database, no external services at all, and the technology side is swappable
because the domain only knows the port. In **Rust** the fit is unusually exact:
the port is a `trait`, driving adapters hold `dyn` trait objects of an inbound
trait, driven adapters implement an outbound trait, and the crate dependency
graph enforces the arrow — no Spring, no annotations, no registry.

```text
   driving adapters          ports            domain            ports        driven adapters

   ┌─────────┐   ┌───────────────┐        ┌───────────┐   ┌───────────────┐   ┌──────────┐
   │   CLI   │──▶│  QcTool       │───────▶│  Filter   │──▶│SeqSource      │◀──│ FASTQ    │
   ├─────────┤   │ (inbound      │        │  service  │   │ (outbound     │   │ reader   │
   │   TUI   │──▶│  trait)       │        │           │◀──│  trait)       │   ├──────────┤
   ├─────────┤   └───────────────┘        └───────────┘   ├───────────────┤   │  JSON    │
   │ lib use │                                           │ Clock         │◀──│  file    │
   └─────────┘                                           └───────────────┘   └──────────┘
        dependencies ────────────────────────────────────────────────────▶ point inward
```

## The dependency rule

Source dependencies point toward the domain: the domain crate depends on no
adapter crate; adapters depend on the domain (to implement its traits), never
the reverse; and exactly one place — the **composition root**, the binary's
`main` — names concrete adapters and wires them.[^1] The Rust enforcement fact:
this is real only at **crate granularity**. Inside one crate any module may
import anything reachable (extern crates included), so a "domain module" can
always reach for `sqlx`. The enforceable rendering is therefore: domain types +
port traits in their own crate, adapters in sibling crates that list it as a
dependency — see [modules-as-interfaces-in-rust](../../../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md) for what module boundaries
*can* do and [prefer-small-single-purpose-crates](../../../rust-review/references/idioms/prefer-small-single-purpose-crates.md) for when to pay the crate
cost.

## The Rust Shape

Ports are traits with no magic; the service is a struct generic over (or trait
boxed on) the driven ports; the composition root is the only code that knows
concrete types. The running example — filter records, count kept/dropped; the
CLI is one driving adapter, a test fake and a FASTQ reader are driven adapters:

```rust,warn
// Driving (inbound) port: what any client calls.
pub trait QcTool {
    fn run(&mut self) -> Report;
}

// Driven (outbound) ports: what the domain asks of the world.
pub trait SequenceSource {
    fn next_quality(&mut self) -> Option<Quality>;
}

pub struct Quality {
    pub mean: f64,
    pub len: usize,
}

pub struct Report {
    pub kept: usize,
    pub dropped: usize,
}

// The domain service: owns no concrete type, names no file format.
pub struct FilterCore<S: SequenceSource> {
    source: S,
    min_q: f64,
}

impl<S: SequenceSource> QcTool for FilterCore<S> {
    fn run(&mut self) -> Report {
        let (mut kept, mut dropped) = (0usize, 0usize);
        while let Some(record) = self.source.next_quality() {
            if record.len > 0 && record.mean >= self.min_q {
                kept += 1;
            } else {
                dropped += 1;
            }
        }
        Report { kept, dropped }
    }
}

// A driven adapter: the only code here that knows FASTQ's Phred+33 exists.
struct QualityLines(std::vec::IntoIter<String>);

impl SequenceSource for QualityLines {
    fn next_quality(&mut self) -> Option<Quality> {
        let line = self.0.next()?;
        let sum: u32 = line.chars().map(|c| c as u32 - 33).sum();
        Some(Quality { mean: sum as f64 / line.len().max(1) as f64, len: line.len() })
    }
}

// The composition root: the only place naming the concrete adapter.
fn main() {
    let lines = vec!["IIIII".to_string(), "!!!!".to_string()];
    let mut tool = FilterCore { source: QualityLines(lines.into_iter()), min_q: 20.0 };
    let report = tool.run();
    assert_eq!((report.kept, report.dropped), (1, 1));
}
```

Why this shape: constructor injection is just function arguments — no container
exists because Rust has no runtime classpath to scan; dynamic swapping wants
`dyn` (often `Arc<dyn Clock>`), test-time polymorphism wants generics, and both
satisfy the same port trait. Mocking is a proc-macro on the port:
blueprint-hexagonal-rust annotates its three driven ports `#[automock]`
(mockall) and gets injectable fakes for free.[^2] The deterministic-time trick —
domain calls a `Clock` port instead of `Utc::now()` — is the cli-starter's
stated reason for its outbound port, tested against a `FixedClock`.[^3] The
fakes get cheap in the same way at the transport level for client/server cores:
`in-process-transport-test-seam`.

## Where it shows up

- **blueprint-hexagonal-rust** at `ab6a8af` — two crates, arrow verifiable:
  `domain/src/executor/ports/primary.rs` (inbound `TaskSchedulerPort`),
  `ports/secondary.rs` (`TaskStoragePort`, `TaskExecutionPort`,
  `IdGeneratorPort`, each `#[automock]`), service holds
  `&mut dyn TaskStoragePort` in `service/task_execution.rs`; adapters in
  `infra/src/secondary/adapter/` (diesel storage, memory storage, uuid id
  generator); `infra/Cargo.toml` lists the domain crate, `domain/Cargo.toml`
  lists no infra.[^2]
- **rust-cli-starter** at `475c22d` — a cookiecutter template, i.e. someone
  packaged this as the default start for a new CLI: `crates/core` = hexagon
  center (port traits `ports/driving.rs`, `ports/driven.rs` + parse-don't-
  validate newtypes), `crates/domain` = services implementing the driving port
  over `Arc<dyn Clock>`, `crates/app/src/main.rs` = composition root whose doc
  comment is literally "the only place that names concrete adapters".[^3]
- **todo-cli-rs** at `07d7b2b` (unlicensed — describe only) — the second driver
  arriving in practice: `src/tasks/ports/`, `src/tasks/adapters/cli/`,
  `src/tasks/adapters/tui/` (ratatui), `src/tasks/adapters/persistence/`
  (in-memory **and** JSON-file repositories), `src/tasks/application/use_cases/`
  between ports and domain — two driving adapters and swappable storage over one
  use-case layer, which is the trigger condition below.[^4]
- **hexarch** at `522c4a2` — *negative space, recorded honestly*: the repo's
  `README.md` is the complete checkout at that commit (no `Cargo.toml`, no `.rs`
  files); the article's tiered code lives on branches the shallow clone does not
  carry. Cite it as a pointer to the article, not as code.[^5]

## When NOT to use it

- **One driver, one storage, no second in sight.** Each use case then costs a
  trait, a composition wiring, and a pointer hop, for zero swaps. The hexarch
  article's own ladder says as much for small apps — its middle rung (handlers
  separated from a repository, no ports) is "recommended for apps without
  significant domain logic".[^5]
- **The swaps are fake.** If the "swappable" database will never swap and the
  fake exists only to mirror the trait, you are testing mock behavior — prefer
  the real thing behind a small function, or an in-process seam where a process
  boundary is real (`in-process-transport-test-seam`).
- **Costs that don't shrink:** every port is a trait object or a generic
  parameter that appears in every signature it touches; error models have to
  work across the boundary; newcomers must learn your port vocabulary before
  finding any behavior.
- It composes badly with feature-first code unless you decide per feature — see
  [vertical-slice-in-rust](vertical-slice-in-rust.md).

## Neighbors

- Family: Layered, Onion, Clean share the same inward arrow with different
  circle names — [dependency-rule-family-compared](dependency-rule-family-compared.md) is the one place that sorts
  the differences from the renaming.
- vs. **FCIS**: FCIS walls the world out of the core; hexagonal lets the domain
  *describe* the world as ports it depends on abstractly. A core practicing both
  needs fewer ports, because most "effects" never leave the shell
  ([fcis-in-rust](fcis-in-rust.md)).
- vs. **plugin/microkernel**: adapters are chosen at compile/composition time;
  plugins are discovered at runtime — [plugin-microkernel-in-rust](plugin-microkernel-in-rust.md).

## Related

- [adapter-in-rust](../../../rust-patterns/references/patterns/adapter-in-rust.md) — the object-level move every adapter performs (own the
  adaptee, implement your trait)
- [modules-as-interfaces-in-rust](../../../rust-patterns/references/patterns/modules-as-interfaces-in-rust.md) — what the `pub` surface enforces at `mod`
  level and where it stops short of the crate edge
- `in-process-transport-test-seam` — the port seam when the boundary is a real
  transport
- [dependency-rule-family-compared](dependency-rule-family-compared.md) — where hexagonal actually differs from
  onion/clean/layered
- [fcis-in-rust](fcis-in-rust.md) — stricter core, smaller vocabulary
- [vertical-slice-in-rust](vertical-slice-in-rust.md) — the orthogonal cut (by feature, not direction)

## References

[^1]: Alistair Cockburn, *Hexagonal Architecture* — the origin: ports and
    adapters, driving vs driven, "testable with no UI, no database, no external
    services". <https://alistair.cockburn.us/hexagonal-architecture/>.

[^2]: fteychene, *blueprint-hexagonal-rust* (MIT/Apache-2.0) — ports, service,
    adapters and per-crate deps as cited;
    `domain/src/executor/ports/primary.rs`, `ports/secondary.rs`,
    `service/task_execution.rs`, `infra/Cargo.toml` at commit `ab6a8af`, opened:
    <https://github.com/fteychene/blueprint-hexagonal-rust>.

[^3]: nachog00, *rust-cli-starter* (MIT) — hexagonal cookiecutter;
    `crates/core/src/ports/driving.rs`, `ports/driven.rs`,
    `crates/domain/src/services/health.rs`, `crates/app/src/main.rs` at commit
    `475c22d`, opened: <https://github.com/nachog00/rust-cli-starter>.

[^4]: rafafrdz, *todo-cli-rs* — **no license (all rights reserved)**; paths
    cited, structure paraphrased, zero code copied, at commit `07d7b2b`:
    <https://github.com/rafafrdz/todo-cli-rs>.

[^5]: howtocodeit, *hexarch* — README-only at commit `522c4a2` (checked: the
    tree holds no Rust source; branch-tiered code accompanies the article
    *Master Hexagonal Architecture in Rust*):
    <https://github.com/howtocodeit/hexarch>; article:
    <https://www.howtocodeit.com/articles/master-hexagonal-architecture-rust>.
