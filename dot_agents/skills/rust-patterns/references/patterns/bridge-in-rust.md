<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/bridge-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Bridge in Rust — split the hierarchy in two only when both halves actually vary *(contested)*

> TL;DR: Bridge is the abstractions-and-backends split, and Rust renders it
> exactly — a generic abstraction over an implementation trait, no pointer
> required — but the sources fall out over how often it earns the split: pattern
> books build it, and the same book's later chapter deletes the implementation
> trait.

## The pattern (OOP origin)

### Intent

Decouple an abstraction from its implementation so the two can vary
independently.[^1]

### Motivation

Some classes carry two independent dimensions of variation at once — remotes
(basic, advanced) each driving devices (TV, radio). Inheriting the
implementation into the abstraction multiplies them: M remotes × N devices need
M × N subclasses. Bridge cuts that to M + N: the abstraction holds a pointer to
an implementation-level interface, and each side grows its own hierarchy.[^1]
[^2]

### Structure

```text
   abstraction axis                    implementation axis
   (what the client uses)              (how the work happens)

  +----------------+                 +--------------------+
  | Abstraction    |  --------*>     | Implementor        |
  |  # impl: ptr   |  holds a        |  + operation()     |  the backend
  +----------------+  pointer        +--------------------+  interface
         ^                                   ^    ^
         |                       implements  |    |
  +----------------+              +-------------+ +-------------+
  | Refined        |              | Concrete    | | Concrete    |
  | Abstraction    |              | Implementor | | Implementor |
  +----------------+              +-------------+ +-------------+

  M refinements + N implementors cover M × N combinations
```

### Consequences

The combination matrix is M + N types instead of M × N; a new device lands
without touching any remote and vice versa. The cost: clients now program
against an indirection they may never exercise, and the split is pure overhead
whenever one of the two axes has only one shape — the Gang of Four (GoF)
themselves assume you know when you have two dimensions, and teams frequently
think they do.[^1]

## The Rust rendering

The two axes become two traits; the abstraction is generic over (or boxed
around) the implementation trait. Design-patterns-rust's remote/device example
is the archetype: `trait Device` with `Tv` and `Radio`; remote behavior written
once as default methods over an accessor, and the remotes generic over any
device — any remote drives any device, and vice versa, with static dispatch
(calls resolved at compile time), no `Box`, no vtable (the runtime dispatch
table).[^2] Williams's calculator display is the runtime-spelling version: a
`Display` abstraction holding `Box<dyn DisplayImplementation>` with
console/HTML/JSON backends.[^3]

Two axes — QC-pipeline frontends × execution backends:

```rust,warn
// The implementation axis: where a step actually runs.
trait Executor {
    fn run(&mut self, cmd: &str) -> String;
}

struct LocalMachine;
struct ClusterSubmit;

impl Executor for LocalMachine {
    fn run(&mut self, cmd: &str) -> String {
        format!("local: {cmd}")
    }
}

impl Executor for ClusterSubmit {
    fn run(&mut self, cmd: &str) -> String {
        format!("sbatch: {cmd}")
    }
}

// The abstraction axis: pipeline behavior written once against
// Executor, generic over it — static dispatch, no box.
struct QcPipeline<E: Executor> {
    executor: E,
    steps: Vec<String>,
}

impl<E: Executor> QcPipeline<E> {
    fn new(executor: E) -> Self {
        Self {
            executor,
            steps: Vec::new(),
        }
    }

    fn add_step(&mut self, cmd: &str) {
        self.steps.push(cmd.to_string());
    }

    fn run_all(&mut self) -> Vec<String> {
        self.steps.iter().map(|s| self.executor.run(s)).collect()
    }
}

// A refined abstraction: same executor axis, extra reporting step.
struct ReportingPipeline<E: Executor> {
    inner: QcPipeline<E>,
    run_tag: String,
}

impl<E: Executor> ReportingPipeline<E> {
    fn new(executor: E, run_tag: &str) -> Self {
        Self {
            inner: QcPipeline::new(executor),
            run_tag: run_tag.to_string(),
        }
    }

    fn run_report(&mut self) -> String {
        let results = self.inner.run_all();
        format!("[{}] {}", self.run_tag, results.join(" | "))
    }
}

fn main() {
    let mut local = QcPipeline::new(LocalMachine);
    local.add_step("fastqc reads.fq");
    assert_eq!(local.run_all(), ["local: fastqc reads.fq"]);

    // The refinement is orthogonal: it pairs with any backend.
    let mut reported = ReportingPipeline::new(ClusterSubmit, "rna-001");
    reported.inner.add_step("samtools sort aln.bam");
    assert_eq!(
        reported.run_report(),
        "[rna-001] sbatch: samtools sort aln.bam"
    );
    println!("2 frontends x 2 backends covered by 4 types, not 4 x 4");
}
```

