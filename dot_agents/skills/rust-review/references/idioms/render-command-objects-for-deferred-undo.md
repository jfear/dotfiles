<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/render-command-objects-for-deferred-undo.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Encapsulate deferred, undoable actions as command objects taking context in `execute`

> TL;DR: for queues, logs, and undo, make each action a value —
> `Vec<Box<dyn Command>>` for stateful commands, closures for bare functions —
> and pass the app context into `execute` instead of storing it in the command.

## Use when / avoid when

Use when:

- Actions arrive before they may run — transactions, migrations, macro
  recordings, button handlers: the patterns book's motivation is commands
  "executed or invoked in some order later at different time", stored so
  "reapply the changes later if the system crashes".
- You need undo/redo: push each successful command onto a history vector, pop
  and invert in reverse (design-patterns-rust's history array; Design Patterns
  and Best Practices in Rust (DPBP) ch7 adds an `undo_stack` for redo and
  captures `previous_*` state at `execute` time).
- The commands are bare functions with no captures: skip the trait and store
  `fn`/closures — the patterns book's function-pointer approach "does not
  exploit dynamic dispatch" (the runtime method choice through a trait object);
  a command that grows its own state (a `backup` field for undo) graduates to a
  trait object.

Avoid when:

- The action runs immediately and once — call the function; command objects pay
  off only when you defer, reorder, log, or invert the invocation itself.
- The command wants a permanent handle on the app: design-patterns-rust's rule
  is explicit — a command "should NOT hold a permanent reference to global
  context", which must be passed "from top to down as a mutable parameter" of
  `execute` ([prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md)).

## Idiomatic

```rust
// The context is an argument, never a field (design-patterns-rust): the
// queued command stays a plain value with no live borrow of the app.
trait Command {
    fn execute(&mut self, app: &mut App) -> bool;
    fn undo(&mut self, app: &mut App);
}

struct App {
    text: String,
    history: Vec<Box<dyn Command>>,
}

struct CutCommand {
    backup: String,
}

impl Command for CutCommand {
    fn execute(&mut self, app: &mut App) -> bool {
        self.backup = std::mem::take(&mut app.text);
        true
    }
    fn undo(&mut self, app: &mut App) {
        app.text.clone_from(&self.backup);
    }
}

struct AppendCommand {
    previous: String,
    suffix: String,
}

impl Command for AppendCommand {
    fn execute(&mut self, app: &mut App) -> bool {
        self.previous = app.text.clone();
        app.text.push_str(&self.suffix);
        true
    }
    fn undo(&mut self, app: &mut App) {
        app.text.clone_from(&self.previous);
    }
}

fn execute(app: &mut App, mut command: Box<dyn Command>) {
    if command.execute(app) {
        app.history.push(command);
    }
}

fn undo_last(app: &mut App) {
    if let Some(mut command) = app.history.pop() {
        command.undo(app);
    }
}

fn main() {
    let mut app = App {
        text: "hello".to_string(),
        history: Vec::new(),
    };
    execute(
        &mut app,
        Box::new(AppendCommand {
            previous: String::new(),
            suffix: " world".to_string(),
        }),
    );
    assert_eq!(app.text, "hello world");
    execute(&mut app, Box::new(CutCommand { backup: String::new() }));
    assert_eq!(app.text, "");
    undo_last(&mut app);
    assert_eq!(app.text, "hello world");
    undo_last(&mut app);
    assert_eq!(app.text, "hello");

    // Trivial deferred actions need no trait: a queue of closures is the same
    // pattern without the dispatch machinery (patterns, fn-ptr approach).
    let queue: Vec<Box<dyn FnMut() -> String>> = vec![
        Box::new(|| "first".to_string()),
        Box::new(|| "second".to_string()),
    ];
    let log: Vec<String> = queue.into_iter().map(|mut action| action()).collect();
    assert_eq!(log.join("+"), "first+second");
    println!("deferred and undoable: actions as values");
}
```

## Non-idiomatic

