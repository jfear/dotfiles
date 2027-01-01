<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/observer-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Observer in Rust — alive as the event bus: subscribers are function values in an event-keyed map, and `Weak` handles replace the detach discipline

> TL;DR: broadcast notification survives because nothing in the language gives
> you one-to-many decoupling for free — but the Observer *class* does not: Rust
> subscribers are closures or trait objects keyed by event, and the pattern's
> attach/detach bookkeeping shrinks to indices in a map, with `Weak` (non-owning
> handles) where ownership would cycle.

## The pattern (OOP origin)

### Intent

Define a one-to-many dependency between objects so that when one object changes
state, all its dependents are notified and updated automatically.[^1]

### Motivation

A subject must inform dependents it cannot name — a document refreshes
spreadsheets, logs, and views it has never heard of. Making the set of observers
dynamic decouples the publisher from every concrete subscriber.[^1]

### Structure

```text
                          +--------------------+
                          |      Subject       |
                          |  + attach(o)       |  observers:
                          |  + detach(o)       |  [Observer]
                          |  + notify()        |
                          +--------------------+
                              ^      ^      ^
                     update() |      |      |  update()
                 +------------+      |      +-----------+
                 |                   |                  |
         +-------------+     +-------------+    +-------------+
         |  Observer A |     |  Observer B |    |  Observer C |   concrete
         +-------------+     +-------------+    +-------------+   subclasses
```

### Consequences

Dynamic coupling in one direction, broadcast as a single statement, and new
observers addable without touching the subject. The Gang of Four's (GoF)
warnings age well into Rust: notifications are implicit and can cascade
unpredictably, and the observer list is a lifetime trap — a forgotten detach is
a dangling subscriber, which in Rust becomes a borrow-checker complaint or a
leak rather than a crash.[^1]

## The Rust rendering

The Subject half translates as an event-keyed registry; the Observer class does
not survive at all. Design-patterns-rust's rendering is explicit about the
substitution: a convenient subscriber is *a function* — a lambda or an explicit
`fn` — passed to the publisher, and explicit function objects can be
unsubscribed when needed.[^2] Williams keeps a trait only where the observer set
must be open across threads: an `Observer` trait bounded `Send + Sync` (safe to
move and share across threads) receiving a `CalculatorEvent` enum, and a
`Subject` trait whose `attach` returns an id used by `detach` — i.e., the GoF
bookkeeping becomes integer keys into a registry.[^3] The third rendering, and
the one Rust adds: when observers and subjects could own each other, hold `Weak`
references so deregistration is automatic on drop rather than a promise in a
comment.[^4]

A workflow bus where subscribers are closures:

```rust,warn
use std::cell::RefCell;
use std::collections::HashMap;
use std::rc::Rc;

#[derive(Clone, Copy, PartialEq, Eq, Hash)]
enum Stage {
    Basecalling,
    Demultiplexing,
}

// The subject half survives as a registry; the Observer class does not —
// a subscriber is any FnMut the caller closes over its own state with.
struct EventBus {
    listeners: HashMap<Stage, Vec<Box<dyn FnMut(&str)>>>,
}

impl EventBus {
    fn new() -> Self {
        Self {
            listeners: HashMap::new(),
        }
    }

    fn subscribe(&mut self, stage: Stage, listener: impl FnMut(&str) + 'static) -> usize {
        let slot = self.listeners.entry(stage).or_default();
        slot.push(Box::new(listener));
        slot.len() - 1
    }

    fn unsubscribe(&mut self, stage: Stage, id: usize) {
        if let Some(slot) = self.listeners.get_mut(&stage) {
            if id < slot.len() {
                // The removed subscriber is dropped here — dropping is the
                // unsubscribe, no cleanup call to forget.
                drop(slot.remove(id));
            }
        }
    }

    fn publish(&mut self, stage: Stage, run: &str) {
        if let Some(slot) = self.listeners.get_mut(&stage) {
            for listener in slot.iter_mut() {
                listener(run);
            }
        }
    }
}

fn main() {
    // Two subscribers, each closing over its own state — no shared base class.
    let calls = Rc::new(RefCell::new(Vec::<String>::new()));

    let mut bus = EventBus::new();
    let logger = {
        let calls = calls.clone();
        move |run: &str| calls.borrow_mut().push(format!("log:{run}"))
    };
    let scheduler = {
        let calls = calls.clone();
        move |run: &str| calls.borrow_mut().push(format!("demux-queued:{run}"))
    };

    let log_id = bus.subscribe(Stage::Basecalling, logger);
    bus.subscribe(Stage::Basecalling, scheduler);

    bus.publish(Stage::Basecalling, "run-42");
    assert_eq!(calls.borrow().as_slice(), ["log:run-42", "demux-queued:run-42"]);

    // Unsubscribe by the id attach handed back — GoF's detach, integer-sized.
    bus.unsubscribe(Stage::Basecalling, log_id);
    bus.publish(Stage::Basecalling, "run-43");

    // A second event key: subscribers are per-stage, the bus is one map.
    let indexer = {
        let calls = calls.clone();
        move |run: &str| calls.borrow_mut().push(format!("index-built:{run}"))
    };
    bus.subscribe(Stage::Demultiplexing, indexer);
    bus.publish(Stage::Demultiplexing, "run-42");

    assert_eq!(
        calls.borrow().as_slice(),
        [
            "log:run-42",
            "demux-queued:run-42",
            "demux-queued:run-43",
            "index-built:run-42",
        ]
    );
    println!("broadcast to closures; the detach bookkeeping is a Vec index");
}
```

