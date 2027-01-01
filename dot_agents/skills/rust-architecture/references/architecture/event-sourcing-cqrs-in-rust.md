<!-- Vendored from the pkm vault: notes/event-sourcing-cqrs-in-rust.md (vault 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note, never this copy. -->

# Event sourcing + CQRS in Rust — current state is a fold over an append-only log of past-tense enums: the best audit story money can buy and the most expensive way to update a row, and the CQRS half is a second, separately-priced decision

> TL;DR: event sourcing stores every change as an immutable, sequenced event and
> derives current state by replay, so history becomes a first-class artifact you
> can audit, time-travel, and re-project; Rust fits it unusually well — a
> past-tense `enum` plus `serde` is the event model and the `cqrs` framework
> compresses the design to two functions, `handle` (all business logic, may
> reject) and `apply` (pure state fold, must not fail) — but replay forces
> snapshots (you are back to two representations of truth), every event schema
> change forces an upcaster forever after, and CQRS — separate write and read
> models — is a distinct decision Fowler himself warns is "the minority case"
> whose complexity is a "significant drag on productivity".

## The design (origin)

Two patterns that travel together and must be kept apart. **Event Sourcing**,
named by Martin Fowler's *Pattern of Enterprise Application Architecture*
companion site (2005): "The fundamental idea of Event Sourcing is that of
ensuring every change to the state of an application is captured in an event
object, and that these event objects are themselves stored in the sequence they
were applied for the same lifetime as the application state itself" — the stored
log then lets you "query these events", "reconstruct past states", and apply
retroactive changes.[^1] **CQRS** — Command Query Responsibility Segregation —
is Fowler's bliki write-up of a position "I first heard described by Greg
Young": "you can use a different model to update information than the model you
use to read information", splitting even the *conceptual* model that CRUD
normally keeps unified.[^2]

```text
   ┌──────────────────────┐         ┌────────────────┐         ┌──────────────────────┐
   │ WRITE SIDE           │ append  │ LOG            │ consume │ READ SIDE            │
   │ handle(cmd, state):  │──────►  │ 0: Credited    │──────►  │ projections:         │
   │  all business logic; │expected │ 1: Debited     │ commit- │ read models,         │
   │  may REJECT the cmd  │ version │ 2: ...         │ ted only│ own schema;          │
   │  -> Vec<Event>       │         │ (append-only,  │         │ may lag              │
   │                      │         │  never update, │         │ (eventually          │
   │                      │         │  never delete) │         │ consistent)          │
   └──────────────────────┘         └────────────────┘         └──────────────────────┘
                                             │
                                         fold(apply)
                                             ▼
  state = fold of apply over the log — from genesis, or snapshot + tail; derived, never written
```

The pairing is natural but not necessary: you can event-source with one model
for reads, and you can split read/write models over an ordinary mutable store.
The corpus treats them as one note because production frameworks — and every
argument for and against — bundle them.

## The dependency rule

Three invariants, all mechanically statable:

1. **The log never changes.** Events are immutable once committed, sequenced per
   aggregate, and the compound key `(aggregate_type, aggregate_id, sequence)` is
   unique — the `cqrs` crate states exactly this key for its
   `EventEnvelope`.[^3] Nothing in the system writes "current state"; a
   transition is an *append with an expected version* — the optimistic lock —
   and a failed check is a typed conflict
   (`PersistenceError::OptimisticLockError` → `AggregateConflict` in the crate's
   error mapping), never a silent overwrite.[^3]
2. **State is derived.** Current state = fold of `apply` over the log from
   genesis, or from a snapshot plus the tail; the crate names the three
   admissible sources of truth — event-sourced (all events applied every load),
   aggregate-sourced (state persisted, events alongside), and snapshots (a
   combination) — and every deployment must pick one.[^3]
3. **Logic lives on exactly one side of the handle/apply split.** The crate's
   trait docs are the rule verbatim: *All business logic belongs in this method*
   on `handle`, *No business logic should be placed here* on `apply` — handle
   decides and may reject the command (returning an error, appending nothing);
   apply cannot fail and only mutates state from an already-agreed event.[^3]
   Read models depend on committed events only; they never write back to
   aggregates, which is the segregation half.

## The Rust Shape

Example honesty: the FASTQ scenario doesn't fit — a stream processor has no
state worth an audit log. A balance ledger exercises every invariant in one
screen, including the snapshot rule the session-core research settled for
clients (`snapshot-attach-not-event-replay`).

```rust,warn
// Event sourcing as two functions and one append. `handle` decides
// (business logic, may reject — and a rejection writes nothing); `apply`
// folds committed events into state (no logic, no failure). The log is
// the source of truth; state is derived and versioned; the expected
// version on append is the optimistic lock.
#[derive(Clone, Debug, PartialEq)]
enum Event {
    Credited { amount: i64 },
    Debited { amount: i64 },
}

#[derive(Debug)]
enum Command {
    Deposit { amount: i64 },
    Withdraw { amount: i64 },
}

#[derive(Debug, PartialEq)]
enum Rejected {
    InsufficientFunds { balance: i64, requested: i64 },
    StaleWrite { expected: u64, actual: u64 },
}

/// apply: the fold. Exhaustive match — a new event variant that this
/// cannot handle is a compile error, not a runtime surprise.
fn apply(balance: i64, event: &Event) -> i64 {
    match event {
        Event::Credited { amount } => balance + amount,
        Event::Debited { amount } => balance - amount,
    }
}

/// handle: all the business logic. Returns what would have happened;
/// writes nothing itself — the append does, or nothing does.
fn handle(balance: i64, command: &Command) -> Result<Vec<Event>, Rejected> {
    match command {
        Command::Deposit { amount } => Ok(vec![Event::Credited { amount: *amount }]),
        Command::Withdraw { amount } => {
            if *amount > balance {
                return Err(Rejected::InsufficientFunds { balance, requested: *amount });
            }
            Ok(vec![Event::Debited { amount: *amount }])
        }
    }
}

#[derive(Default)]
struct Store {
    log: Vec<Event>,                  // append-only; never updated, never deleted
    version: u64,                     // the optimistic-lock token
    snapshot: Option<(u64, i64)>,     // (version, state): replay starts here
}

impl Store {
    /// Current state: fold the tail since the snapshot.
    fn state(&self) -> i64 {
        let (from, base) = self.snapshot.unwrap_or((0, 0));
        self.log[from as usize..].iter().fold(base, |s, e| apply(s, e))
    }

    /// Append with the expected version; every failure path leaves the log intact.
    fn execute(&mut self, expected: u64, command: &Command) -> Result<(), Rejected> {
        if expected != self.version {
            return Err(Rejected::StaleWrite { expected, actual: self.version });
        }
        let events = handle(self.state(), command)?;
        self.log.extend(events);
        self.version += 1;
        // Take a snapshot every two events: replay is the price of history.
        if self.version % 2 == 0 {
            self.snapshot = Some((self.version, self.state()));
        }
        Ok(())
    }

    /// Rebuild from genesis: proves snapshot + tail == the whole fold.
    fn replay(&self) -> i64 {
        self.log.iter().fold(0, |s, e| apply(s, e))
    }
}

fn main() {
    let mut store = Store::default();
    store.execute(0, &Command::Deposit { amount: 100 }).unwrap();
    store.execute(1, &Command::Withdraw { amount: 30 }).unwrap();
    assert_eq!(store.state(), 70);
    assert_eq!(store.replay(), 70);

    // A rejected command writes nothing — the log is untouched.
    assert_eq!(
        store.execute(2, &Command::Withdraw { amount: 100 }),
        Err(Rejected::InsufficientFunds { balance: 70, requested: 100 })
    );
    assert_eq!(store.version, 2);

    // Optimistic concurrency: a loader still holding version 1 loses and
    // must reload; the winner's append already moved the token.
    assert_eq!(
        store.execute(1, &Command::Deposit { amount: 5 }),
        Err(Rejected::StaleWrite { expected: 1, actual: 2 })
    );
    store.execute(2, &Command::Deposit { amount: 5 }).unwrap();
    assert_eq!(store.state(), 75);
    assert_eq!(store.replay(), 75);
}
```

Why Rust takes this shape: the event model *is* Rust's home turf — a tagged
union (`enum`) in the past tense, `serde` derive for the persistence the log
demands, and exhaustive `match` making every fold and every projection handle
every variant at compile time, the same no-catch-all discipline the FCIS
rejection tables use ([fcis-in-rust](fcis-in-rust.md)). The `cqrs` crate's traits confirm the
mapping is not imposed but native: `Aggregate` requires
`Default + Serialize + DeserializeOwned` and splits exactly `handle`/`apply`;
`DomainEvent` requires
`Serialize + DeserializeOwned + Clone + PartialEq + Debug` — the
`PartialEq`/`Debug` pair is there "needed for effective testing", because replay
makes tests a fold with asserts, exactly the snippet above.[^3] There is no DI
container and no reflection: the store is a trait (`EventStore<A>`), passed in,
generic on the aggregate.

## Where it shows up

- **serverlesstechnology/cqrs (crate `cqrs-es`)** — the framework, at `a3d19ee`
  (Apache-2.0). `src/aggregate.rs`: the `Aggregate` trait —
  `const TYPE: &'static str`, associated `Command`/`Event`/`Error`/`Services`,
  `async fn handle(&mut self, command, &Services, &EventSink<Self>)` with "All
  business logic belongs in this method" and `fn apply(&mut self, event)` with
  "No business logic should be placed here"; the sink's `write` applies to the
  aggregate *and* collects for commit (`src/event_sink.rs`), so a handler
  physically cannot mutate state except by producing an event.[^3]
  `src/event.rs`: `DomainEvent` — past-tense naming mandated
  ("AdminPrivilegesGranted", "EmailAddressChanged"), events "should be an enum",
  `event_type()`/`event_version()` "used for event upcasting"; `EventEnvelope`
  unique by aggregate type + id + `sequence`.[^3] `src/cqrs.rs`:
  `CqrsFramework::execute` is the whole loop — load events, apply to rebuild,
  handle the command, commit, then dispatch committed events to the `Query<A>`
  processors — `async fn dispatch(&self, aggregate_id, &[EventEnvelope<A>])`,
  "immediately after being committed" (`src/query.rs`); the per-event read-model
  hook is `View<A>::update(&mut self, event)`, the trait for a "materialized
  view, generally serialized for persistence … a read element in a CQRS system":
  read models are folds over committed events, full stop.[^3]
- **The same crate's persistence engine** — where the bill comes due, at
  `a3d19ee`. `src/persist/event_store.rs` defines the `SourceOfTruth` enum —
  `EventStore`, `AggregateStore`, `Snapshot(n)` — with a snapshot-cadence
  computation (next snapshot at `max_size - current_sequence % max_size`) — the
  framework conceding in its type system that pure replay does not scale and
  state must be cached alongside the log.[^3] `src/persist/upcaster.rs`:
  `EventUpcaster { can_upcast(event_type, event_version), upcast(...) }` plus a
  `SemanticVersion` supersedes check — every persisted event shape is forever
  loadable, migrations are data-transforms on history.[^3] The optimistic lock
  is a typed error (`src/persist/error.rs`), and `src/mem_store.rs` is the test
  store the docs point experimenters at.[^3] Production stores are separate
  workspace crates under `persistence/` (postgres-es, mysql-es, dynamo-es), and
  the shipped demo wires one aggregate to HTTP:
  `demo/src/domain/{commands,events,aggregate}.rs` plus `route_handler.rs`
  calling `execute_with_metadata(&account_id, command, metadata)` on an axum
  `Router` (`demo/src/main.rs`).[^3]
- **openai/codex (Apache-2.0) at `cfbdbdc`** — event-log-as-truth without the
  ceremony label, at session scale: `codex-rs/rollout/src/lib.rs` persists each
  session as JSONL records and states the CQRS-flavored split outright —
  "history remains format-neutral and resume and projection use the same item
  decoder" — one log, two readers: replay the transcript to resume the
  conversation (write-side state recovery) and index it into `session_index.rs`
  / `state_db.rs` for listing and search (read models).[^4] No aggregates, no
  framework: the transcript *is* the source of truth and the indexed state is
  its projection — evidence the shape carries weight outside ordinary business
  CRUD.

## When NOT to use it

- **You do not need the history.** If "what was the balance" is the only
  question and "how did we get here" never gets asked, an `UPDATE` with a row is
  cheaper in every dimension. The audit, time-travel, and re-projection are the
  product; buy the log only when someone will query it. (This corpus's own
  session-core design made the opposite trade deliberately: ephemeral events,
  coherence by re-snapshot — `snapshot-attach-not-event-replay`, applied not
  re-litigated in `session-core-rust-architecture`.)
- **Replay is a bill you pay twice.** Unbounded event logs make loads slow, so
  you add snapshots — and now two representations of truth must agree, which is
  exactly the `SourceOfTruth` trichotomy the crate encodes; snapshot cadence,
  atomicity of snapshot-plus-append, and upcaster correctness become your
  consistency surface.[^3]
- **Schema evolution is forever.** Every event ever persisted must deserialize
  tomorrow: rename a field and history breaks, so migrations run as upcaster
  chains over stored bytes on every read.[^3] A mutable row just… changes.
- **Optimistic concurrency turns contention into retry loops.** Load-check-
  append per aggregate is perfect for low-contention domain objects and hostile
  to hot counters; concurrent writers to one aggregate lose often by design
  (`AggregateConflict`).[^3]
- **CQRS is separately expensive — most systems don't want it.** Fowler:
  suitable domains are "very much the minority case", "you should be very
  cautious about using CQRS"; he has seen it make "a significant drag on
  productivity" even "in the hands of a capable team", and forcing it on a
  domain it doesn't fit "will add complexity, thus reducing productivity and
  increasing risk".[^2] Event sourcing alone (one model, log-backed) gets you
  the audit; the read-model split is another purchase order. And any
  cross-aggregate report now needs projections built and kept fresh —
  reporting-DB work you didn't sign up for.
- **A CLI's event log is a design smell.** For one-shot and streaming tools (the
  bioinformatics bread and butter), state lives in the file being processed; the
  durable designs worth copying there are pipes and iterators, not event stores
  — [pipes-and-filters-in-rust](pipes-and-filters-in-rust.md).