```rust
use std::cell::RefCell;
use std::rc::Rc;

struct App {
    text: String,
}

trait Command {
    fn execute(&mut self);
    fn undo(&mut self);
}

// GoF's command holds its receiver. Transliterated, every queued value keeps
// a permanent handle on the app.
struct AppendCommand {
    app: Rc<RefCell<App>>,
    suffix: String,
    previous: String,
}

impl Command for AppendCommand {
    fn execute(&mut self) {
        self.previous = self.app.borrow().text.clone();
        self.app.borrow_mut().text.push_str(&self.suffix);
    }
    fn undo(&mut self) {
        self.app.borrow_mut().text.clone_from(&self.previous);
    }
}

fn main() {
    let app = Rc::new(RefCell::new(App {
        text: "hello".to_string(),
    }));
    let mut history: Vec<Box<dyn Command>> = Vec::new();
    history.push(Box::new(AppendCommand {
        app: Rc::clone(&app),
        suffix: "!".to_string(),
        previous: String::new(),
    }));
    assert_eq!(Rc::strong_count(&app), 2);
    for command in &mut history {
        command.execute();
    }
    assert_eq!(app.borrow().text, "hello!");
    if let Some(mut command) = history.pop() {
        command.undo();
    }
    assert_eq!(app.borrow().text, "hello");
}
```

Worse: it works — and it is exactly the shape design-patterns-rust tells you not
to write. Every queued command keeps an `Rc<RefCell<App>>` handle (the
`strong_count` assert counts it), which turns compile-time borrow checking into
runtime borrow-flag checks inside every method: a UI callback that holds a
borrow while running history meets `borrow_mut` and panics. `Rc`/`RefCell` are
also `!Send`, so a command queue can no longer move to a worker thread. And the
cycle is one refactor away: undo history belongs to the app, and once `App` owns
the history vector, app → commands → app is a reference cycle needing `Weak`,
the non-owning handle ([break-rc-cycles-with-weak](break-rc-cycles-with-weak.md)). The idiomatic block
passes `&mut App` into `execute`/`undo` per call — same information, checked at
compile time. DPBP ch7 is the same context-as-argument shape scaled up:
`Command::execute(&mut self, calculator: &mut Calculator)` with
`CommandProcessor` keeping `history` and an `undo_stack` for redo.

## Related

- [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md) — context-as-argument is that rule
  applied to queued actions
- [break-rc-cycles-with-weak](break-rc-cycles-with-weak.md) — what receiver-holding commands need once the
  history lives in the app
- [use-dyn-for-heterogeneous-collections](use-dyn-for-heterogeneous-collections.md) — the mixed command queue is the
  erased collection
- [accept-callbacks-as-generic-fn-traits](accept-callbacks-as-generic-fn-traits.md) — the closure-queue alternative for
  bare actions
- [render-strategy-as-trait-or-closure](render-strategy-as-trait-or-closure.md) — Strategy swaps algorithms; Command
  defers and inverts invocations
- [render-observer-as-closure-or-trait-bus](render-observer-as-closure-or-trait-bus.md) — the event source that feeds a
  command queue
- [snapshot-state-with-serialize](snapshot-state-with-serialize.md) — coarse undo: snapshot state instead of
  inverting each command

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- patterns — src/patterns/behavioural/command.md: `Schema` holding
  `Vec<Box<dyn Migration>>` with rollback in reverse order; the function-pointer
  and `Fn`-trait-object variants; the discussion's split — fn pointers when
  commands are small functions, trait objects when a command is "a whole struct
  with a bunch of functions and variables"
- design-patterns-rust — behavioral/command/README.md: "a command instance
  should NOT hold a permanent reference to global context", passed "from top to
  down as a mutable parameter"
  (`fn execute(&mut self, app: &mut cursive::Cursive) -> bool`); commands pushed
  "into a history array in order to be undone later"
- Design-Patterns-and-Best-Practices-in-Rust —
  ch7/correct-calculator/src/command.rs: `Command::execute/undo` against the
  passed-in `Calculator`, `previous_*` fields captured at execute time,
  `CommandProcessor` with `history`, `undo_stack`, and `description()` listings
