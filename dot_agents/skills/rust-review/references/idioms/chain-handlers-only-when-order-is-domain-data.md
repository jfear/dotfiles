<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/chain-handlers-only-when-order-is-domain-data.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Chain request handlers only when the dispatch order is domain data

> TL;DR: build the `Option<Box<dyn Handler>>` linked pipeline when some caller
> actually composes or reorders the links at runtime; when the order is a fixed
> fact of the input grammar, one function with ordered arms says the same thing,
> allocation-free and exhaustively checked.

## Use when / avoid when

Use a chain when:

- Requests must pass along heterogeneous processors until one accepts, and the
  sequence is business knowledge: design-patterns-rust's patient walks
  `Reception -> Doctor -> Medical -> Cashier`, each department guarding its own
  step flag so a second pass reports "Patient registration is already done".
- Some caller assembles the pipeline per deployment: design-patterns-rust's
  README makes exactly this point about `Box` links — a generic chain nests one
  handler type per link ("full knowledge of the next of the next"), while `Box`
  "allows chaining in any combination": `Reception::new(doctor)` today,
  `Reception::new(cashier)` tomorrow.
- Handlers carry their own state and dependencies (a parser, a command
  processor) as in Design Patterns and Best Practices in Rust (DPBP) ch7, and
  the unhandled case is legitimately a runtime error: the terminal link answers
  `Err("No handler found for input: …")`.

Avoid a chain when:

- Nobody reorders anything — the builder wires the same three links in the same
  order every process start (DPBP ch7's `create_input_chain` pins command →
  assignment → expression; treat that pinning as the test: if only one order
  ever exists, the order is grammar, not data).
- A `match`/`if`-ladder in one dispatcher would carry the same priority: it
  allocates nothing, recurses nowhere, and adding a fourth input shape forces
  every site to face it, while a chain silently falls through to the terminal
  handler.
- Either every handler should run (a notification bus,
  [render-observer-as-closure-or-trait-bus](render-observer-as-closure-or-trait-bus.md)) or exactly one is chosen up front
  (a strategy, [render-strategy-as-trait-or-closure](render-strategy-as-trait-or-closure.md)) — "try in order until
  accepted" is a third thing and should not be faked with the other two.

## Idiomatic

```rust
// design-patterns-rust's shape, one file instead of main.rs + department/
// modules (the idiom is the shape, not the filesystem): the link is an
// `Option<Box<dyn Department>>` field and the walk is a default method.
// The payoff shows in `main`, where orders are *composed*.
trait Department {
    fn handle(&mut self, patient: &mut Patient);
    fn next(&mut self) -> &mut Option<Box<dyn Department>>;
    fn execute(&mut self, patient: &mut Patient) {
        self.handle(patient);
        if let Some(next) = &mut self.next() {
            next.execute(patient);
        }
    }
}

#[derive(Default)]
struct Patient {
    name: String,
    registered: bool,
    paid: bool,
    log: Vec<String>,
}

struct Reception {
    next: Option<Box<dyn Department>>,
}

struct Cashier {
    next: Option<Box<dyn Department>>,
}

impl Department for Reception {
    fn handle(&mut self, patient: &mut Patient) {
        if patient.registered {
            patient.log.push("registration already done".to_string());
        } else {
            patient.log.push(format!("registered {}", patient.name));
            patient.registered = true;
        }
    }
    fn next(&mut self) -> &mut Option<Box<dyn Department>> {
        &mut self.next
    }
}

impl Department for Cashier {
    fn handle(&mut self, patient: &mut Patient) {
        if patient.paid {
            patient.log.push("payment already done".to_string());
        } else {
            patient.log.push(format!("took money from {}", patient.name));
            patient.paid = true;
        }
    }
    fn next(&mut self) -> &mut Option<Box<dyn Department>> {
        &mut self.next
    }
}

fn main() {
    let mut chain = Reception {
        next: Some(Box::new(Cashier { next: None })),
    };
    let mut patient = Patient {
        name: "John".to_string(),
        ..Patient::default()
    };
    chain.execute(&mut patient);
    assert_eq!(patient.log, ["registered John", "took money from John"]);

    // Second visit: each link guards its own step and passes on.
    patient.log.clear();
    chain.execute(&mut patient);
    assert_eq!(
        patient.log,
        ["registration already done", "payment already done"]
    );

    // The order is data: a cashier-first intake for returning patients.
    let mut pay_first = Cashier {
        next: Some(Box::new(Reception { next: None })),
    };
    let mut visitor = Patient {
        name: "Amir".to_string(),
        ..Patient::default()
    };
    pay_first.execute(&mut visitor);
    assert_eq!(visitor.log, ["took money from Amir", "registered Amir"]);
    println!("the same links, composed in different orders");
}
```

## Non-idiomatic

