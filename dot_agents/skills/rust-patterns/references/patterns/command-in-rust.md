<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/command-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Command in Rust — alive for undo, queues, and replay: the action is a value that takes its context as `execute`'s argument, never a stored reference

> TL;DR: turning a request into an object is exactly what Rust closures,
> structs, and enums already are — the pattern earns its keep when actions must
> be stored, reordered, logged, or undone, and the one hard Rust rule is that
> the command borrows its receiver per call instead of holding a reference to
> it.

## The pattern (OOP origin)

### Intent

Encapsulate a request as an object, so clients can be parameterized with
different requests, and requests can be queued, executed, and logged for
reversal.[^1]

### Motivation

A button press, a menu item, a macro step: each is an action a client would like
to *defer* — issue now, run later, possibly reverse. Writing the action as an
object with an `execute()` operation separates *what should happen* from *when
and by whom it happens*, and the objects in a history list give undo for
free.[^1]

### Structure

```text
   +----------+  issue, store,   +--------------------+
   |  Client  |----------------->|      Invoker       |  history: [Command]
   +----------+  undo            |  execute(cmd)      |
                                 |  undo()            |
                                 +--------------------+
                                          | calls execute() on
                                          v
                                 +--------------------+
                                 |      Command       |  abstract
                                 |  + execute()       |
                                 +--------------------+
                                    ^ implements
                        +-----------+-----------+
                        |  ConcreteCommand      |  stores state to
                        |  - receiver           |  undo itself
                        +-----------+-----------+
                                    | delegates to
                                    v
                              +--------------------+
                              |      Receiver      |  has the work
                              +--------------------+
```

### Consequences

Actions become data: composable into macros, queueable, loggable, undoable. The
cost is a class per operation for even tiny actions, and commands that reach
into receivers create tangled object graphs — an issue Rust makes acute rather
than implicit.[^1]

## The Rust rendering

With first-class functions, the no-undo half of the pattern is simply a value:
`Box<dyn FnMut()>` is a command, and a `Vec` of them is a queue or a macro. The
pattern as *named machinery* starts where closures stop: undo needs the action
to remember what it changed, which pushes it from a bare closure to a struct or
enum with state.

The one design constraint Rust imposes: a command must not hold a permanent
reference to the application context — the borrow checker will not let a stored
command mutably borrow the world it lives in. Design-patterns-rust's rule is to
pass the context top-down as a parameter of `execute`, e.g. an
`execute(&mut self, app: &mut Cursive) -> bool` taking the UI handle from the
invoker at call time.[^2] Williams's calculator does exactly this: a `Command`
trait with `execute(&mut self, calculator: &mut Calculator)`, `undo`, and
`description`; `EvaluateCommand` stashes the `previous_result` it overwrote so
`undo` can restore it, and the invoker keeps a plain `Vec` history.[^3] The
Community book's migration example shows the same with a `Migration` trait
(`execute`/`rollback`) collected into a `Vec<Box<dyn Migration>>` run forward on
apply and backward on rollback.[^4]

An undoable edit log for a sample sheet, the same bones: the invoker owns the
history, commands move into it on `apply`, and the sheet is borrowed per call.

```rust,warn
use std::collections::HashMap;

struct SampleSheet {
    depths: HashMap<String, u32>,
}

// A command remembers what it overwrote, and borrows the sheet per call.
trait Command {
    fn apply(
        self: Box<Self>,
        sheet: &mut SampleSheet,
        history: &mut UndoLog,
    ) -> Result<(), String>;
    fn undo(&mut self, sheet: &mut SampleSheet);
}

// The invoker: owns the history, borrows the sheet per call.
struct UndoLog {
    done: Vec<Box<dyn Command>>,
}

impl UndoLog {
    fn new() -> Self {
        Self { done: Vec::new() }
    }

    fn undo_all(&mut self, sheet: &mut SampleSheet) {
        for cmd in self.done.iter_mut().rev() {
            cmd.undo(sheet);
        }
        self.done.clear();
    }
}

struct SetDepth {
    sample: String,
    depth: u32,
    previous: Option<u32>,
}

impl Command for SetDepth {
    fn apply(
        mut self: Box<Self>,
        sheet: &mut SampleSheet,
        history: &mut UndoLog,
    ) -> Result<(), String> {
        self.previous = sheet.depths.insert(self.sample.clone(), self.depth);
        history.done.push(self);
        Ok(())
    }

    fn undo(&mut self, sheet: &mut SampleSheet) {
        match self.previous {
            Some(depth) => {
                sheet.depths.insert(self.sample.clone(), depth);
            }
            None => {
                sheet.depths.remove(&self.sample);
            }
        }
    }
}

struct RenameSample {
    from: String,
    to: String,
}

impl Command for RenameSample {
    fn apply(
        self: Box<Self>,
        sheet: &mut SampleSheet,
        history: &mut UndoLog,
    ) -> Result<(), String> {
        let depth = sheet
            .depths
            .remove(&self.from)
            .ok_or_else(|| format!("no such sample: {}", self.from))?;
        sheet.depths.insert(self.to.clone(), depth);
        history.done.push(self);
        Ok(())
    }

    fn undo(&mut self, sheet: &mut SampleSheet) {
        if let Some(depth) = sheet.depths.remove(&self.to) {
            sheet.depths.insert(self.from.clone(), depth);
        }
    }
}

fn main() {
    let mut sheet = SampleSheet {
        depths: HashMap::from([
            ("control".to_string(), 30),
            ("tumor".to_string(), 55),
        ]),
    };
    let mut log = UndoLog::new();

    Box::new(SetDepth {
        sample: "tumor".to_string(),
        depth: 80,
        previous: None,
    })
    .apply(&mut sheet, &mut log)
    .expect("set applies");

    Box::new(RenameSample {
        from: "control".to_string(),
        to: "control-DMSO".to_string(),
    })
    .apply(&mut sheet, &mut log)
    .expect("rename applies");

    assert_eq!(sheet.depths.get("tumor"), Some(&80));
    assert!(sheet.depths.contains_key("control-DMSO"));

    log.undo_all(&mut sheet);

    assert_eq!(sheet.depths.get("tumor"), Some(&55));
    assert_eq!(sheet.depths.get("control"), Some(&30));
    println!("commands moved into the invoker; the log reverses them cleanly");
}
```

