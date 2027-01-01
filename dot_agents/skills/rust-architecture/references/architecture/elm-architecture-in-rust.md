<!-- Vendored from the pkm vault: notes/elm-architecture-in-rust.md (vault 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note, never this copy. -->

# Elm architecture (TEA) — a state discipline, not a framework: one model, one update funnel, effects as values; the strict Rust port enforces it at a crate boundary, the loose one keeps the vocabulary and shards the model

> TL;DR: TEA's content is three rules — all UI state in one value, only `update`
> writes it, and `update` never performs effects (it returns them) — and Rust
> ports split exactly along how hard they hold those rules: Crux makes the whole
> core a side-effect-free library whose `update` returns a `Command` and whose
> `view` returns data, while tui-realm keeps Elm's vocabulary (`init`, `Msg`,
> subscriptions) with per-component mutable state and an in-place `view`, which
> is TEA in name and React in mechanics.

## The design (origin)

Evan Czaplicki devised The Elm Architecture while building Elm: applications are
a **Model**, a pure `view : Model -> Html`, and a pure-looking
`update : Msg -> Model -> (Model, Cmd Msg)` — every UI event becomes a `Msg`,
`update` is the only place state changes, and side effects leave as `Cmd`
*values* that the runtime executes, feeding results back as more `Msg`s.[^1]
Elm's FRP core got a peer-reviewed treatment (Czaplicki & Chong, PLDI 2013), but
TEA itself is the application structure the guide documents.[^1]

```text
              ┌───────────────┐
   update ◄── │     Model     │ ──► view(&Model) ──► UI
      │       └───────────────┘
      │ update(model, Msg)          │
      │  -> (state change,          user events
      │     Cmd value)              │
      ▲       ┌───────────────┐     ▼
      └────── │  Msg in       │ ◄───┘
      results │  runtime runs │
      as Msg  │  the Cmd      │
              └───────────────┘
```

## The dependency rule

Three clauses, and they are the whole design: (1) all application state lives in
exactly one `Model` value; (2) the only mutator of that value is `update`, and
the only inputs to `update` are `Msg`s; (3) `update` performs no effects — it
*describes* them as values (`Cmd`/`Command`) for a runtime to execute, and
`view` reads the model without changing it.

In Rust, clause-for-clause, this is the same enforceability situation as
[fcis-in-rust](fcis-in-rust.md): `std` is always in scope, nothing stops an `update` from
opening a socket, so a crate-internal TEA is honorary. The enforced grade is
again a crate boundary: Crux's core is compiled as a platform-agnostic library,
and its README states the rule plainly — the core "stays side-effect-free,
making it portable"; where the core is a wasm module it "must remain
side-effect-free, due to the sandboxed nature of the Wasm runtime".[^2]
Everything else is TEA-shaped code holding the rules by convention.

## The Rust Shape

The minimal rendering fits in std — and notice what it is: an enum, a function,
and a `match`, no traits and no container. The `Cmd` value is the
[command-in-rust](../../../rust-patterns/references/patterns/command-in-rust.md) pattern in its purest habitat: actions as data, executed
later, by a different component than the one that decided them.

```rust,warn
#[derive(Debug, PartialEq)]
struct Model {
    input: String,
    entries: Vec<String>,
}

#[derive(Debug, PartialEq)]
enum Msg {
    Typed(char),
    Backspace,
    Submit,
}

#[derive(Debug, PartialEq)]
enum Cmd {
    None,
    Save(String),
}

// update: the one place state changes. No I/O — effects leave as values.
fn update(model: &mut Model, msg: Msg) -> Cmd {
    match msg {
        Msg::Typed(c) => {
            model.input.push(c);
            Cmd::None
        }
        Msg::Backspace => {
            model.input.pop();
            Cmd::None
        }
        Msg::Submit if !model.input.is_empty() => {
            let entry = std::mem::take(&mut model.input);
            model.entries.push(entry.clone());
            Cmd::Save(entry)
        }
        Msg::Submit => Cmd::None,
    }
}

// view: data in, UI description out — never mutates, never touches a device.
fn view(model: &Model) -> String {
    format!("> {} [{} saved]", model.input, model.entries.len())
}

fn main() {
    let mut model = Model {
        input: String::new(),
        entries: Vec::new(),
    };
    let cmds = [Msg::Typed('a'), Msg::Typed('b'), Msg::Backspace, Msg::Submit]
        .map(|msg| update(&mut model, msg));
    assert_eq!(
        cmds,
        [Cmd::None, Cmd::None, Cmd::None, Cmd::Save("a".into())]
    );
    assert_eq!(view(&model), ">  [1 saved]");
}
```

Why Rust takes this shape: the `Msg` enum makes the event set closed and the
`update` match exhaustive — a new UI event doesn't compile until it is handled,
the same no-catch-all discipline the FCIS rejection tables use. And `view`
returning *data* (`String` here, `ViewModel` in Crux) rather than drawing is
what lets the same core run on a terminal, a phone, and a browser — the
rendering decision is pushed out of the state machine entirely
(`rust-gui-framework-tradeoffs`: TEA is the state discipline; the framework
matrix is the render plane).

## Where it shows up

- **crux** — the strict port, all three clauses enforced.
  - `crux_core/src/lib.rs:270` — `pub trait App` with exactly Elm's type
    equations modernized: `type Event`, `type Model`, `type ViewModel`,
    `type Effect`;
    `fn update(&self, event, model: &mut Model) -> Command<Self::Effect, Self::Event>`;
    `fn view(&self, model: &Model) -> Self::ViewModel`.[^2]
  - `crux_core/src/capabilities/render.rs:59` —
    `pub fn render() -> Command<Effect, Event>`: even "redraw the UI" is an
    effect the core *requests* as a value; `update` never draws.[^2]
  - `crux_core/src/core/mod.rs:30,180` — `Core<A>` runs the loop: events
    dequeued one at a time, `update` called per event, returned `Command`s
    spawned as effects — a single sequential writer over the model, with the
    effects living outside it.[^2]
  - README: "Crux has managed side-effects. It strictly separates pure
    computational tasks" from effectful ones "and executed by the Shell",
    "Following the Elm architecture".[^2]
