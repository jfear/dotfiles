<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/chain-of-responsibility-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Chain of Responsibility in Rust — a live shape only where dispatch order is data: `Option<Box<dyn Handler>>` links; plain sequencing everywhere else *(contested)*

> TL;DR: the linked pipeline of try-or-forward handlers compiles directly as a
> trait with an `Option<Box<dyn Handler>>` successor and genuinely fits request
> processing where *which stage accepts* is discovered per request — and is
> indirection for its own sake when the chain is fixed by the programmer at
> startup.

## The pattern (OOP origin)

### Intent

Avoid coupling a request sender to several potential receivers by giving more
than one object a chance to handle the request; pass the request along a chain
of receivers until one handles it.[^1]

### Motivation

Some requests have several plausible handlers that differ in kind or in
authority — the Gang of Four's (GoF) expense-approval example passes through
colleague after colleague, each entitled to approve up to a limit. The sender
should not know which handler, or how many, sit behind it; each handler decides
to act or to forward to its successor.[^1]

### Structure

```text
            +--------------------+
            |      Client        |
            |  send(request)     |
            +--------------------+
                    |
                    | knows only the head of the chain
                    v
            +--------------------+   successor   +--------------------+
            |      Handler       |-------------->|      Handler       |--> ...
            |  + handle(request) |               |  + handle(request) |
            +--------------------+               +--------------------+
                 ^
                 | implements
      +----------+-----------+
      |  ConcreteHandlers    |   each: recognize? handle : pass on
      +----------------------+
```

### Consequences

Senders and handlers vary independently, and the chain can be reconfigured at
runtime. GoF's own warnings: a request may reach the end of the chain unhandled,
latency grows with chain length, and the control flow becomes hard to see —
"which handler actually ran" no longer appears in the call site.[^1]

## The Rust rendering

The port is literal: a trait, each concrete handler holding
`Option<Box<dyn Handler>>`, and the pass-or-forward loop as a default trait
method. Design-patterns-rust's clinic example wires
`Reception → Doctor → Medical → Cashier` out of `Box` pointers and explains why
*not* generics: a statically-typed chain would need the type of the whole tail
at every link — `Reception<Doctor<Medical<Cashier>>>` — so chain membership must
be dynamic dispatch, decided at runtime rather than in the type.[^2] Williams
uses the shape for a calculator REPL's input pipeline: a slash-command handler
(`/undo`, `/history`) in front of a variable-assignment handler (`x = expr`) in
front of an expression evaluator that always accepts — the last stage is the
catch-all that guarantees the request is handled.[^3]

A QC triage line for sequencing reads: the first rule that recognizes the read
decides its fate, the rest never run.

```rust,warn
struct Read {
    bases: String,
}

// The first rule that claims a read decides its fate; the rest never run.
trait QcRule {
    fn verdict(&self, read: &Read) -> Option<String>;
    fn next(&self) -> Option<&dyn QcRule>;

    fn run(&self, read: &Read) -> String {
        match self.verdict(read) {
            Some(verdict) => verdict,
            None => match self.next() {
                Some(next) => next.run(read),
                None => "pass".to_string(),
            },
        }
    }
}

struct TooManyNs {
    limit: usize,
    next: Option<Box<dyn QcRule>>,
}

impl QcRule for TooManyNs {
    fn verdict(&self, read: &Read) -> Option<String> {
        let ns = read.bases.matches('N').count();
        (ns > self.limit)
            .then(|| format!("mask: {ns} ambiguous bases"))
    }

    fn next(&self) -> Option<&dyn QcRule> {
        self.next.as_deref()
    }
}

struct TooShort {
    min: usize,
    next: Option<Box<dyn QcRule>>,
}

impl QcRule for TooShort {
    fn verdict(&self, read: &Read) -> Option<String> {
        (read.bases.len() < self.min)
            .then(|| format!("drop: {} < {} bases", read.bases.len(), self.min))
    }

    fn next(&self) -> Option<&dyn QcRule> {
        self.next.as_deref()
    }
}

fn main() {
    // Tail of the chain is `None`: an unclaimed read falls through to "pass".
    let triage = TooManyNs {
        limit: 10,
        next: Some(Box::new(TooShort { min: 50, next: None })),
    };

    let ambiguous = Read {
        bases: "ACGT".repeat(15) + "NNNNNNNNNNNN",
    };
    let truncated = Read {
        bases: "ACGTACGTAG".repeat(4),
    };
    let clean = Read {
        bases: "ACGTACGTAG".repeat(12),
    };

    assert_eq!(triage.run(&ambiguous), "mask: 12 ambiguous bases");
    assert_eq!(triage.run(&truncated), "drop: 40 < 50 bases");
    assert_eq!(triage.run(&clean), "pass");
    println!("three reads, three different points where the chain stopped");
}
```

