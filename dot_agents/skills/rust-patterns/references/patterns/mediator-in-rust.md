<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/mediator-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Mediator in Rust — alive only inverted: the mediator *owns* the components and hands itself to them per call

> TL;DR: the OOP Mediator — peers holding references to a central hub — is
> precisely the graph the borrow checker refuses; what compiles is the inversion
> where the hub owns every component and passes `&mut dyn Mediator` into each
> call, which delivers the same decoupling with a compile-time ownership proof
> (single-threaded, no locks).

## The pattern (OOP origin)

### Intent

Define an object that encapsulates how a set of objects interact, so they
collaborate only through the mediator instead of referring to each other
explicitly.[^1]

### Motivation

In a GUI dialog, widgets wire to widgets: a checkbox enables two text fields and
disables a button, each relation a direct reference. The graph tangles as
relations multiply. Pull the interaction logic into one Mediator — the dialog,
the control tower, the MVC controller — and each colleague (the participating
widget) becomes a simple object that reports events upward.[^1]

### Structure

```text
                          +--------------------+
                          |      Mediator      |  knows the interaction
                          |  + notify(sender)  |  rules in one place
                          +--------------------+
                             ^    ^    ^
                    reports  |    |    |  reports
                  +----------+    |    +----------+
                  |               |                |
          +------------+  +------------+  +------------+
          | Colleague  |  | Colleague  |  | Colleague  |   no peer edges:
          |  event()   |  |  event()   |  |  event()   |   peers never
          +------------+  +------------+  +------------+   touch each other
```

### Consequences

Many-to-many relations collapse to star topology, interaction logic is reused,
and colleagues stay simple. The classic complaint: the mediator becomes a god
object that knows everything.[^1] In Rust there is a harsher consequence: the
naive port does not compile at all (see *The Rust rendering*).

## The Rust rendering

The naive port — each colleague stores a reference (or pointer) to the hub while
the hub stores the colleagues — is the shape Rust rejects outright: peers
holding mutable cross-references is the anti-pattern design-patterns-rust opens
its Mediator chapter with, and the borrow checker stops the first naive
implementation before it ever runs.[^2] That repo ships two compiling variants,
and the good one is an ownership inversion: **the mediator owns the components,
and components receive the mediator as a call parameter** rather than storing
it. Its `TrainStation` keeps `HashMap<String, Box<dyn Train>>`; `Train::arrive`
and `depart` take `&mut dyn Mediator`; when a train departs, the station
*removes* the next train from its map, calls `arrive(self)` on it, and puts it
back — the borrow checker is satisfied precisely because ownership never
overlaps.[^2]

Williams's calculator shows the other compiling shape and its price: components
each hold `Arc<Mutex<dyn CalculatorMediator>>` and notify through the shared
lock, so the hub outlives any single call — the cost is a mutex on every
notification and `Send + Sync` bounds (values safe to move and share across
threads) the OOP original never asked for.[^3]

A run board for a sequencing workflow — the inverted ownership, one platform and
one queue:

```rust,warn
use std::collections::{HashMap, VecDeque};

// The hub's interface: components report events and get an answer.
trait Board {
    fn notify_arrival(&mut self, station: &str) -> bool;
    fn notify_departure(&mut self, station: &str);
}

// A station receives the board per call — it never stores it.
trait Station {
    fn name(&self) -> &'static str;
    fn arrive(&mut self, board: &mut dyn Board);
    fn depart(&mut self, board: &mut dyn Board);
}

// The mediator OWNS every station: the only edge direction Rust allows
// to be mutable.
struct RunBoard {
    working: Option<String>,
    queue: VecDeque<String>,
    stations: HashMap<String, Box<dyn Station>>,
}

impl RunBoard {
    fn new() -> Self {
        Self {
            working: None,
            queue: VecDeque::new(),
            stations: HashMap::new(),
        }
    }

    fn accept(&mut self, mut station: impl Station + 'static) {
        station.arrive(self);
        self.stations.insert(station.name().to_string(), Box::new(station));
    }

    fn finish(&mut self, name: &str) {
        // Remove first: the station must not be borrowed by the map while
        // the board is passed to it. This dance *is* the pattern in Rust.
        if let Some(mut station) = self.stations.remove(name) {
            station.depart(self);
            self.stations.insert(name.to_string(), station);
        }
    }

    fn working(&self) -> Option<&str> {
        self.working.as_deref()
    }

    fn waiting(&self) -> usize {
        self.queue.len()
    }
}

impl Board for RunBoard {
    fn notify_arrival(&mut self, station: &str) -> bool {
        if self.working.is_some() {
            self.queue.push_back(station.to_string());
            false
        } else {
            self.working = Some(station.to_string());
            true
        }
    }

    fn notify_departure(&mut self, station: &str) {
        if self.working.as_deref() != Some(station) {
            return;
        }
        self.working = None;
        if let Some(next) = self.queue.pop_front() {
            if let Some(mut next_station) = self.stations.remove(&next) {
                // Hand ourselves down; arrive() re-registers via notify_arrival.
                next_station.arrive(self);
                self.stations.insert(next, next_station);
            }
        }
    }
}

struct Basecaller;

impl Station for Basecaller {
    fn name(&self) -> &'static str {
        "basecaller"
    }

    fn arrive(&mut self, board: &mut dyn Board) {
        if board.notify_arrival(self.name()) {
            println!("basecaller: taking the flow cell");
        } else {
            println!("basecaller: queued");
        }
    }

    fn depart(&mut self, board: &mut dyn Board) {
        println!("basecaller: done");
        board.notify_departure(self.name());
    }
}

struct Demultiplexer;

impl Station for Demultiplexer {
    fn name(&self) -> &'static str {
        "demultiplexer"
    }

    fn arrive(&mut self, board: &mut dyn Board) {
        if board.notify_arrival(self.name()) {
            println!("demultiplexer: taking the flow cell");
        } else {
            println!("demultiplexer: queued");
        }
    }

    fn depart(&mut self, board: &mut dyn Board) {
        println!("demultiplexer: done");
        board.notify_departure(self.name());
    }
}

fn main() {
    let mut board = RunBoard::new();
    board.accept(Basecaller);
    board.accept(Demultiplexer);

    // Hub routing is observable, and no station knows another exists.
    assert_eq!(board.working(), Some("basecaller"));
    assert_eq!(board.waiting(), 1);

    board.finish("basecaller");

    assert_eq!(board.working(), Some("demultiplexer"));
    assert_eq!(board.waiting(), 0);
    println!("the board routed the handoff; stations never referenced each other");
}
```

