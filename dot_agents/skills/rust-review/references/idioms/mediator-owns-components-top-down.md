<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/mediator-owns-components-top-down.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Let the mediator own its components and pass itself per call

> TL;DR: move the components into the mediator and hand it `&mut dyn Mediator`
> as a parameter of each component call — no stored back-pointers, so the borrow
> checker stays in charge; wiring the components to each other through
> `Rc<RefCell<_>>` or `Arc<Mutex<dyn _>>` handles is the fallback tax, paid only
> when components truly outlive the mediator's calls.

## Use when / avoid when

Use top-down ownership when:

- You are wiring the Gang of Four (GoF) dialog/controller and started from the
  OO sketch — "every component has a link to a mediator" *and* "a mediator has a
  link to every object". design-patterns-rust reads it in Rust terms: "mutable
  structures have mutable references to a shared mutable object (mediator) which
  in turn has mutable references back to those mutable structures", and a
  re-entrant notification (component notified, mediator notifies another, that
  one calls back) is the second mutable borrow — "Bang!".
- You own both the components and the event loop: the station takes ownership
  (`station.accept(train1)` moves the train in), callers address components by
  name or id afterwards, and each `arrive`/`depart` receives
  `mediator: &mut dyn Mediator` per call.
- Re-entrant coordination is normal (an arrival that releases a queued train):
  it compiles precisely because ownership flows top-down, so nested `&mut` calls
  follow the ownership tree instead of fighting a graph.

Pay the wrapped-handle tax — the counter-position in Design Patterns and Best
Practices in Rust (DPBP) — when:

- Components are shared beyond one main loop and must cross threads: DPBP's
  calculator mediator is `pub trait CalculatorMediator: Send + Sync` (values
  safe to move/share across threads), every component stores
  `Arc<Mutex<dyn CalculatorMediator>>`, and the book ships this wiring as the
  pattern's Rust form in both its ch7 and ch8 calculators. design-patterns-rust
  likewise ships a single-threaded `Rc<RefCell<..>>` binary where "all trait
  methods are read-only" and the cells "take responsibility for the mutable
  borrowing from compiler to runtime" — explicitly framed as mimicking OOP,
  "with quite unpredictable behavior in runtime with panics here and there".
- If you pay: break the cycles with `Weak` (the non-owning reference)
  deliberately ([break-rc-cycles-with-weak](break-rc-cycles-with-weak.md)), and re-read
  [wrap-shared-mutability-at-boundary](wrap-shared-mutability-at-boundary.md) before every `unwrap()` on a lock that
  can be re-entered from a callback — `std::sync::Mutex` is not reentrant.

## Idiomatic

