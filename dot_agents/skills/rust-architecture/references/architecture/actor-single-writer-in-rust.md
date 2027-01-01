<!-- Vendored from the pkm vault: notes/actor-single-writer-in-rust.md (vault 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note, never this copy. -->

# Actor / single writer — Rust already hands you exclusive access for free; the actor crates sell the mailbox, the lifecycle, and the supervision, and they earn it when state needs a schedule, not just an owner

> TL;DR: the actor idea is one-writer-per-piece-of-state with typed messages as
> the only interaction; Rust's ownership already makes exclusive access ordinary
> (a task holding moved state *is* a single writer), so `ractor` and `kameo` add
> the parts ownership cannot: bounded mailboxes (backpressure in the type-level
> API), "one handler at a time" scheduling, ask/tell requests as values,
> registries, and restart strategies — the verdict is that actors are the right
> shape when state has a lifetime and neighbors to fail with, and a mailbox-hop
> tax when a `Mutex<State>` in a task you already have would do.

## The design (origin)

Carl Hewitt, Bishop and Steiger named the actor model (IJCAI 1973): computation
as a society of *actors*, each reacting to a received message by making local
decisions, creating actors, sending messages — no shared memory, addressing only
by message send.[^1] Erlang industrialized the practical subset. "Single writer"
is the engineering phrasing the vault uses for the same invariant: exactly one
execution context mutates each piece of state, everyone else queues behind its
mailbox — the principle the `session-core-rust-architecture` design is built
on ("the core never waits on a client and never waits on a child").

```text
   client 1 ──┐ send(msg)
   client 2 ──┤   (owned value, no &mut crosses)
   client 3 ──┘
              ▼
        ┌───────────┐      ┌─────────────────────────┐
        │ mailbox   │ ───► │  actor task              │
        │ (bounded) │      │  owns State outright;    │
        └───────────┘      │  handles one msg at a    │
         full? sender      │  time; replies by        │
         waits ←─ back-    │  oneshot / reply chan    │
         pressure          └─────────────────────────┘
```

## The dependency rule

State is reachable by exactly one task; every other party interacts by sending
owned messages to an address, and results come back as replies — no reference to
the state ever crosses a thread. In Rust this rule is *half compiler-enforced
for free*, which is what makes the note different from every other member of
this corpus: move the state into the task, keep the field private, and `&mut` to
it provably cannot exist elsewhere — the borrow checker enforces the single
writer that other languages enforce by convention. What the language cannot give
is everything the mailbox carries: a typed, bounded queue between the world and
the writer (capacity and backpressure policy), scheduling ("one handler at a
time"), identity and discovery, lifecycle, and supervision. ractor states the
scheduling guarantee in its README: "Each actor will only call one of its
handler functions at a time, and they will never be executed in parallel."[^2]

## The Rust Shape

The whole pattern in std, no framework — the point of writing it is to see what
the crates actually add:

```rust,warn
use std::sync::mpsc::{channel, sync_channel, Sender, SyncSender};
use std::thread;

enum Msg {
    Tally(u64),
    Ask(SyncSender<u64>),
}

fn main() {
    let (tx, rx) = channel::<Msg>();
    // The actor: one thread that owns `total`. Nothing else can ever hold
    // a &mut to it — the single writer.
    let actor = thread::spawn(move || {
        let mut total = 0u64;
        while let Ok(msg) = rx.recv() {
            match msg {
                Msg::Tally(n) => total += n,
                Msg::Ask(reply) => reply.send(total).unwrap(),
            }
        }
    });

    // Clients interact only by sending owned messages; state never
    // crosses a thread by reference.
    let clients: Vec<_> = (0..4)
        .map(|_| {
            let tx: Sender<Msg> = tx.clone();
            thread::spawn(move || {
                for i in 0..250 {
                    tx.send(Msg::Tally(i)).unwrap();
                }
            })
        })
        .collect();
    for c in clients {
        c.join().unwrap();
    }

    // Ask is queued after every Tally (all senders already joined), so the
    // reply is deterministic even though the sends raced.
    let (reply, reply_rx) = sync_channel(0);
    tx.send(Msg::Ask(reply)).unwrap();
    let total = reply_rx.recv().unwrap();
    assert_eq!(total, (0..250).sum::<u64>() * 4);
    drop(tx); // last sender gone: the actor loop ends
    actor.join().unwrap();
    println!("total={total}");
}
```

Why Rust takes this shape: `msg` is an **owned value** (`Msg: Send`), so there
is no shared state to protect — the channel is the only edge, which is the actor
model's rule rendered by the type system rather than by discipline. The
`Ask(SyncSender<u64>)` variant is the [command-in-rust](../../../rust-patterns/references/patterns/command-in-rust.md) pattern in its native
habitat: a request as a value, queued, executed later by the owner, answered on
a reply channel. The `while let Ok(msg)` loop ending on sender-drop is the free
lifecycle: shutdown is just "nobody left to send". Frameworks wrap this skeleton
and add the parts std left out — bounded mailboxes as a first-class constructor
(`kameo::mailbox::bounded`), restart strategies, registries — see the citations
for exactly which pieces live where.

## Where it shows up

- **ractor** — the Erlang-shaped port.
  - `README.md:90-91` — the single-writer guarantee, verbatim: one handler at a
    time, never in parallel.[^2]
  - `ractor/src/actor.rs:125` — `pub trait Actor` with `type Msg: Message`,
    `type State`, and
    `async fn handle(&self, myself, message, state: &mut Self::State)`[^2] —
    note the shape: the handler takes `&self` (logic) but `&mut state` (data);
    the framework lends exclusive access per message, which is only sound
    because of the one-handler-at-a-time schedule.
  - `ractor/src/concurrency.rs:42-44` — `mpsc_bounded` wrapping
    `tokio::sync::mpsc::channel`: the mailbox is a bounded multi-producer queue,
    so a full mailbox makes *senders* wait — backpressure as the default pipe
    between clients and the writer.[^2]
- **kameo** — the tokio-native port, same skeleton with the decisions made
  visible in API names.
  - `src/mailbox.rs:46-51` — `pub fn bounded<A>(buffer)` documented as "Creates
    a bounded mailbox for communicating between actors **with backpressure**",
    beside `unbounded` documented "**without** backpressure"[^3] — the
    `per-connection-queue-backpressure` decision, spelled out at the
    constructor level.
  - `src/message.rs:47-61` —
    `pub trait Message<T>: Actor { type Reply; async fn handle(&mut self, msg, ctx) -> Self::Reply }`[^3]
    — here the single writer is fully type-encoded: state mutation happens
    through `&mut self` inside a handler the runtime runs one at a time.
  - `src/actor/actor_ref.rs:853,899` — `ask` (request with reply) and `tell`
    (fire-and-forget) return request *values* clients can compose with timeouts
    — request-as-value, the Command shape again.[^3]
- Cross-corpus: the `session-core-rust-architecture` is this design at process
  scale — one core task owns all session state, clients are equal peers whose
  commands queue, and outbound fan-out goes through per-connection queues so the
  single writer never stalls on a slow reader.

## When NOT to use it

- **State you can just lock.** If the state already lives in a task you have and
  contention is low, `Mutex<State>` costs an atomic; the actor adds a channel
  hop, a serialization point, and a mailbox to drain. The actors win when the
  queue *is* the feature — requests from many peers, ordering guarantees,
  supervision — not when exclusivity is the only need.
- **Compute over data you already hold.** A batch transform wants iterators or
  rayon, not messages ([pipes-and-filters-in-rust](pipes-and-filters-in-rust.md)); wrapping each record in a
  message buys a queue transit and no concurrency.
- **Cross-state transactions.** No holding locks across two actors' state;
  coordinating a multi-actor update is saga-and-retry code, strictly more than a
  database transaction would have been.
- **Hot request/response paths.** Every `ask` is two queue transits plus a
  scheduling delay; at millions of calls per second the mailbox is the
  bottleneck, not the state.
- **Unbounded mailboxes with uneven senders.** kameo's own API pairs `unbounded`
  with "without backpressure" for a reason; the failure mode is fastp's, one hop
  earlier — a stalled writer becomes memory ([pipes-and-filters-in-rust](pipes-and-filters-in-rust.md)).
- **Discoverability costs.** With a module interface, "who mutates this" is a
  search for `&mut`; with actors it is an audit of every handler of every
  message type — the enum is the call graph.

## Neighbors

- vs. **pipes and filters**: a filter is anonymous and stream-bound; an actor is
  addressed, owns state across messages, and can be started, stopped, and
  restarted. Give a filter a name and a lifecycle and it is an actor
  ([pipes-and-filters-in-rust](pipes-and-filters-in-rust.md)).
- vs. **TEA**: the Elm loop is a single-writer actor whose *only* sender is its
  own event funnel — no peer addresses, no supervision; add those and you have
  an actor system rendering a view ([elm-architecture-in-rust](elm-architecture-in-rust.md)).
- vs. **FCIS**: `handle` is the pure-ish core per message; the reply and any
  `tell` are the shell's doing — actors are where FCIS cores get concurrency
  without giving up single-writer reasoning.
- combines-with **core + thin clients**: the core is the actor; the clients are
  thin senders — [core-plus-thin-clients-in-rust](core-plus-thin-clients-in-rust.md) covers the topology and its
  library-vs-protocol decision.

## Related

- `session-core-rust-architecture` — the settled worked instance: commands in,
  revisioned state out
- [command-in-rust](../../../rust-patterns/references/patterns/command-in-rust.md) — ask/tell requests are Commands: action-as-value with
  deferred execution
- `per-connection-queue-backpressure` — the writer-side rule that keeps a
  single writer from stalling on slow readers
- [pipes-and-filters-in-rust](pipes-and-filters-in-rust.md) — the stateless, anonymous sibling topology
- [software-architecture-moc](../architecture-moc.md) — consult table entry for shared mutable state
  with concurrent clients

## References

[^1]: Carl Hewitt, Peter Bishop & Richard Steiger, *A Universal Modular ACTOR
    Formalism for Artificial Intelligence*, IJCAI 1973 — naming paper;
    bibliographic anchor.

[^2]: slawlor, *ractor* (MIT) — `README.md:90-91`, `ractor/src/actor.rs:125`
    (`Actor` trait, `handle` at `:273`), `ractor/src/concurrency.rs:42-44` at
    commit `f6ea770`, cited and opened: <https://github.com/slawlor/ractor>.

[^3]: tqwewe, *kameo* (MIT OR Apache-2.0) — `src/mailbox.rs:46-51,79-84`,
    `src/actor.rs:117`, `src/message.rs:47-61`, `src/actor/actor_ref.rs:853`
    (`ask`), `:899` (`tell`) at commit `1b6bffb`, cited and opened:
    <https://github.com/tqwewe/kameo>.
