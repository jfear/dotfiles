<!-- Vendored from the pkm vault: notes/facade-in-rust.md (vault 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note, never this copy. -->

# Facade in Rust — mostly eaten by the language: modules and crates are the facade; a facade object stays only when the orchestration has state

> TL;DR: the Gang of Four (GoF) needed an object because classes were the only
> unit of encapsulation; Rust has visibility, modules, and crates, so the
> simplified front over a subsystem is just a module exposing one entry point —
> the facade *type* survives exactly where orchestration carries state.

## The pattern (OOP origin)

### Intent

Provide a simplified, deliberately limited interface to a complex subsystem of
classes, a library, or a framework.[^1]

### Motivation

A client that must sequence account verification, security codes, wallet
updates, notifications, and ledger entries re-implements that choreography — and
re-breaks it — everywhere. The facade is a single front object whose methods
perform the whole dance against the subsystem, so clients depend on the front,
not on the parts.[^1] [^2]

### Structure

```text
  +----------+          +-----------------+
  | Clients  |------->  |     Facade      |  simplified API,
  +----------+          |  + operation()  |  deliberately limited
                        +-----------------+
                          |    |     |    delegates freely
              +-----------+    |     +------------+
              v                v                  v
        +-----------+   +-----------+      +-----------+
        | Subsystem |   | Subsystem |      | Subsystem |  classes the
        |     A     |   |     B     |      |     C     |  client never sees
        +-----------+   +-----------+      +-----------+
```

### Consequences

Clients decouple from subsystem complexity, and the subsystem can be reorganized
without touching callers. The costs: the facade is a choke point that can sprawl
into a god object (one class that does everything), and it *limits* — clients
needing the full power of the subsystem reach around it. GoF also note the
layered alternative (each subsystem getting its own facade).[^1]

## The Rust rendering

Williams's calculator keeps the object form: `CalculatorFacade` owns the
tokenizer, parser, variables, scientific operations, history, and config, and
its single `evaluate(&str)` method runs the whole pipeline — that is exactly
GoF's shape, and its rationale is the state: variables and history live between
calls.[^3] Design-patterns-rust's wallet facade is the same object story: one
`add_money_to_wallet` method driving account, security code, wallet,
notification, and ledger subsystems.[^2]

But when the orchestration is stateless, Rust's encapsulation units make the
object redundant: modules hide subsystems by visibility, and the facade is
whatever the module chooses to re-export. Williams names this directly in
chapter 6 — "Modules and crates as facades" is the section where the pattern
lands in Rust.[^3] A crate's public surface *is* its facade: private modules are
unreachable, and one `pub fn` (or a curated `prelude`) is the simplified front.

```rust,warn
// Internal subsystems: each complex, none intended for callers.
mod parsing {
    /// Decode a Phred+33 quality line into score values.
    pub fn phred_line(line: &str) -> Option<Vec<u8>> {
        if line.bytes().all(|b| (b'!'..=b'~').contains(&b)) {
            Some(line.as_bytes().iter().map(|&b| b - b'!').collect())
        } else {
            None
        }
    }
}

mod metrics {
    pub fn mean(values: &[u8]) -> f64 {
        values.iter().map(|&v| f64::from(v)).sum::<f64>() / values.len() as f64
    }

    pub fn below(values: &[u8], cutoff: u8) -> usize {
        values.iter().filter(|&&v| v < cutoff).count()
    }
}

mod reporting {
    pub fn verdict_line(sample: &str, mean: f64, low_bases: usize) -> String {
        format!("{sample}: mean {mean:.1}, {low_bases} low bases")
    }
}

// The facade: one entry point orchestrating the three subsystems.
// Its existence hides their order, types, and names from callers.
pub fn qc_verdict(sample: &str, phred_line: &str) -> Option<String> {
    let qualities = parsing::phred_line(phred_line)?;
    let mean = metrics::mean(&qualities);
    let low = metrics::below(&qualities, 20);
    Some(reporting::verdict_line(sample, mean, low))
}

fn main() {
    let verdict = qc_verdict("rna-001", "IIII4+").expect("valid phred line");
    assert_eq!(verdict, "rna-001: mean 31.5, 2 low bases");
    println!("{verdict}");
}
```

Why the rendering takes this shape: in OOP the only way to hide classes was
another class in front; Rust's `mod` + visibility is encapsulation *without* a
type, so the pattern's mechanism migrates from the class diagram to the module
tree. The write-time cousin — curating what a crate re-exports so users import
one path — is [expose-prelude-module](../../../rust-review/references/idioms/expose-prelude-module.md).

## When it earns its keep

- Orchestration carries state across calls — variables, history, an open
  session: then a facade *object* is right, as in Williams's `CalculatorFacade`
  holding parser, variables, and history behind one `evaluate`.[^3]
- The subsystem is a third-party tangle (an SDK of cooperating types): wrap it
  in your own type whose few methods do the sequencing, so the SDK stays
  swappable — the wallet facade generalized.[^2]
- You want a deliberately *limited* interface for safety or pedagogy: a facade
  module exposing three curated functions beats users discovering forty.

## When the language ate it

The facade as a *thing you write alongside the code* is largely gone, because
the language ships the boundary already: a module with private children and one
`pub` entry point enforces the simplification — GoF's "limited interface" was a
convention, `mod` makes it a compiler rule.[^3] The residual object is either
stateful orchestration (above) or a translation layer, at which point you
usually want an adapter ([adapter-in-rust](adapter-in-rust.md)) or a gate ([proxy-in-rust](proxy-in-rust.md))
rather than a facade. The pure-module form:

```rust
// The whole facade is a module: subsystems private, one entry point
// exposed. Privacy, not politeness, is what keeps callers off the parts.
mod archive {
    mod download {
        pub fn bytes(sample: &str) -> Vec<u8> {
            format!("raw::{sample}").into_bytes()
        }
    }

    mod unwrap {
        pub fn body(data: &[u8]) -> String {
            String::from_utf8_lossy(data)
                .trim_start_matches("raw::")
                .to_string()
        }
    }

    pub fn fetch_text(sample: &str) -> String {
        unwrap::body(&download::bytes(sample))
    }
}

fn main() {
    // Callers import one symbol; download/unwrap do not exist for them.
    assert_eq!(archive::fetch_text("rna-001"), "rna-001");
    println!("modules and crates are facades: the boundary is enforced");
}
```

## Related

- [expose-prelude-module](../../../rust-review/references/idioms/expose-prelude-module.md) — the crate-level facade: re-export the curated
  surface, keep module paths out of the contract
- [adapter-in-rust](adapter-in-rust.md) — front that *translates* an interface instead of
  simplifying one
- [proxy-in-rust](proxy-in-rust.md) — front that *gates* the same interface instead of
  simplifying it
- [flyweight-in-rust](flyweight-in-rust.md) — an interning cache that is deliberately hidden behind
  exactly such a facade-like API[^4]
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — visibility is the language feature
  that ate this pattern's object form

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, choreography motivation, choke-point and layering consequences.)

[^2]: RefactoringGuru/design-patterns-rust — `structural/facade`:
    `WalletFacade::add_money_to_wallet` interacting with account, security code,
    wallet, notification, and ledger behind a single method:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/structural/facade>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch6 —
    `ch6/correct-calculator/src/facade.rs`: `CalculatorFacade` owning parser,
    variables, scientific ops, history, and config behind one `evaluate`; the
    chapter's "modules and crates as facades" section (chapter number from the
    edition's table of contents, recorded in `rust-design-patterns-ledger`).
    Repo (MIT), ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^4]: RefactoringGuru/design-patterns-rust — `structural/flyweight`: the
    interning cache sits behind a stable, facade-shaped public API — same
    directory, read for the facade relation:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/structural/flyweight>
    — ideas paraphrased only (CC BY-NC-ND 4.0).