```rust
// design-patterns-rust's mediator-top-down (station, trains, main in one
// file — the idiom is the shape, not the filesystem): the station owns the
// trains; a train never stores the mediator, it receives it per call.
trait Mediator {
    fn notify_about_arrival(&mut self, train_name: &str) -> bool;
    fn notify_about_departure(&mut self, train_name: &str);
}

trait Train {
    fn name(&self) -> &str;
    fn arrive(&mut self, mediator: &mut dyn Mediator);
    fn depart(&mut self, mediator: &mut dyn Mediator);
}

#[derive(Default)]
struct Station {
    trains: Vec<Box<dyn Train>>,
    platform: Option<String>,
    queue: Vec<String>,
    log: Vec<String>,
}

impl Mediator for Station {
    fn notify_about_arrival(&mut self, train_name: &str) -> bool {
        if self.platform.is_some() {
            self.queue.push(train_name.to_string());
            self.log.push(format!("{train_name}: blocked, waiting"));
            false
        } else {
            self.platform = Some(train_name.to_string());
            self.log.push(format!("{train_name}: arrived"));
            true
        }
    }

    fn notify_about_departure(&mut self, train_name: &str) {
        if self.platform.as_deref() != Some(train_name) {
            return;
        }
        self.platform = None;
        self.log.push(format!("{train_name}: leaving"));
        if !self.queue.is_empty() {
            let next_name = self.queue.remove(0);
            let index = self
                .trains
                .iter()
                .position(|train| train.name() == next_name)
                .unwrap();
            // Take the train out of the map before calling it: the nested
            // `notify_about_arrival(self)` below is then just another
            // borrow of `self`, legal because nothing else is borrowed.
            let mut next_train = self.trains.remove(index);
            next_train.arrive(self);
            self.trains.push(next_train);
        }
    }
}

impl Station {
    pub fn accept(&mut self, mut train: impl Train + 'static) {
        train.arrive(self);
        self.trains.push(Box::new(train));
    }

    pub fn depart(&mut self, name: &str) {
        match self.trains.iter().position(|t| t.name() == name) {
            Some(index) => {
                let mut train = self.trains.remove(index);
                train.depart(self);
                self.trains.push(train);
            }
            None => self.log.push(format!("'{name}' is not on the station")),
        }
    }
}

struct PassengerTrain {
    name: String,
}

struct FreightTrain {
    name: String,
}

impl Train for PassengerTrain {
    fn name(&self) -> &str {
        &self.name
    }
    fn arrive(&mut self, mediator: &mut dyn Mediator) {
        mediator.notify_about_arrival(&self.name);
    }
    fn depart(&mut self, mediator: &mut dyn Mediator) {
        mediator.notify_about_departure(&self.name);
    }
}

impl Train for FreightTrain {
    fn name(&self) -> &str {
        &self.name
    }
    fn arrive(&mut self, mediator: &mut dyn Mediator) {
        mediator.notify_about_arrival(&self.name);
    }
    fn depart(&mut self, mediator: &mut dyn Mediator) {
        mediator.notify_about_departure(&self.name);
    }
}

fn main() {
    let mut station = Station::default();
    station.accept(PassengerTrain {
        name: "Train 1".to_string(),
    });
    station.accept(FreightTrain {
        name: "Train 2".to_string(),
    });
    assert_eq!(station.platform.as_deref(), Some("Train 1"));
    assert_eq!(station.queue, ["Train 2"]);

    // Departure re-enters the mediator: Train 1 leaves, the mediator calls
    // the queued Train 2 — nested `&mut` calls, checked at compile time.
    station.depart("Train 1");
    assert_eq!(station.platform.as_deref(), Some("Train 2"));

    station.depart("Train 2");
    assert_eq!(station.platform, None);
    station.depart("Train 3");
    assert_eq!(
        station.log,
        [
            "Train 1: arrived",
            "Train 2: blocked, waiting",
            "Train 1: leaving",
            "Train 2: arrived",
            "Train 2: leaving",
            "'Train 3' is not on the station",
        ]
    );
    println!("one owner, events per call, no reference graph");
}
```

## Non-idiomatic

```rust
use std::sync::{Arc, Mutex};

// The OO wiring, kept alive by wrapping every hop: components hold a
// permanent handle on the mediator, the mediator holds its components back,
// and construction runs as a back-filling dance (DPBP ch7/ch8
// `create_mediator_system` with its `set_*` methods).
trait Mediator: Send + Sync {
    fn notify_result(&mut self, value: f64);
    fn last_result(&self) -> Option<f64>;
}

trait Evaluator: Send + Sync {
    fn evaluate(&self, a: f64, b: f64) -> f64;
}

trait View: Send + Sync {
    fn render(&mut self, line: &str);
}

struct Controller {
    evaluator: Option<Arc<dyn Evaluator>>,
    view: Option<Arc<Mutex<dyn View>>>,
    last: Option<f64>,
}

struct AddEvaluator {
    mediator: Arc<Mutex<dyn Mediator>>,
}

#[derive(Default)]
struct Console {
    lines: Vec<String>,
}

impl Mediator for Controller {
    fn notify_result(&mut self, value: f64) {
        self.last = Some(value);
        let line = format!("result {value}");
        if let Some(view) = &self.view {
            view.lock().unwrap().render(&line);
        }
    }
    fn last_result(&self) -> Option<f64> {
        self.last
    }
}

impl Evaluator for AddEvaluator {
    fn evaluate(&self, a: f64, b: f64) -> f64 {
        let value = a + b;
        self.mediator.lock().unwrap().notify_result(value);
        value
    }
}

impl View for Console {
    fn render(&mut self, line: &str) {
        self.lines.push(line.to_string());
    }
}

fn main() {
    // The mediator must exist before the components and the components
    // before the mediator, so each side is back-filled after construction.
    let controller = Arc::new(Mutex::new(Controller {
        evaluator: None,
        view: None,
        last: None,
    }));
    let mediator_handle: Arc<Mutex<dyn Mediator>> = controller.clone();
    let evaluator: Arc<dyn Evaluator> = Arc::new(AddEvaluator {
        mediator: mediator_handle,
    });
    let console = Arc::new(Mutex::new(Console::default()));
    {
        let mut guard = controller.lock().unwrap();
        guard.evaluator = Some(Arc::clone(&evaluator));
        guard.view = Some(console.clone());
    }

    assert_eq!(evaluator.evaluate(2.0, 3.0), 5.0);
    assert_eq!(console.lock().unwrap().lines, ["result 5"]);
    assert_eq!(controller.lock().unwrap().last_result(), Some(5.0));

    let probe = Arc::downgrade(&controller);
    drop(controller);
    drop(evaluator);
    // controller <-> evaluator hold strong Arcs on each other: the graph
    // survives main dropping both of its handles.
    assert_eq!(probe.strong_count(), 1);
    println!("every call site pays a lock; the cycle pays forever");
}
```

