<!-- Vendored from the pkm vault: notes/pipes-and-filters-in-rust.md (vault 6dee47b @ 2026-12-31). Regenerate with
     dot_agents/skills/rust-taste/scripts/vendor_corpus.py — edit the vault note, never this copy. -->

# Pipes and filters — the stages are easy, the pipes are the whole design: iterator chains make the pull version free, and once stages become threads the only decisions left are where the queue sits and what happens when it fills

> TL;DR: pipes and filters is the streaming topology — independent transform
> stages on a one-way message flow; in Rust the single-threaded rendering costs
> nothing (a lazy iterator chain is the pattern with zero-machinery pipes), so
> the design's real content appears only when stages run concurrently: queue
> capacity (fastp ships effectively unbounded queues — a stalled consumer
> becomes memory), commit ordering (paraseq restores input order with a gate and
> names its head-of-line cost), and where a user-composable pipeline puts its
> type contract (nushell's `Command` signatures).

## The design (origin)

Hohpe and Woolf cataloged it as an enterprise integration pattern (2003):
transform a message by chaining processing steps — **filters** — connected by
**pipes**, where each filter does one transformation, reads its input stream and
writes its output stream, and no filter knows the others.[^1] The name is
deliberate: it generalizes the Unix pipeline, going back to McIlroy's idea of
mass-produced software components joined by byte streams.[^2]

```text
  source        pipe       filter       pipe       filter       pipe      sink
 records ────────────► quality ─────────────► trimming ─────────────► counts ─────► files
  (read)         queue       (one          queue     (one          queue   (write)
                              job)                    job)
```

The pattern promises three things: each stage is independently testable, the
pipeline is reconfigurable by rewiring stages, and stages can run at their own
speed. The third promise is the entire problem, and the pattern text is quiet
about it.

## The dependency rule

Each stage is defined only by its input/output contract: it may not depend on
which stages precede or follow it, and replacing any one stage must not require
changing any other. Per record, a filter consumes and produces (holding at most
local state); errors are either message-local (drop, annotate, pass through) or
terminal for the pipeline.

Note what the rule does **not** cover: throughput, ordering of results under
parallelism, and queue failure modes. The pattern predates those questions or
outsources them to the pipe itself. In Rust, a zero-copy pipe is a lazy
iterator, a cross-thread pipe is a channel — and channels make you decide
capacity and ordering, which is where the actual design work lives.

## The Rust Shape

Two renderings, and which one you need is decided by one question: do all stages
run on one thread?

**Pull.** A lazy iterator chain is pipes and filters with pipes that cost
nothing: nothing moves until the consumer pulls, so a slow sink automatically
throttles the source — backpressure is not a feature you add, it is what
laziness *is* (the idiom itself is [pipeline-composition-in-rust](../../../rust-patterns/references/patterns/pipeline-composition-in-rust.md); this note
is about when the chain stops being enough).

```rust,warn
// Pull pipe: a lazy iterator chain. No queue, no threads — the consumer
// drives every stage, so a slow sink slows the source for free.
#[derive(Debug, Default, PartialEq)]
struct Qc {
    kept: usize,
    dropped: usize,
}

fn mean_quality(quality: &str) -> f64 {
    quality.chars().map(|c| c as u32 - 33).sum::<u32>() as f64 / quality.len() as f64
}

fn main() {
    let lines = ["r1\tIIIII", "r2\t!!!!", "r3\tIIIII", "r4\t!!!!!!"];
    let kept: Vec<&str> = lines
        .iter()
        .map(|l| l.split_once('\t').unwrap())
        .filter(|(_, q)| mean_quality(q) >= 20.0)
        .map(|(name, _)| name)
        .collect();
    let qc = Qc {
        kept: kept.len(),
        dropped: lines.len() - kept.len(),
    };
    assert_eq!(qc, Qc { kept: 2, dropped: 2 });
    println!("{kept:?} {qc:?}");
}
```

**Push.** The day a stage must run *while* another stage works — parsing on one
thread, CPU-heavy filtering on another — the pipe becomes a queue, and the
queue's capacity becomes the design decision: it decides who waits when the
stages disagree.[^3]

```rust,warn
// Push pipe: threads joined by a bounded queue. The capacity is the
// design decision — it decides who waits when the stages disagree.
use std::sync::mpsc::sync_channel;
use std::thread;

fn main() {
    let (tx, rx) = sync_channel::<u64>(2);
    let producer = thread::spawn(move || {
        for i in 1..=100 {
            tx.send(i).unwrap(); // blocks whenever 2 records sit in the pipe
        }
    });
    // The consumer is the only writer of `sum`: no lock, no atomics.
    let mut sum = 0u64;
    while let Ok(i) = rx.recv() {
        sum += i;
    }
    producer.join().unwrap();
    assert_eq!(sum, (1..=100).sum::<u64>());
    println!("sum={sum}");
}
```

`sync_channel(cap)` is a *bounded* pipe: `send` blocks when the buffer is full,
so slowness propagates upstream stage by stage — exactly what the unbounded
alternative refuses to do. Capacity too small starves the CPU with stop-go
handoffs; capacity too large converts a stalled consumer into memory and latency
instead. Three knobs follow from the queue choice, and real repos spell all
three out: **granularity** (batch of records per pipe transit — paraseq's
`set_batch_size`[^4]), **ordering** (fan-out reorders commits; paraseq's
`Ordered` wrapper re-serializes them and its doc names the price, "head-of-line
blocking on the slowest outstanding batch"[^5]), and **drain policy** (when a
pipe is a per-client queue rather than an internal stage, the question becomes
which message classes drop — `per-connection-queue-backpressure`).

## Where it shows up

- **paraseq** — the running example *is* the product: a FASTA/FASTQ parser built
  for parallel record processing.
  - `src/fastq.rs:296` — `RecordSet::iter()` returns
    `impl Iterator<Item = Result<RefRecord<'_>, Error>>`: the documented usage
    (`README.md:67-68` — `fill` a batch, then `for record in record_set.iter()`)
    exposes the source stage as pull; everything composed onto it stays
    lazy.[^4]
  - `src/parallel/processor.rs:47` — `ParallelProcessor` is the filter-stage
    interface: `process_record`/`process_record_batch` plus lifecycle hooks
    `on_batch_complete` / `on_batch_released` / `on_thread_complete` — commit
    points where a stage touches its output, deliberately separated from the
    per-record transform so they can be ordered differently.[^4]
  - `src/parallel/ordered.rs:20,70` — behind the `Ordered` wrapper, the
    `OrderGate` struct (Mutex + Condvar, :20) serializes batch commits back into
    input order; the wrapper's own doc states the cost: ordered output comes "at
    the cost of head-of-line blocking on the slowest outstanding batch"
    (:70).[^5]
- **fastp** (C++, MIT) — the in-process pipeline at scale: all-in-one FASTQ
  preprocessing, one tool replacing the trim/filter/dedup/QC shell pipeline.
  `src/main.cpp:511` hands off to a `Processor`; `src/peprocessor.cpp:138-183`
  spawns reader threads, N worker threads, and writer threads; the stages are
  joined by `SingleProducerSingleConsumerList<ReadPack*>` queues
  (`src/peprocessor.h:62-63`). That queue's header carries an explicit warning:
  it supports "up to 1G unconsumed elements"[^6] — an effectively unbounded
  pipe, so a stalled writer grows memory instead of slowing the readers. A
  deliberate throughput choice, and exactly the failure mode the pattern never
  mentions. The filters themselves (`Filter::passFilter`, `src/filter.h:17`) are
  per-record decisions — the pure core inside each stage.[^7]
- **nushell** — pipes and filters as the *user-facing* language: every pipeline
  stage is a `Command` (`crates/nu-protocol/src/engine/command.rs:56`), and the
  pipe medium is `PipelineData::{Empty, Value, ListStream, ByteStream}`
  (`crates/nu-protocol/src/pipeline/pipeline_data.rs:50`), with `ByteStream`
  documented as "a potentially infinite, interruptible stream of bytes".[^8]
  `where` (`crates/nu-command/src/filters/where_.rs:58`) shows a filter stage's
  type: `run` consumes `PipelineData` and returns
  `Result<PipelineData, ShellError>`, internally a `filter_map` over
  `into_iter_strict` — lazy stages composed at *runtime* from what the user
  typed, which is precisely what an iterator chain cannot do; what each stage
  accepts and emits is declared as `input_output_types` on its `Signature`
  (built by `Command::signature()`) so the shell can type-check the
  connection.[^9]
- **first-the-filter-then-the-generator** — cited with a correction: the
  article's "filter" is a verification gate for AI-generated code, *not* the EIP
  filter, and the note makes no pattern claim from the title.[^10] What it does
  show, cleanly, is what belongs *inside* one filter stage:
  `core/src/lib.rs:25`'s `step(code, event) -> (Code, Vec<Command>)` —
  per-message, pure, no knowledge of who feeds it or where its output goes.
  Strip the gift card and that signature is the filter contract.[^10]

## When NOT to use it

- **State that lives rather than flows.** Sessions, editors, GUIs: the moment a
  stage must remember an addressable world across records, you have an actor or
  a core, not a filter ([actor-single-writer-in-rust](actor-single-writer-in-rust.md),
  [core-plus-thin-clients-in-rust](core-plus-thin-clients-in-rust.md)).
- **Request/response and interactive protocols.** The pattern is one-way flow;
  two-directional choreography is different machinery (EIP's own messaging
  chapter leaves pipes-and-filters behind there[^1]).
- **Small one-shot tools.** The iterator chain covers it with zero queues and
  zero threads ([pipeline-composition-in-rust](../../../rust-patterns/references/patterns/pipeline-composition-in-rust.md)); stage-per-thread adds handoff
  cost with no behavior to show for it.
- **Order-sensitive fan-out.** Parallel stages silently interleave their
  commits; correctness then costs an order gate, with named head-of-line
  price.[^5] If order matters more than stage-parallelism, stay single-threaded
  and lazy.
- **Unbounded pipes with uneven consumers.** fastp's 1G-unconsumed-element
  warning is the pattern's honest cost sheet: no capacity decision means the
  slowest stage's memory, not its backpressure.[^6]

## Neighbors

- vs. **pipeline composition**: same algebra; composition wires stages at
  compile time on one thread, this pattern earns its queues when stages are
  runtime-configurable (nushell) or genuinely concurrent (fastp).
- vs. **FCIS**: FCIS says what is pure; pipes and filters says how decisions are
  assembled. Each filter's decision logic *is* a functional core
  ([fcis-in-rust](fcis-in-rust.md)).
- vs. **actors**: a filter is an anonymous transform on a stream; an actor is an
  *addressed* stage with private state, lifecycle, and supervision. Add a name
  and a mailbox to a filter and you are in [actor-single-writer-in-rust](actor-single-writer-in-rust.md).
- combines-with **plugin/microkernel**: a plugin host whose plugins are pipeline
  stages (nushell again) gets its extension story from the topology.

## Related

- [pipeline-composition-in-rust](../../../rust-patterns/references/patterns/pipeline-composition-in-rust.md) — the zero-cost pull rendering
- `per-connection-queue-backpressure` — when the pipe is a per-client queue,
  the drop policy is the decision
- [fcis-in-rust](fcis-in-rust.md) — what the inside of a filter stage looks like
- [actor-single-writer-in-rust](actor-single-writer-in-rust.md) — the addressed, stateful version of a stage
- [software-architecture-moc](../architecture-moc.md) — consult table entry for streaming tools

## References

[^1]: Gregor Hohpe & Bobby Woolf, *Pipes and Filters*, Enterprise Integration
    Patterns (2003):
    <https://www.enterpriseintegrationpatterns.com/patterns/messaging/PipesAndFilters.html>.

[^2]: M. D. McIlroy, *Mass Produced Software Components*, IFIP Congress 1968 —
    the filter-components-and-pipes idea behind Unix pipelines; bibliographic
    anchor.

[^3]: The pull-vs-push framing is this note's organization, not a source claim;
    the laziness of iterator adapters is language semantics and the bounded
    `sync_channel` blocking behavior is std documentation.

[^4]: noamteyssier, *paraseq* (MIT) — `src/fastq.rs:296` (`RecordSet::iter`),
    `README.md:67-68`, `src/parallel/processor.rs:47`, `src/base.rs:77` at
    commit `f562038`, cited and opened:
    <https://github.com/noamteyssier/paraseq>.

[^5]: paraseq (MIT) — `src/parallel/ordered.rs:20` (`OrderGate`) and `:70`
    (`Ordered` wrapper doc) at commit `f562038`, cited and opened:
    <https://github.com/noamteyssier/paraseq>.

[^6]: OpenGene, *fastp* (MIT, C++) — `src/singleproducersingleconsumerlist.h`
    header warning at commit `7281c11`, cited and opened; structure described,
    no code adapted: <https://github.com/OpenGene/fastp>.

[^7]: fastp (MIT) — `src/main.cpp:511`, `src/peprocessor.cpp:138-183`,
    `src/peprocessor.h:62-63`, `src/filter.h:17` at commit `7281c11`, cited and
    opened: <https://github.com/OpenGene/fastp>.

[^8]: nushell (MIT) — `crates/nu-protocol/src/pipeline/pipeline_data.rs:50`,
    `crates/nu-protocol/src/pipeline/byte_stream.rs:157-200`,
    `crates/nu-protocol/src/engine/command.rs:56` at commit `d747907`, cited and
    opened: <https://github.com/nushell/nushell>.

[^9]: nushell (MIT) — `crates/nu-command/src/filters/where_.rs:58`,
    `Signature::input_output_types` via `Command::signature()`
    (`crates/nu-protocol/src/engine/command.rs:56`) at commit `d747907`, cited
    and opened: <https://github.com/nushell/nushell>.

[^10]: Ragnagrok, *first-the-filter-then-the-generator* (MIT) —
    `core/src/lib.rs:25` at commit `5fa8b81`, cited and opened, and the
    companion article (its "filter" = verification gate, per the article's own
    argument):
    <https://blog.ragnagrok.com/en/2026-10-26-primero-el-filtro-despues-el-generador>.