## Neighbors

- vs. **FCIS**: `handle` is an FCIS pure core pushed one step further — it
  doesn't just decide effects, it returns them as the committed record, and
  `apply` is the shell made deterministic and total; the store commit is the
  only effect, and rejection writes nothing ([fcis-in-rust](fcis-in-rust.md)).
- vs. **actor/single-writer**: an aggregate is a single logical writer with its
  state re-materialized per command instead of kept alive in a task — optimistic
  versioning replaces the mailbox's serialization
  ([actor-single-writer-in-rust](actor-single-writer-in-rust.md)).
- with **snapshot-attach-not-event-replay**: the client-coherence protocol for
  exactly this design's outputs — revisions on state-bearing messages,
  re-snapshot on gap, and the honesty rule that a core must refuse replay it
  cannot serve; the framework's `Snapshot(n)` source is the same retreat,
  server-side.
- applies-to **session-core**: the settled design is CQRS-shaped on the
  command/query axis (commands in, revisioned state out) and pointedly *not*
  event-sourced — applying the settled verdict, not re-litigating it
  (`session-core-rust-architecture`).
- vs. **event-sourcing-as-integration**: CQRS bliki's other coupling is services
  talking via *Event Collaboration* — logs that cross process boundaries; this
  note stays inside one log, and the cross-boundary case is closer to the plugin
  protocol's problem ([plugin-microkernel-in-rust](plugin-microkernel-in-rust.md)).