Why the rendering takes this shape: an undoable command must *own* the delta it
needs for reversal (`previous`, the rename pair) — that is state, so the closure
`FnMut` is not enough; and since commands live in a history *inside or beside*
the receiver, the receiver cannot also live inside the command. The
context-as-argument discipline is what keeps the object graph acyclic. For a
closed, small set of actions, an `enum` of commands with a `match` beats trait
objects entirely — same pattern, no `Box`. The write-time rule is
[render-command-objects-for-deferred-undo](../../../rust-review/references/idioms/render-command-objects-for-deferred-undo.md).

## When it earns its keep

- Undo/redo stacks for editors and sheet-like tools: history of commands,
  reverse replay, each command holding its own inverse data.[^3]
- Job queues and deferred work: commands are `'static` values that can cross
  threads, be serialized to a work log, and run by a worker loop.
- Event-sourced or crash-recoverable systems: log the commands, replay to
  rebuild state — the Community book's motivation for the migration log.[^4]
- Transactional scripts of multi-step mutations with rollback: `execute`
  forward, `rollback` backward, as in the migration example.[^4]

## When the language ate it

- No undo, no queue, no log: there is nothing to store, so store nothing — pass
  a closure (`impl FnMut()`) and call it.
- A small closed set of actions: an `enum` command with `match` in the invoker
  gives exhaustiveness checking the Gang of Four's (GoF) class hierarchy cannot;
  trait objects only win when the command set is open.
- The Receiver class as a separate role: in Rust the "receiver" is just the
  `&mut` parameter of `execute`; the class-per-request scaffold GoF needed
  because methods were not values is gone.[^1]

## Related

- [render-command-objects-for-deferred-undo](../../../rust-review/references/idioms/render-command-objects-for-deferred-undo.md) — the write-time rule: value
  commands taking context in `execute`, enum-vs-boxed choice
- [memento-in-rust](memento-in-rust.md) — the other undo strategy: snapshot state instead of
  reversing actions
- [strategy-in-rust](strategy-in-rust.md) — same trait-or-closure decision, applied to pluggable
  behavior rather than deferred actions
- [chain-of-responsibility-in-rust](chain-of-responsibility-in-rust.md) — requests as *objects being routed*
  rather than stored
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — closures eat half the pattern

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, deferred-request motivation, invoker/command/receiver structure,
    class-per-operation cost.)

[^2]: RefactoringGuru/design-patterns-rust — `behavioral/command`: the text
    editor whose button commands are pushed onto a history for undo, and the
    Rust-specific rule that a command must not hold a permanent reference to the
    global context — it receives the app handle as an `execute` parameter from
    top to bottom:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/behavioral/command>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch7 —
    `ch7/correct-calculator/src/command.rs`: the `Command` trait
    (`execute(&mut self, calculator)`, `undo`, `description`), commands stashing
    prior state (`previous_result`) for reversal, and the `Vec` history the
    invoker replays. Repo (MIT), ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^4]: rust-unofficial. *Patterns* (Community Patterns Idea Book) — *Command*:
    database-migration trait with `execute`/`rollback`, a
    `Vec<Box<dyn Migration>>` executed in order and rolled back in reverse,
    motivated by logs and crash recovery:
    <https://github.com/rust-unofficial/patterns/blob/main/src/patterns/behavioural/command.md>
    — attributed paraphrase (MPL-2.0).