*(contested)* **Position one — when both axes vary, the split is right.**
Design-patterns-rust presents Bridge as the way to keep the hierarchies
independent: a new class lands on either side while the opposite hierarchy stays
untouched.[^2] Williams builds the two-trait display bridge in chapter 6 for
exactly this reason — the formatting backend is a swappable dimension of an
otherwise stable display abstraction.[^3]

**Position two — usually one axis varies; then the second trait is forwarding
tax.** Williams's own chapter 8 returns to the display code and keeps a single
`trait Display` that `ConsoleDisplay` implements directly — the
`DisplayImplementation` layer is gone.[^4] Every extra trait level costs a round
trip per call and an edit in two places per new message; if the abstraction side
never forks, the flat trait covers the same matrix. The middle that both sources
support: the split is justified per-matrix, not per library — the write-time
rule is [split-bridge-only-when-both-dimensions-vary](../../../rust-review/references/idioms/split-bridge-only-when-both-dimensions-vary.md).

## When it earns its keep

- You can name M ≥ 2 abstraction shapes *and* N ≥ 2 backends that must pair
  freely: frontends × executors, report kinds × renderers, remotes ×
  devices.[^2]
- The pairing happens at runtime (a config selects the backend) and the
  abstraction must stay open to both — hold the backend as `Box<dyn Executor>`
  in the abstraction instead of a generic parameter, as Williams's display does.
- The backend axis crosses a crate boundary and you want the abstraction
  compiled once against your trait, adapters per vendor — the seam doubles as an
  adapter boundary (see [adapter-in-rust](adapter-in-rust.md)).

## When the language ate it

Partly, and quietly: Rust eats the *enforcement* machinery, never the split
itself. GoF's bridge exists because implementation inheritance fuses the two
dimensions; Rust has no implementation inheritance at all, so "coupled by
default" cannot happen — any plain generic struct over a trait is already a
bridge, and the question collapses to whether you need the second trait. The
degenerate case every Rust codebase meets: one abstraction, N backends. That is
not a bridge; it is just a trait, and adding an abstraction-level wrapper type
is the forwarding tax Williams's ch6 shape pays and ch8 deletes.[^4]

```rust
// One abstraction, N backends: the flat trait — no bridge level.
trait Display {
    fn show(&self, qc_line: &str);
}

struct ConsoleDisplay;
struct JsonDisplay;

impl Display for ConsoleDisplay {
    fn show(&self, qc_line: &str) {
        println!("{qc_line}");
    }
}

impl Display for JsonDisplay {
    fn show(&self, qc_line: &str) {
        println!("{{\"qc\": {qc_line:?}}}");
    }
}

// Runtime backend choice costs one `dyn`, nothing more.
fn report(d: &dyn Display, line: &str) {
    d.show(line);
}

fn main() {
    report(&ConsoleDisplay, "per-base quality ok");
    report(&JsonDisplay, "gc bias within bounds");
    let both: Vec<Box<dyn Display>> =
        vec![Box::new(ConsoleDisplay), Box::new(JsonDisplay)];
    assert_eq!(both.len(), 2);
    println!("one axis varied: a trait, not a bridge");
}
```

## Related

- [split-bridge-only-when-both-dimensions-vary](../../../rust-review/references/idioms/split-bridge-only-when-both-dimensions-vary.md) — the write-time rule: the
  split pays only when both axes vary
- [adapter-in-rust](adapter-in-rust.md) — the backend seam is often an adapter over a vendor trait
  rather than a second hierarchy
- [strategy-in-rust](strategy-in-rust.md) — one axis made *per-call* instead of per-instance; the
  flat-trait sibling this note degenerates into
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — no implementation inheritance
  means the fusion Bridge prevents can't happen in the first place

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, abstraction/implementation decoupling, M × N subclass motivation
    and consequences.)

[^2]: RefactoringGuru/design-patterns-rust — `structural/bridge`: remotes as
    abstractions, devices as implementations, one remote trait of default
    methods generic over any `Device`; one set of remotes drives any device, and
    vice versa:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/structural/bridge>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch6 —
    `ch6/correct-calculator/src/bridge.rs`: `Display` over
    `Box<dyn DisplayImplementation>` with console/HTML/JSON implementors. Repo
    (MIT), ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^4]: Williams. *Design Patterns and Best Practices in Rust*, ch8 —
    `ch8/correct-calculator/src/bridge.rs`: the same display abstraction
    flattened to a single `trait Display` implemented directly by
    `ConsoleDisplay` (the `DisplayImplementation` level removed). Repo (MIT),
    ideas referenced with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust/blob/main/ch8/correct-calculator/src/bridge.rs>.