Why the rendering takes this shape: the pattern's premise — the handler is
discovered per request, not chosen at the call site — is exactly what dynamic
dispatch models, and the successor link replaces GoF's inherited `successor`
field. The end-of-chain hazard GoF warned about survives verbatim: the
`None => "pass"` arm is where unhandled requests silently land. The write-time
rule, including the test for whether a chain is justified at all, is
[chain-handlers-only-when-order-is-domain-data](../../../rust-review/references/idioms/chain-handlers-only-when-order-is-domain-data.md).

*(contested)* **Position one — a living shape for request pipelines.** Both
cited sources run the pattern in anger. Design-patterns-rust presents the clinic
chain as the straightforward way to let each department handle what it
recognizes;[^2] Williams's REPL genuinely dispatches three kinds of input —
commands, assignments, expressions — through handler stages, with new stages
insertable in front.[^3] CLI dispatchers, router middleware, and ingest
pipelines have the same topology: stages inspect the request, accept it, or push
it along, and the catch-all is just the last stage.

**Position two — mostly ceremony.** If the "chain" is constructed once at
startup and never reshaped per request or per caller, the linked list buys
nothing: sequential function calls, a `Vec` of predicates tried in order, or a
single `match` provide identical dispatch with less pointer chasing and no
silent end-of-chain. The write-time rule is deliberately narrow — build the
`Option<Box<dyn Handler>>` pipeline only when chain order and membership are
themselves domain data, not programmer structure. And Rust chains fallbacks
without objects already: `?` short-circuits on `Option`/`Result`, and `or_else`
composes alternatives. On this reading the pattern survives only at its narrow
edge, and most Rust code that wants a "handler chain" wants a function sequence.

## When it earns its keep

- Request ingest where stages accept by inspection and the accepted kind is
  runtime data: commands before assignments before expressions, as in Williams's
  REPL.[^3]
- Plugins or config assemble the pipeline: chain membership must stay open
  rather than fixed at compile time, which is precisely the generics-vs-`Box`
  trade design-patterns-rust walks through.[^2]
- Several owners each contribute a handler and no single module knows the full
  order — the decoupling GoF sold originally.[^1]

## When the language ate it

- Fixed sequence, no per-request discovery: call the steps in order, or compose
  functions; there is no request to route.
- Fallback among expressions rather than objects: `opt.or_else(...)` and `?`
  chain alternatives with no handler types at all.
- Exactly one handler chosen up front: that is Strategy — [strategy-in-rust](strategy-in-rust.md) —
  not a chain.
- Data flowing through transforms: that is what iterator adapters are; see
  [iterator-in-rust](iterator-in-rust.md).

## Related

- [chain-handlers-only-when-order-is-domain-data](../../../rust-review/references/idioms/chain-handlers-only-when-order-is-domain-data.md) — the write-time rule: build
  the linked pipeline only when the dispatch order is domain data

- [mediator-in-rust](mediator-in-rust.md) — sibling router: a hub all components report to, instead
  of a relay the request passes through

- [strategy-in-rust](strategy-in-rust.md) — pick-the-algorithm up front, no forwarding

- [iterator-in-rust](iterator-in-rust.md) — for fixed pipelines over data, Rust already ships the
  assembly line

- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — fixed-order pipelines want `?`,
  `or_else`, and plain sequencing, not a handler chain

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, multiple-potential-handlers motivation, successor-chain structure,
    unhandled-request and obscured-control-flow consequences.)

[^2]: RefactoringGuru/design-patterns-rust —
    `behavioral/chain-of-responsibility`: the
    `Reception → Doctor → Medical → Cashier` patient chain built from `Box`
    successors, and the explanation that a generics-based chain would require
    naming the whole tail type at each link, which is why links are dynamic:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/behavioral/chain-of-responsibility>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch7 —
    `ch7/correct-calculator/src/chain.rs`: the `InputHandler` trait with a
    `set_next` link, a `CommandHandler` stage for `/undo`-style commands, a
    `VariableAssignmentHandler` stage, and an `ExpressionHandler` catch-all
    stage. Repo (MIT), ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.