Why the rendering takes this shape: notification is calling every stored thing
that "takes an event" — which in Rust is exactly `Vec<Box<dyn FnMut(&Event)>>`
or, when subscribers share a real interface with state,
`Vec<Box<dyn Observer>>`. The event *enum* (both local sources key notifications
on concrete event types[^2] [^3]) keeps dispatch exhaustive and payload-typed,
which the stringly-typed OOP broadcast versions never were. The write-time rule
— closure registry or `Weak`-based trait bus — is
[render-observer-as-closure-or-trait-bus](../../../rust-review/references/idioms/render-observer-as-closure-or-trait-bus.md).

## When it earns its keep

- One event, many unknowable subscribers: plugin hooks, telemetry, reactive UI
  refresh — the dynamic-set premise GoF sold, which no Rust feature
  replaces.[^1]
- Event payloads want exhaustiveness: an event enum plus per-subscriber `match`
  makes "who reacts to what" auditable in a way the Observer class hierarchy
  never was.[^3]
- Cross-thread fan-out: subscribers as `Send` handlers, or an `mpsc` channel
  (the standard multi-producer queue) per subscriber — same topology, ownership
  explicit.[^3]

## When the language ate it

- One subscriber: call the function. Two: call two functions. The bus exists to
  decouple *unknown* numbers of consumers, not known ones.
- The `Observer` abstract base class: function values are the interface; a trait
  only re-enters when subscribers need several methods or shared state.[^2]
- Manual lifetime management of subscribers: where the subject's ownership could
  circle back, `Weak` references make detach happen at drop time — nothing to
  forget.[^4]
- Pull-shaped data: if consumers poll on their own schedule, that is iteration,
  not observation — [iterator-in-rust](iterator-in-rust.md).

## Related

- [render-observer-as-closure-or-trait-bus](../../../rust-review/references/idioms/render-observer-as-closure-or-trait-bus.md) — the write-time rule: closure
  registry or `Weak` bus, never an abstract observer base by reflex
- [mediator-in-rust](mediator-in-rust.md) — when the hub starts *routing* rather than broadcasting,
  it has become a Mediator
- [command-in-rust](command-in-rust.md) — the event carries data here; making it carry the *work*
  turns subscribers into an invoker
- [iterator-in-rust](iterator-in-rust.md) — pull instead of push
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — closures ate the Observer class;
  channels ate part of the Subject

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, dynamic-dependents motivation, attach/detach/notify structure,
    implicit-cascade warnings.)

[^2]: RefactoringGuru/design-patterns-rust — `behavioral/observer`: the note
    that a convenient Rust subscriber is a callable object — a lambda or an
    explicit function — passed to the event publisher, with explicit function
    objects unsubscribable:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/behavioral/observer>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch8 —
    `ch8/correct-calculator/src/observer.rs`: `Observer` (`Send + Sync`) over a
    `CalculatorEvent` enum, and a `Subject` trait whose `attach` returns an id
    consumed by `detach`, with `notify` fanning out to the registry. Repo (MIT),
    ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^4]: The `Weak` handle semantics — non-owning references that let an event bus
    or parent link stop keeping subscribers alive — are the standard Rust remedy
    for observer/subject ownership cycles:
    <https://doc.rust-lang.org/std/rc/struct.Weak.html>.