Worse: nothing is shared that needs sharing — main drives every event — yet each
hop is wrapped. Every method body grows a `lock().unwrap()` (`notify_result`
locks to reach the view; `evaluate` locks to report), the mediator's own
components are `Option`s back-filled after construction because each side needs
the other first, and the two ownership arrows are strong `Arc`s again: the
assert counts the mediator still alive after main dropped it, exactly the cycle
top-down ownership makes unrepresentable ([break-rc-cycles-with-weak](break-rc-cycles-with-weak.md) should
be the apology, not the plan — [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md)). And the
design-patterns-rust README's re-entrancy diagram survives the wrapping
unchanged in spirit: a `View` that calls the mediator inside `render` takes the
same mutex twice, and `std::sync::Mutex` is not reentrant — deadlock where the
naive `&mut` version got a compile error. The counter-position, fairly stated:
DPBP presents this wrapped shape as the pattern itself —
`CalculatorMediator: Send + Sync` with `Arc<Mutex<dyn …>>` on both sides is what
lets calculator components live on separate threads, a requirement top-down's
single-owner tree cannot meet; design-patterns-rust's own second binary runs the
single-threaded `Rc<RefCell<..>>` cousin, all trait methods read-only, for the
same reason — components that address each other outside a mediator call.
design-patterns-rust's verdict is the honest one ("a safe mutability being
checked at compilation time" for ownership versus "panics here and there" for
the cells): share only what outlives the call, and count the wrapping as the tax
that it is.

## Related

- [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md) — the general rule this note is the
  GoF-shaped instance of
- [break-rc-cycles-with-weak](break-rc-cycles-with-weak.md) — the minimum rescue for wrapped wiring, not a
  license for it
- [wrap-shared-mutability-at-boundary](wrap-shared-mutability-at-boundary.md) — if handles are unavoidable, where the
  `Mutex` belongs
- [render-observer-as-closure-or-trait-bus](render-observer-as-closure-or-trait-bus.md) — broadcast without an arbitrator,
  when the mediator never says no
- [chain-handlers-only-when-order-is-domain-data](chain-handlers-only-when-order-is-domain-data.md) — distributed links versus a
  central hub for the same routing problem
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — the mediator's
  `trains: Vec<Box<dyn Train>>` is that collection
- [keep-published-types-send-sync](keep-published-types-send-sync.md) — why DPBP reaches for `Arc<Mutex<dyn …>>`
  instead of `Rc<RefCell<…>>`

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- design-patterns-rust — behavioral/mediator/README.md: the OO pseudo-code
  ("every component has a link to a mediator", "a mediator has a link to every
  object") and its Rust reading — mutable structures with mutable references to
  a shared mutable object "which in turn has mutable references back", with the
  point-1/2/3 re-entrancy diagram ending "Bang!"; `mediator-rc-refcell`: "all
  trait methods are read-only", `Rc`/`RefCell` "take responsibility for the
  mutable borrowing from compiler to runtime", OOP-mimicking "with quite
  unpredictable behavior in runtime with panics here and there";
  `mediator-top-down`: "the key point is thinking in terms of OWNERSHIP", the
  `Train`/`Mediator` traits with `mediator: &mut dyn Mediator` parameters,
  `station.accept(train1)` taking ownership, departing by name, "a safe
  mutability being checked at compilation time", Cursive as the real-world
  example
- Design-Patterns-and-Best-Practices-in-Rust —
  ch7/correct-calculator/src/mediator.rs: `CalculatorMediator: Send + Sync`
  behind `Arc<Mutex<…>>`; components (`EvaluationComponent`, `VariableStorage`,
  `ConsoleDisplay`) each store `Arc<Mutex<dyn CalculatorMediator>>`;
  `CalculatorMediatorImpl` holds `Option<Arc<…>>` components filled via
  `set_evaluator`, `set_variables`, and `set_display`; `create_mediator_system`
  performs the back-fill; every notify arm locks and unwraps
- Design-Patterns-and-Best-Practices-in-Rust —
  ch8/correct-calculator/src/mediator.rs: the same `Arc<Mutex<dyn …>>` mediator
  wiring carried unchanged into the chapter-8 "correct" calculator — the book's
  standing answer to the pattern's Rust form