- **tui-realm** — the loose port: Elm's nouns, React's verbs ("Realm stands for
  React and Elm" is the project's own explanation).[^3]
  - `crates/tuirealm/src/core/component.rs:30` — the `Component` trait:
    `view(&mut self, frame, area)` draws **in place** and its doc says "Render
    can also mutate the component state if this is required" — clause 3 (pure
    view) is simply waived for a terminal renderer.[^3]
  - `crates/tuirealm/src/core/component.rs:76` —
    `AppComponent::on(&Event) -> Option<Msg>` keeps clause 2's spirit: input
    events become messages; `crates/tuirealm/src/core/application.rs:48,96` —
    `init` starts the event listener, and `tick()` polls it, forwards to the
    active component and to subscriptions, and hands the app a `Vec<Msg>` to
    fold in its own update routine.[^3]
  - `crates/tuirealm/src/core/view.rs:44` — the `View` is a `HashMap` of mounted
    components, each owning its own state: the Model is **sharded across the
    component tree**, so clause 1 (one model) is what the framework drops.[^3]

## When NOT to use it

- **High-frequency data rendering.** Re-deriving a `ViewModel` from one model
  for every keystroke is fine; doing it for 60 Hz, thousands of plotted objects
  is the wrong cost model — that is a render-plane problem
  (`rust-gui-framework-tradeoffs` audits egui/iced/Slint on exactly this axis,
  and ranks egui first for data-visualization clients).
- **UI as client of a daemon.** When the authoritative state lives in a session
  core, a client-side single Model is a *cache*, and TEA's rule "all state in
  one value" quietly re-states where truth lives in the wrong process
  (`session-core-rust-architecture`, [core-plus-thin-clients-in-rust](core-plus-thin-clients-in-rust.md)).
- **The program is effects.** CLIs and batch pipelines get `Cmd` plumbing around
  work that wants to happen now; plain FCIS or iterator composition is the
  lighter answer ([fcis-in-rust](fcis-in-rust.md), [pipeline-composition-in-rust](../../../rust-patterns/references/patterns/pipeline-composition-in-rust.md)).
- **Very large single-model apps.** One `Msg` enum and one `update` funnel is
  also a magnet for god-enum growth; Elm's own community answer (nested modules)
  reintroduces the structure TEA avoided. The closed-enum exhaust helps until
  the enum is 200 variants.
- **Fine-grained async.** Every awaited call becomes a request `Cmd` plus a
  response `Msg` pair — two types and a match arm where an `.await` was one
  line; Crux's `Command` combinators buy testability and cancellation for that
  verbosity, and it is a real trade, not a free win.[^2]

## Neighbors

- vs. **FCIS**: TEA is FCIS turned into an application architecture — `update`
  is the functional core, `Cmd`/`Command` is effects-as-data, the runtime is the
  shell; [fcis-in-rust](fcis-in-rust.md) names this loop as where ad-hoc FCIS goes when it
  generalizes. This note adds the two rules FCIS lacks: single model,
  view-as-function.
- vs. **actors**: the TEA loop is a single writer over UI state, but
  subcomponents have no addresses and send no peer messages — everything funnels
  through one `update`. If components need names, mailboxes, and lifecycles,
  that is [actor-single-writer-in-rust](actor-single-writer-in-rust.md).
- vs. **MVC/MVP**: TEA picks a side MVC leaves open — the *application* owns the
  model and the view is a function, not a widget that holds state; tui-realm
  shows the gradient is real (component-owned state, TEA nouns).
- combines-with **core + thin clients**: Crux's core-as-portable-library is the
  same topology decision from the GUI side.

## Related

- `rust-gui-framework-tradeoffs` — TEA is the state discipline; that note is
  the render-plane decision
- [fcis-in-rust](fcis-in-rust.md) — `update`/`Cmd` is the decide/do split with fixed points
- [command-in-rust](../../../rust-patterns/references/patterns/command-in-rust.md) — `Cmd`/`Command` is the Command pattern as effect values
- [actor-single-writer-in-rust](actor-single-writer-in-rust.md) — the sibling single-writer discipline, with
  addresses
- [software-architecture-moc](../architecture-moc.md) — consult table entry for GUI apps

## References

[^1]: Evan Czaplicki, *The Elm Architecture*, the Elm guide:
    <https://guide.elm-lang.org/architecture/>; academic anchor: Czaplicki &
    Chong, *Asynchronous Functional Reactive Programming for GUIs*, PLDI 2013.

[^2]: redbadger, *crux* (Apache-2.0) — `crux_core/src/lib.rs:270` (`App` trait),
    `crux_core/src/capabilities/render.rs:59`,
    `crux_core/src/core/mod.rs:30,180`, README §Managed side-effects at commit
    `158a3a6`, cited and opened: <https://github.com/redbadger/crux>.

[^3]: veeso, *tui-realm* (MIT) — `crates/tuirealm/src/core/component.rs:30,76`,
    `crates/tuirealm/src/core/application.rs:48,96`,
    `crates/tuirealm/src/core/view.rs:44`, README ("Realm stands for React and
    Elm") at commit `c840d1a`, cited and opened:
    <https://github.com/veeso/tui-realm>.