## Related

- `session-core-rust-architecture` — the settled sibling that chose ephemeral
  events on purpose
- `snapshot-attach-not-event-replay` — epoch + revision: the coherence
  protocol when you *don't* keep the log
- [fcis-in-rust](fcis-in-rust.md) — handle/apply is decide/do with a commit step
- [command-in-rust](../../../rust-patterns/references/patterns/command-in-rust.md) — the command enum on the write side
- [dependency-rule-family-compared](dependency-rule-family-compared.md) — where a log-backed domain sits among the
  arrow-pointing rules

## References

[^1]: Martin Fowler, *Event Sourcing*, Pattern of Enterprise Application
    Architecture companion site (2005) — the definition ("every change to the
    state of an application is captured in an event object … stored in the
    sequence they were applied"), reconstructing past states and retroactive
    changes as the payoffs; fetched and opened:
    <https://martinfowler.com/eaaDev/EventSourcing.html>.

[^2]: Martin Fowler, *CQRS*, martinfowler.com bliki (undated page) — "a pattern
    that I first heard described by Greg Young"; different models to update and
    to read; suitable domains are "very much the minority case"; "you should be
    very cautious about using CQRS"; "a significant drag on productivity … even
    in the hands of a capable team"; the page itself links Greg Young's summary
    of 2010-02-16 as the author's favorite; fetched and opened:
    <https://martinfowler.com/bliki/CQRS.html>.

[^3]: Dave Garred / Serverless Technology Consulting, *cqrs* (crate `cqrs-es`,
    Apache-2.0) at commit `a3d19ee`, cited and opened: `src/aggregate.rs`
    (`Aggregate`, handle/apply logic-placement doc comments,
    three-sources-of-truth doc), `src/event.rs` (`DomainEvent` past-tense and
    enum guidance, `event_type`/`event_version`, `EventEnvelope` uniqueness
    key), `src/event_sink.rs` (`EventSink::write` = apply + collect),
    `src/cqrs.rs` (`CqrsFramework` load→apply→handle→commit→dispatch loop),
    `src/query.rs` (`Query::dispatch`, `View::update`), `src/store.rs`
    (`EventStore<A>`, `AggregateContext`), `src/mem_store.rs`,
    `src/persist/event_store.rs`
    (`SourceOfTruth::{EventStore, AggregateStore, Snapshot(n)}` + cadence),
    `src/persist/upcaster.rs` (`EventUpcaster`, `SemanticVersion`),
    `src/persist/error.rs` (`OptimisticLockError`), `persistence/` workspace
    members, `demo/src/{main,route_handler}.rs`.
    <https://github.com/serverlesstechnology/cqrs>; user guide:
    <https://doc.rust-cqrs.org>.

[^4]: OpenAI, *codex* (Apache-2.0) at commit `cfbdbdc`, cited and opened:
    `codex-rs/rollout/src/lib.rs` (JSONL rollout records; "resume and projection
    use the same item decoder"), plus the same crate's `session_index.rs` and
    `state_db.rs`. <https://github.com/openai/codex>.
