<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/prefer-enum-state-machines-over-state-objects.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Render closed state machines as enums with `match`; box `dyn State` only for open sets

> TL;DR: when you own every state, states and events are enums and the machine
> is one pure `match` on `(state, event)` — no allocation per transition,
> exhaustive; `Box<dyn State>` with consuming `self: Box<Self>` transitions
> earns its keep only where the state set is open to plugins.

## Use when / avoid when

Use the enum when:

- You own every state the machine can be in, and states carry data: Design
  Patterns and Best Practices in Rust (DPBP) ch11 models a connection as
  `ConnectionState::{Disconnected, Connecting { attempt }, Connected, Error { .. }}`
  driven by a `ConnectionEvent` enum — the retry counter rides on the variant,
  match guards (conditional `if`s on match arms) cover the timeout.
- A new state or event must point at every site that has to change: the compiler
  enumerates the `match` arms, and invalid transitions become an explicit
  catch-all data value (ch11's `(current_state, _) =>` arm returning "Invalid
  transition ignored") instead of a missing impl nobody notices.
- Transitions are frequent or the machine is small: a `match` runs directly; the
  state object approach heap-allocates a new boxed state on every event.

Use `Box<dyn State>` when (the counter-position, per design-patterns-rust):

- The state set is genuinely open — plugins or other crates must be able to add
  states without touching the machine. Then "each state is represented by a
  separate type that implements a common state trait", and transitions are
  `fn play(self: Box<Self>, …) -> Box<dyn State>`: the method "is a 'one shot'",
  consuming the old boxed state and returning the new one.
- States are behavior-heavy types with their own dependencies that separate
  modules own; design-patterns-rust points readers to the Rust Book's ch17-03
  for exactly this trait-based rendering.

Avoid the boxed machine when:

- The set is closed and you pay erasure (hiding the concrete state behind
  `dyn State`) for openness no one can spend — allocation and a vtable hop (a
  runtime lookup in the trait object's method table) per transition, and the
  exhaustiveness you gave up reappears as stringly-typed dispatch: DPBP ch8's
  `StateCalculator`, after boxing its states, ends up dispatching
  `process_input` on `self.state.name().to_string()` "to avoid borrowing
  conflicts", with an `as_any` hatch (a runtime cast back to the concrete state
  type) on the trait.

## Idiomatic

```rust
// The machine is data: states and events are enums, one pure function of
// (state, event) carries the transitions, guards cover the retry budget, and
// a catch-all arm makes invalid events an explicit value — DPBP ch11's
// connection machine, reduced to std.
#[derive(Debug, PartialEq)]
enum ConnectionState {
    Disconnected,
    Connecting { attempt: u32 },
    Connected,
    Closed,
}

#[derive(Debug, PartialEq)]
enum ConnectionEvent {
    Connect,
    Established,
    Timeout,
    Disconnect,
}

fn transition(
    state: ConnectionState,
    event: &ConnectionEvent,
) -> (ConnectionState, &'static str) {
    match (state, event) {
        (ConnectionState::Disconnected, ConnectionEvent::Connect) => {
            (ConnectionState::Connecting { attempt: 1 }, "dialling")
        }
        (ConnectionState::Connecting { attempt }, ConnectionEvent::Timeout) if attempt < 3 => {
            (ConnectionState::Connecting { attempt: attempt + 1 }, "retrying")
        }
        (ConnectionState::Connecting { .. }, ConnectionEvent::Timeout) => {
            (ConnectionState::Closed, "gave up")
        }
        (ConnectionState::Connecting { .. }, ConnectionEvent::Established) => {
            (ConnectionState::Connected, "connected")
        }
        (ConnectionState::Connected, ConnectionEvent::Disconnect) => {
            (ConnectionState::Disconnected, "hung up")
        }
        (current, _) => (current, "ignored"),
    }
}

fn main() {
    let mut state = ConnectionState::Disconnected;
    for event in [
        ConnectionEvent::Connect,
        ConnectionEvent::Timeout,
        ConnectionEvent::Timeout,
        ConnectionEvent::Timeout,
    ] {
        let (next, _) = transition(state, &event);
        state = next;
    }
    assert_eq!(state, ConnectionState::Closed);

    let (state, action) = transition(ConnectionState::Disconnected, &ConnectionEvent::Connect);
    assert!(matches!(state, ConnectionState::Connecting { attempt: 1 }));
    assert_eq!(action, "dialling");
    let (state, action) = transition(state, &ConnectionEvent::Established);
    assert!(matches!(state, ConnectionState::Connected));
    assert_eq!(action, "connected");
    // An invalid transition is data, not a missing impl or a panic.
    let (state, action) = transition(state, &ConnectionEvent::Connect);
    assert!(matches!(state, ConnectionState::Connected));
    assert_eq!(action, "ignored");
    let (state, action) = transition(ConnectionState::Connected, &ConnectionEvent::Disconnect);
    assert!(matches!(state, ConnectionState::Disconnected));
    assert_eq!(action, "hung up");
    println!("states and events are data; the match is the machine");
}
```

## Non-idiomatic

```rust
// The same closed three-state machine as design-patterns-rust's music
// player, minus the TUI: every state a type, every transition a boxed swap.
// Legal, working — and paying for openness the machine can never use.
trait State {
    fn play(self: Box<Self>) -> Box<dyn State>;
    fn stop(self: Box<Self>) -> Box<dyn State>;
    fn name(&self) -> &'static str;
}

struct Stopped;
struct Playing;
struct Paused;

impl State for Stopped {
    fn play(self: Box<Self>) -> Box<dyn State> {
        // Stopped -> Playing.
        Box::new(Playing)
    }
    fn stop(self: Box<Self>) -> Box<dyn State> {
        // Change no state.
        self
    }
    fn name(&self) -> &'static str {
        "stopped"
    }
}

impl State for Playing {
    fn play(self: Box<Self>) -> Box<dyn State> {
        // Playing -> Paused.
        Box::new(Paused)
    }
    fn stop(self: Box<Self>) -> Box<dyn State> {
        // Playing -> Stopped.
        Box::new(Stopped)
    }
    fn name(&self) -> &'static str {
        "playing"
    }
}

impl State for Paused {
    fn play(self: Box<Self>) -> Box<dyn State> {
        Box::new(Playing)
    }
    fn stop(self: Box<Self>) -> Box<dyn State> {
        Box::new(Stopped)
    }
    fn name(&self) -> &'static str {
        "paused"
    }
}

fn main() {
    let mut state: Box<dyn State> = Box::new(Stopped);
    assert_eq!(state.name(), "stopped");
    state = state.play();
    assert_eq!(state.name(), "playing");
    state = state.play();
    assert_eq!(state.name(), "paused");
    state = state.play();
    assert_eq!(state.name(), "playing");
    state = state.stop();
    assert_eq!(state.name(), "stopped");
    println!("every transition heap-allocates the next state");
}
```

Worse for a set this closed: every event `Box::new`s the next state and
dispatches through a vtable; the three states are named in `main`, so the
compiler already knew everything the erasure hides. Exhaustiveness is gone —
adding a fourth state means re-auditing by hand, and event dispatch drifts out
of the type system, so a missed case is a runtime failure. The drift is visible
in DPBP ch8: with states as `Box<dyn CalculatorState>`, a state must mutate the
`StateCalculator` context while the context holds it, and `process_input` dodges
the conflict by abandoning the trait-object dispatch entirely — matching on
`state.name().to_string()` — while the trait still carries an `as_any` hatch
([avoid-downcasting-trait-objects](avoid-downcasting-trait-objects.md)). The enum version cannot rot that way: the
dispatch *is* the `match`, and DPBP's own ch11 ships it — a test there drives
`handle_connection_event(Disconnected, Connect)` to `Connecting { attempt: 1 }`
with no allocation and no dyn.

Fair to the other camp: design-patterns-rust builds the music player above on
purpose, and DPBP ch8 builds calculator *modes* as boxed states, because a trait
object accepts states the crate cannot enumerate — plugins, or modes registered
at runtime — where an enum variant would be visible to, and a recompile burden
on, every consumer. `self: Box<Self>` receivers exist exactly to make "consume
this erased state, return the next" legal
([prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) is the same open/closed call
one level up; [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) is where the
erased state gets constructed). The rule is the set, not the taste: own every
state, use the enum; strangers may add states, use the trait.

## Related

- [match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md) — the checking the enum rendering
  keeps and the boxed one discards
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — the open/closed test this
  note applies to state sets
- [simple-factory-function-returns-enum-or-dyn](simple-factory-function-returns-enum-or-dyn.md) — constructing the next state
  under the same choice
- [avoid-downcasting-trait-objects](avoid-downcasting-trait-objects.md) — the `as_any` hatch marks a boxed machine
  straining against erasure
- [encode-typestate-in-generic-parameter](encode-typestate-in-generic-parameter.md) — the third option: states that
  belong in the type, not in runtime data
- [render-strategy-as-trait-or-closure](render-strategy-as-trait-or-closure.md) — State is Strategy that replaces
  itself; same enum-versus-`dyn` trade-off
- [snapshot-state-with-serialize](snapshot-state-with-serialize.md) — an enum machine snapshots with `Clone`

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- design-patterns-rust — behavioral/state/README.md: "each state is represented
  by a separate type that implements a common state trait";
  `fn play(self: Box<Self>, player: &mut Player) -> Box<dyn State>` with the
  `self: Box<Self>` explanation ("one shot", consumes the boxed object);
  pointers to the Rust Book's ch17-03 OO state rendering
- design-patterns-rust — behavioral/state/state.rs: `StoppedState` /
  `PlayingState` / `PausedState` transitions via `Box::new`, and non-blocking
  `next`/`prev` as default methods on `impl dyn State` that "cannot be
  overridden"
- Design-Patterns-and-Best-Practices-in-Rust —
  ch8/correct-calculator/src/state.rs:
  `StateCalculator { state: Box<dyn CalculatorState>, … }`;
  `CalculatorState: Send + Sync` with a `name()` accessor and an `as_any` hatch;
  `process_input` dispatching on `self.state.name().to_string()` through helper
  functions "to avoid borrowing conflicts"
- Design-Patterns-and-Best-Practices-in-Rust —
  ch11/samsa/src/pattern_matching.rs: `ConnectionState` / `ConnectionEvent`
  enums and `handle_connection_event` matching the `(state, event)` tuple with
  guards (`attempt < 3`), state-carrying variants, an explicit catch-all arm
  that ignores invalid transitions, and unit tests driving the machine
