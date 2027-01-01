<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/state-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# State in Rust — a finite-state machine is data: enum plus `match` for closed state sets, `Box<dyn State>` only for open ones, typestate when transitions must not compile *(contested)*

> TL;DR: the pattern's conditional-soup problem is real, but Rust's answer is
> usually the machine rendered as an enum — states as variants, events as
> `match` arms, exhaustiveness for free; trait-object states stay alive where
> the state set is genuinely open, and typestate (state carried in the type)
> beats both when invalid transitions should be rejected before runtime.

## The pattern (OOP origin)

### Intent

Allow an object to alter its behavior when its internal state changes, so it
appears to change its class.[^1]

### Motivation

Behavior conditioned on a lifecycle stage — the music player's playing/paused/
stopped — rots into `if`/`switch` chains repeated in every method. Extract each
state into a class implementing a common `State` interface; the context
delegates, and transitions swap the state object.[^1]

### Structure

```text
   +-----------+  delegate   +--------------------+
   |  Context  |------------>|       State        |  abstract
   |           |             |  + handle(event)   |
   | - state   |<>+----------|                    |
   +-----------+  | swap     +--------------------+
                  |             ^     ^     ^
                  |    +--------+     |     +---------+
                  |    |               |               |
            +----------+-----+ +------+-------+ +-----+----------+
            | ConcreteStateA | |ConcreteStateB| | ConcreteStateC |
            | handle: act,   | | act, return  | | ...            |
            | return next    | | next state   | |                |
            +----------------+ +--------------+ +----------------+
```

### Consequences

State-specific behavior is localized, transitions are explicit, and new states
slot in without touching conditionals. Costs: one object per state even for
stateless states, and the context's state is now a runtime pointer — invalid
states remain representable.[^1]

## The Rust rendering

Rust has three renderings on a spectrum of how much of the machine the type
system checks, and the local sources cover the dynamic end of it.
Design-patterns-rust's music player is the pattern straight from the
finite-state-machine (FSM) playbook: a `State` trait whose event methods consume
`self: Box<Self>` and return the `Box<dyn State>` that follows, so a transition
moves the token and the old state cannot be used again; state-neutral buttons
(`next`, `prev`) get default implementations on the `impl dyn State` block
(methods callable on any `dyn State`). The chapter points at the Rust Book's
object-oriented walkthrough as the canonical detailed treatment.[^2] Williams
runs the same shape for calculator modes — the context holds
`Box<dyn CalculatorState>` with Standard/Scientific/Programmer
implementations.[^3]

The middle rendering — and the everyday Rust answer — replaces the trait with an
enum: the state set is data, each event is a `match`, and the compiler checks
that every (state, event) pair is covered.

```rust,warn
#[derive(Debug, PartialEq)]
enum LibraryPrep {
    Received,
    Fragmented { mean_bp: u32 },
    SizeSelected { cutoff_bp: u32 },
    Normalized { concentration_nm: f64 },
}

struct Workflow {
    state: LibraryPrep,
}

// Events as methods; per-state behavior as `match` arms. The whole machine
// is readable in one screen, and every transition is exhaustive-checked.
impl Workflow {
    fn new() -> Self {
        Self {
            state: LibraryPrep::Received,
        }
    }

    fn fragment(&mut self, mean_bp: u32) -> Result<(), String> {
        match self.state {
            LibraryPrep::Received => {
                self.state = LibraryPrep::Fragmented { mean_bp };
                Ok(())
            }
            ref other => Err(format!("cannot fragment in {other:?}")),
        }
    }

    fn select_size(&mut self, cutoff_bp: u32) -> Result<(), String> {
        match self.state {
            LibraryPrep::Fragmented { .. } => {
                self.state = LibraryPrep::SizeSelected { cutoff_bp };
                Ok(())
            }
            ref other => Err(format!("cannot size-select in {other:?}")),
        }
    }

    fn normalize(&mut self, concentration_nm: f64) -> Result<(), String> {
        match self.state {
            LibraryPrep::SizeSelected { .. } => {
                self.state = LibraryPrep::Normalized { concentration_nm };
                Ok(())
            }
            ref other => Err(format!("cannot normalize in {other:?}")),
        }
    }

    fn state(&self) -> &LibraryPrep {
        &self.state
    }
}

fn main() {
    let mut prep = Workflow::new();

    // An out-of-order protocol call is a runtime error, not UB: the illegal
    // transition is a match arm like any other.
    assert!(prep.normalize(12.0).is_err());
    assert_eq!(prep.state(), &LibraryPrep::Received);

    prep.fragment(400).expect("first step");
    prep.select_size(500).expect("second step");
    prep.normalize(12.0).expect("final step");

    assert_eq!(prep.state(), &LibraryPrep::Normalized { concentration_nm: 12.0 });
    println!("states are values: printable, comparable, serializable");
}
```

