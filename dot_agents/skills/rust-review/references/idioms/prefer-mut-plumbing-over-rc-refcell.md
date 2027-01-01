<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/prefer-mut-plumbing-over-rc-refcell.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Thread `&mut` explicitly; reach for `Rc<RefCell<T>>` only when signatures genuinely cannot

> TL;DR: draw one ownership tree and pass `&mut` as method arguments;
> `Rc<RefCell<T>>` moves the borrow check into the runtime as a panic, so save
> it for shapes no signature can thread.

## Use when / avoid when

Use `&mut` plumbing when:

- You can draw the ownership top-down: a mediator/owner holds the components and
  control flow starts in `main`, so mutable access travels as an argument of
  each call.
- You catch yourself wrapping a field in `Rc<RefCell<T>>` just so a method can
  mutate through `&self` — that wrapper is a cost signal; re-draw the owner
  instead.
- A collaborator needs the object only during one call: pass `&mut` for the
  duration of the call instead of storing a reference to it.

Avoid plumbing (shared mutability is the honest shape) when:

- The values form a genuinely shared mutable graph — parent links, observer
  lists, sibling nodes mutating each other — with no top-down owner; keep the
  `Rc` graph but break its cycles with weak links
  ([break-rc-cycles-with-weak](break-rc-cycles-with-weak.md)) and confine the mutability.
- The sharing crosses threads: `&mut` does not travel between threads, so
  `Arc<Mutex<T>>`, wrapped at the boundary
  ([wrap-shared-mutability-at-boundary](wrap-shared-mutability-at-boundary.md)), is the fix.
- The mutation is genuine interior state (a memo cache, instrumentation):
  idiomatic-rust-book presents `RefCell` as ordinary mutability behind an
  immutable binding there, not as a defeat.

## Idiomatic

```rust,run
// Top-down ownership: the station mediates, control flow starts in main, and
// mutable access arrives as an argument. No Rc, no RefCell anywhere.
struct Station {
    occupied_by: Option<String>,
    log: Vec<String>,
}

impl Station {
    fn new() -> Self {
        Self {
            occupied_by: None,
            log: Vec::new(),
        }
    }

    fn request_slot(&mut self, train: &str) -> bool {
        if self.occupied_by.is_some() {
            self.log.push(format!("{train} waits"));
            false
        } else {
            self.occupied_by = Some(train.to_string());
            self.log.push(format!("{train} arrived"));
            true
        }
    }

    fn release_slot(&mut self, train: &str) {
        if self.occupied_by.as_deref() == Some(train) {
            self.occupied_by = None;
            self.log.push(format!("{train} departed"));
        }
    }
}

struct Engine {
    name: String,
    docked: bool,
}

impl Engine {
    // A component does not store a reference to the mediator; it receives
    // the mediator via a method call.
    fn arrive_at(&mut self, station: &mut Station) {
        self.docked = station.request_slot(&self.name);
    }
}

fn run_round_trip(engine: &mut Engine, station: &mut Station) {
    engine.arrive_at(station);
    if engine.docked {
        station.release_slot(&engine.name);
        engine.docked = false;
    }
}

fn main() {
    let mut station = Station::new();
    let mut first = Engine {
        name: String::from("Train 1"),
        docked: false,
    };
    let mut second = Engine {
        name: String::from("Train 2"),
        docked: false,
    };
    run_round_trip(&mut first, &mut station);
    run_round_trip(&mut second, &mut station);
    assert_eq!(
        station.log,
        [
            String::from("Train 1 arrived"),
            String::from("Train 1 departed"),
            String::from("Train 2 arrived"),
            String::from("Train 2 departed"),
        ]
    );
    println!("mutable collaboration with zero Rc<RefCell>");
}
```

This is the mediator book's "thinking in terms of OWNERSHIP" rewrite: the
mediator owns the coordination state, components hold no reference to it and get
it as a `&mut` parameter per call. Exclusivity stays machine-checked — double
mutation of the station is a compile error, and there is no runtime borrow
bookkeeping on any access.

## Non-idiomatic