```rust
// The same mechanism applied to a fixed grammar. The builder hard-wires the
// order once; no caller can or may reorder it — commands beat assignments
// beat expressions because the input language says so, not because any
// deployment chose it.
trait Handler {
    fn handle(&mut self, input: &str) -> Option<String>;
    fn next(&mut self) -> &mut Option<Box<dyn Handler>>;
    fn run(&mut self, input: &str) -> String {
        match self.handle(input) {
            Some(done) => done,
            None => match &mut self.next() {
                Some(next) => next.run(input),
                None => format!("no handler for {input}"),
            },
        }
    }
}

struct SlashCommand {
    next: Option<Box<dyn Handler>>,
}

struct Assignment {
    next: Option<Box<dyn Handler>>,
}

struct Expression {
    next: Option<Box<dyn Handler>>,
}

impl Handler for SlashCommand {
    fn handle(&mut self, input: &str) -> Option<String> {
        input.strip_prefix('/').map(|cmd| format!("cmd {cmd}"))
    }
    fn next(&mut self) -> &mut Option<Box<dyn Handler>> {
        &mut self.next
    }
}

impl Handler for Assignment {
    fn handle(&mut self, input: &str) -> Option<String> {
        let (name, value) = input.split_once('=')?;
        let value: f64 = value.trim().parse().ok()?;
        Some(format!("assign {} = {value}", name.trim()))
    }
    fn next(&mut self) -> &mut Option<Box<dyn Handler>> {
        &mut self.next
    }
}

impl Handler for Expression {
    fn handle(&mut self, input: &str) -> Option<String> {
        Some(format!("eval {input}"))
    }
    fn next(&mut self) -> &mut Option<Box<dyn Handler>> {
        &mut self.next
    }
}

// The order lives here and nowhere else — and never varies.
fn create_chain() -> Box<dyn Handler> {
    Box::new(SlashCommand {
        next: Some(Box::new(Assignment {
            next: Some(Box::new(Expression { next: None })),
        })),
    })
}

fn main() {
    let mut chain = create_chain();
    assert_eq!(chain.run("/undo"), "cmd undo");
    assert_eq!(chain.run("x = 2"), "assign x = 2");
    assert_eq!(chain.run("2 + 2"), "eval 2 + 2");
    println!("three boxes and a recursion to say what one match says");
}
```

Worse: three heap allocations, a vtable hop per link (the runtime method lookup
a `dyn` trait object performs), and a recursive `&mut Option<Box<dyn Handler>>`
walk to express what one function states flatly — `fn dispatch(input: &str)`:
strip a `/` prefix, else try `split_once('=')`, else evaluate. The chain's
*only* advantages are runtime composition and per-link extension, and this
program uses neither: the order is compile-time precedence, encoded once in
`create_chain`. Worse still, the fallthrough is invisible — a new input shape
that no handler claims is swallowed by the terminal `Expression` handler at
runtime, while a `match` with no catch-all makes the compiler enumerate the gap
([match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md)). DPBP ch7 is the honest middle: its
handlers are real types with real state (`CommandHandler` reaching a
`CommandProcessor`, parsers per link, terminal
`Err("No handler found for input: …")`), which is a workable pipeline — but its
`create_input_chain` pins one order for every run, so even there the dynamic
links spend budget on reorderability the program never exercises.

## Related

- [match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md) — the fixed-order alternative that
  keeps the compiler's list of gaps
- [render-command-objects-for-deferred-undo](render-command-objects-for-deferred-undo.md) — what DPBP's chain links do once
  they accept: queue a command
- [render-observer-as-closure-or-trait-bus](render-observer-as-closure-or-trait-bus.md) — broadcast to all subscribers,
  not pass-until-handled
- [mediator-owns-components-top-down](mediator-owns-components-top-down.md) — a hub replaces the links when the
  routing needs a single authority
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — the `Box<dyn Handler>` link in
  `next` is that collection, one element at a time
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — design-patterns-rust's
  generic-nesting complaint is this rule's open/closed call
- [render-strategy-as-trait-or-closure](render-strategy-as-trait-or-closure.md) — choose-one-algorithm, the neighbor
  the chain is not

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- design-patterns-rust — behavioral/chain-of-responsibility/README.md: the
  patient walk `Patient -> Reception -> Doctor -> Medical -> Cashier`; "The
  chain is constructed using `Box` pointers, which means dynamic dispatch";
  generics would need `Reception::<Doctor::<Medical::<Cashier>>>` ("full
  knowledge of the 'next of the next'") while `Box` "allows chaining in any
  combination"; the second run's per-link guards ("Patient registration is
  already done")
- Design-Patterns-and-Best-Practices-in-Rust —
  ch7/correct-calculator/src/chain.rs: `InputHandler` with `set_next` and a
  forwarding `BaseHandler`; `CommandHandler` / `VariableAssignmentHandler` /
  `ExpressionHandler` over a shared `CommandProcessor`; `create_input_chain`
  pinning the order; the terminal handler's
  `Err("No handler found for input: …")`