Why the rendering takes this shape: the pattern exists because OOP states had to
be objects to get polymorphism; Rust gets dispatch on a *closed* choice from
`match` on an enum — zero-sized or payload-carrying variants, no allocation, no
vtable (the runtime dispatch table), and the entire transition table visible to
both the exhaustiveness checker and anyone reading the file. `Box<dyn State>`
buys only one thing enum cannot: states added without recompiling the machine.
If what you want is *this call sequence does not compile*, neither rendering
applies — state moves into a generic parameter, which is typestate:
[encode-typestate-in-generic-parameter](../../../rust-review/references/idioms/encode-typestate-in-generic-parameter.md). The write-time rule, enum first and
`dyn State` for open sets, is [prefer-enum-state-machines-over-state-objects](../../../rust-review/references/idioms/prefer-enum-state-machines-over-state-objects.md).

*(contested)* **Position one — trait-object states are the pattern, and it is
alive.** The FSM reading takes State seriously as polymorphism: each state is a
type with its own behavior, transitions are return values, and `self: Box<Self>`
consumption makes the hand-off linear. Both local sources build it this way —
the music player with its button defaults[^2] and the calculator's swappable
modes[^3] — and the Rust Book gives the object-oriented rendering its own
chapter as the demonstration of how OO patterns map into trait objects.[^4] When
third-party code can add states, this is not a port's laziness; the enum variant
set is frozen and the trait set is not.

**Position two — the enum *is* the Rust rendering, and it is better.** A closed
state machine is a choice among known alternatives, which is what enums are;
`match` supplies the dispatch trait objects pay a vtable for, exhaustiveness
catches new states at compile time where dyn silently falls through, and enum
states are values — `Debug`, comparable, and serializable, so a machine can be
checkpointed or sent over the wire (see [memento-in-rust](memento-in-rust.md)). On this reading,
the Book's chapter teaches the pattern precisely so readers can see the
trade-off, and the community verdict — the write-time rule
[prefer-enum-state-machines-over-state-objects](../../../rust-review/references/idioms/prefer-enum-state-machines-over-state-objects.md) — is enum first: trait-object
states only when the set is open. And where the goal is preventing invalid
transitions at all, both lose to typestate, which moves the state from a runtime
value to a compile-time parameter.

## When it earns its keep

- Open state sets: plugins or downstream crates add states without touching the
  machine — the one thing an enum variant list refuses.[^2]
- States as fat, heterogeneous behavior hubs rather than tags, where one `match`
  per event would sprawl anyway.[^3]
- Behavior conditioned on lifecycle *is* the domain — parsers, protocol
  handlers, workflow engines — so the machine deserves a name regardless of
  which rendering it gets.[^1]

## When the language ate it

- Closed state set (which is most of them): enum + `match` — smaller, faster,
  checkable; the trait-object scaffold adds nothing to prove.[^1]
- Invalid sequences must be impossible, not handled: typestate via a
  `PhantomData` state parameter (a zero-sized marker encoding the state type) —
  [encode-typestate-in-generic-parameter](../../../rust-review/references/idioms/encode-typestate-in-generic-parameter.md).
- Stateless "shared state instances" the Gang of Four (GoF) hinted at: Rust
  states with no data are ZSTs (zero-sized types); if you need the object style,
  you instantiate nothing.
- One-off stage checks in a linear flow (`if phase == X`): a plain ordering of
  function calls with owned tokens — move the value to the next step's signature
  — eats the machine wholesale.

## Related

- [prefer-enum-state-machines-over-state-objects](../../../rust-review/references/idioms/prefer-enum-state-machines-over-state-objects.md) — the write-time rule: enum +
  `match` for owned state sets, `dyn State` for open ones

- [encode-typestate-in-generic-parameter](../../../rust-review/references/idioms/encode-typestate-in-generic-parameter.md) — the compile-time rendering:
  invalid calls stop existing

- [memento-in-rust](memento-in-rust.md) — checkpointing a machine: enum states are snapshots for
  free

- [strategy-in-rust](strategy-in-rust.md) — same closed-vs-open dispatch decision, applied to
  algorithms instead of lifecycle

- [chain-of-responsibility-in-rust](chain-of-responsibility-in-rust.md) — events without a machine: pass them
  along instead

- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — what the language ate is the
  per-state class, not the machine

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, conditional-soup motivation, State/ConcreteState structure and
    per-state-object cost.)

[^2]: RefactoringGuru/design-patterns-rust — `behavioral/state`: the music
    player FSM where each state is a type implementing a `State` trait whose
    `play`/`stop` consume `self: Box<Self>` and return the next
    `Box<dyn State>`, with `next`/`prev` defaults that cannot be overridden, and
    the pointer to the Rust Book's detailed walkthrough:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/behavioral/state>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch8 —
    `ch8/correct-calculator/src/state.rs`: the context holding
    `Box<dyn CalculatorState>` with Standard, Scientific, and Programmer mode
    implementations. Repo (MIT), ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^4]: The Rust Programming Language — "Implementing an Object-Oriented Design
    Pattern", the chapter-17 walkthrough of a post workflow built as trait
    states and the discussion of the OO-style trade-offs:
    <https://doc.rust-lang.org/book/ch17-03-oo-design-patterns.html>.