```rust,run
use std::cell::RefCell;
use std::collections::HashMap;
use std::panic::AssertUnwindSafe;
use std::rc::Rc;

struct Calculator {
    // Shared ownership smuggles the variable map to every collaborator;
    // borrow rules are now checked at runtime.
    vars: Rc<RefCell<HashMap<String, f64>>>,
}

impl Calculator {
    fn new() -> Self {
        Self {
            vars: Rc::new(RefCell::new(HashMap::new())),
        }
    }

    fn share(&self) -> Rc<RefCell<HashMap<String, f64>>> {
        Rc::clone(&self.vars)
    }
}

fn main() {
    let _hook = std::panic::set_hook(Box::new(|_| {}));
    let calc = Calculator::new();
    let helper = calc.share();
    helper.borrow_mut().insert(String::from("x"), 10.0);
    assert_eq!(calc.vars.borrow().get("x"), Some(&10.0));

    let clashing = std::panic::catch_unwind(AssertUnwindSafe(|| {
        let read = calc.vars.borrow();
        let _write = calc.vars.borrow_mut();
        assert_eq!(read.len(), 1);
    }));
    assert!(
        clashing.is_err(),
        "a borrow clash that plumbing would reject at compile time panics here"
    );
    println!("Rc<RefCell> moves borrow violations from compile time to runtime panic");
}
```

Worse: the design pattern book renders this shape as the cost signal it is —
`BadCalculator` wraps every field in `Rc<RefCell<…>>` ("Misusing Rc and
RefCell") and the rewrite is plain ownership with `&mut self` methods, keeping
`Arc<Mutex<…>>` only "when truly needed" for threads. The mediator book names
the exact tax: `Rc`/`RefCell` "hide objects from compiler eyes", borrow checks
"move into the runtime", and an invalid implementation "will lead to panic in
runtime" — the demo above catches one such panic live. Every field type also
announces that nobody knows who owns what, pushing the reader from the borrow
checker to prose.

The other camp, fairly stated: idiomatic-rust-book treats interior mutability
(mutation through a shared reference) as the standard answer rather than a last
resort — its immutability review takes a `String` that "cannot be changed",
wraps it as `RefCell::from(immutable_string)`, and mutates through
`borrow_mut()` as if nothing happened, and its graph chapters (linked list,
observer) keep shared `Rc`/`RefCell` as the working shape. The steelman is real:
some mutable structures are accepted by no signature — the mediator README
itself concedes the direct OOP form "won't pass unless oversimplified". When
that genuine aliasing is what the domain demands, runtime-checked beats
unchecked: worse than the borrow checker, better than `unsafe`. The rule above
orders first resorts; it does not forbid the tool.

## Related

- [show-mutation-in-self-receiver](show-mutation-in-self-receiver.md) — the same smell one level down: hiding
  mutation behind `&self`
- [cell-replace-to-mutate-behind-shared-ref](cell-replace-to-mutate-behind-shared-ref.md) — if the mutation is only
  whole-value swaps, plain `Cell` is lighter than `RefCell`
- [break-rc-cycles-with-weak](break-rc-cycles-with-weak.md) — once the graph is shared anyway, weak links
  stop it from leaking
- [wrap-shared-mutability-at-boundary](wrap-shared-mutability-at-boundary.md) — when shared mutability is required,
  confine it in a newtype instead of scattering raw locks

## Sources

Upstream:
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>
, <https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/brndnmtthws/idiomatic-rust-book>

- Design-Patterns-and-Best-Practices-in-Rust —
  ch3/bad-calculator/src/rc_and_refcell.rs: "Misusing Rc and RefCell" —
  `BadCalculator` wraps `current_expression`, `variables`, and expression state
  in `Rc<RefCell<…>>`; the better approach uses plain `HashMap`/`Vec` fields
  with `&mut self` methods, and `ThreadSafeCalculator` adds `Arc<Mutex<…>>` only
  as the "thread-safe version when truly needed"
- design-patterns-rust — behavioral/mediator/README.md: the OOP mediator
  ("mutable structures have mutable references to a shared mutable object which
  in turn has mutable references back") breaks the borrow checker;
  `Rc<RefCell<..>>` "moves borrow checks into the runtime that means panicking
  in case of borrow rules violation"; the top-down-ownership rewrite where the
  mediator takes ownership and components "get the reference via a method call"
- idiomatic-rust-book — ch09/immutability-review/src/main.rs (counter-position):
  `RefCell::from(immutable_string)` then `borrow_mut().push_str(…)` presented as
  ordinary mutability behind an immutable binding