Why the rendering takes this shape: Mediator's value is that peer knowledge
lives in one place; Rust *enforces* that purity — a stored peer reference is a
borrow graph the compiler rejects, so either interaction state lives in the
owner (top-down, cost: nothing) or in shared cells (Arc/Mutex, cost: locking and
sendability bounds). The remove-call-reinsert dance inside `finish` is not
incidental plumbing; it is the pattern, expressed as ownership. The write-time
rule is [mediator-owns-components-top-down](../../../rust-review/references/idioms/mediator-owns-components-top-down.md).

## When it earns its keep

- Genuine many-to-many routing centralized as domain logic: schedulers, workflow
  boards, station/platform queues — cases where the routing state (who is
  working, who waits) *is* the product.[^2]
- A controller layer over independent components: evaluation, storage, and
  display in Williams's calculator exchange events only through the
  mediator.[^3]
- You want the god-object complaint to be *visible*: one struct holding all
  interaction state beats a peer graph where the logic hides in six places.

## When the language ate it

- Pairwise interaction: two components that talk are a function call; a hub for
  two is a third party nobody asked for.
- One-to-many notification (the mediator's broadcast half): that is Observer —
  closures in an event map or a `Weak` bus (non-owning handles), see
  [observer-in-rust](observer-in-rust.md) — with none of the hub's routing state.
- Sequential hand-off: Chain of Responsibility passes the request along; no
  component stores the hub there either, see
  [chain-of-responsibility-in-rust](chain-of-responsibility-in-rust.md).
- The `Arc<Mutex<dyn Mediator>>` port itself: reachable, but the moment you add
  it, ask whether restructuring ownership removes the need for shared mutable
  state entirely.[^2]

## Related

- [mediator-owns-components-top-down](../../../rust-review/references/idioms/mediator-owns-components-top-down.md) — the write-time rule: own the
  components, pass yourself per call
- [observer-in-rust](observer-in-rust.md) — the broadcast-shaped half of this pattern, without the
  routing brain
- [chain-of-responsibility-in-rust](chain-of-responsibility-in-rust.md) — routing as a relay instead of a hub
- [command-in-rust](command-in-rust.md) — what the components hand around when they defer their
  work
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — for two components, the language
  (one plain call) ate it

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, tangled-widget motivation, star-topology structure and god-mediator
    consequence.)

[^2]: RefactoringGuru/design-patterns-rust — `behavioral/mediator`: the note
    that OO-style mediators with cross-references between components are an
    anti-pattern Rust will not compile, plus two working variants —
    `mediator-top-down` (station owns the trains map; `arrive`/`depart` take
    `&mut dyn Mediator`; departure removes, calls, and reinserts the next train)
    and `mediator-rc-refcell` (shared handles):
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/behavioral/mediator>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch7 —
    `ch7/correct-calculator/src/mediator.rs`: the `CalculatorMediator` trait
    with an event enum, components holding `Arc<Mutex<dyn CalculatorMediator>>`
    and notifying through the shared lock. Repo (MIT), ideas adapted with
    attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.
