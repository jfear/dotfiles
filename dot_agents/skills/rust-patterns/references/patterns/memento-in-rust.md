<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/memento-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Memento in Rust — the snapshot is a value: `Clone` eats the object form and serde eats persistence; the class-shaped Memento survives only where the restorable past must stay opaque *(contested)*

> TL;DR: the Gang of Four (GoF) built Memento because state lived behind methods
> and copying it meant violating encapsulation; in Rust a state struct *is* a
> value, so the snapshot is one `#[derive(Clone)]` away and durable checkpoints
> are serde's job — what genuinely survives is the narrow-interface discipline:
> a token the caretaker — the history keeper — can store but cannot read or
> edit.

## The pattern (OOP origin)

### Intent

Without violating encapsulation, capture and externalize an object's internal
state so it can be restored later.[^1]

### Motivation

Undo and checkpoints need old states kept outside the object (the originator).
But naive `getState()/setState()` exposes the entire representation to whoever
holds the snapshot. Memento splits the interface in two: a *wide* one only the
originator sees, and a *narrow* one the caretaker — the history keeper — gets,
opaque except as a storage token.[^1]

### Structure

```text
   +-----------+  create   +--------------------+   store    +------------+
   | Originator|---------->|      Memento       |<---------->| Caretaker  |
   |           |           | - state (private)  |            | history:   |
   | + restore |<--------->| wide: originator   |            | [Memento]  |
   +-----------+           | only               |            +------------+
                           | narrow: caretaker  |
                           +--------------------+
```

### Consequences

Encapsulation survives snapshotting, and caretakers stay ignorant of state
structure. Costs: keeping full snapshots is resource-heavy, and the wide/narrow
interface split is machinery outside the type system in OOP — conventions and
protected access, not guarantees.[^1]

## The Rust rendering

Rust dissolves the premise. Fields are data, values copy, and a module can hide
internals without any pattern: the snapshot of a struct is `Clone`, the
named-snapshot store is a `HashMap<String, Memento>`, and Williams does
precisely this — a `CalculatorMemento` that is just `#[derive(Clone)]` over the
variables, history, and mode, held by a `CalculatorStateManager` caretaker that
saves, lists, and restores snapshots by name.[^3] Durable snapshots — the half
the object form was never going to give you — belong to serialization:
design-patterns-rust's Memento chapter pairs its conceptual
originator/memento/caretaker example with the verdict that a common way to do
the whole job is deriving `Serialize`/`Deserialize` and writing the object out
as JSON or any other format.[^2]

What *does* survive translation is GoF's narrow interface, and Rust renders it
sharper than OOP could: privacy is per-module, so a snapshot type with private
fields, defined alongside its originator's module, gives a token outsiders can
store and hand back but never inspect — a compile-time guarantee rather than a
convention.

A variant curator whose snapshot type lives in its module, and a caretaker that
can only store it:

```rust,warn
mod editor {
    #[derive(Clone)]
    struct TrimmingConfig {
        min_depth: u32,
    }

    pub struct VariantCurator {
        config: TrimmingConfig,
    }

    // The memento: storable, returnable, and opaque — its fields are visible
    // inside `mod editor` (wide interface) and nowhere else (narrow one).
    pub struct Snapshot {
        config: TrimmingConfig,
    }

    impl VariantCurator {
        pub fn new(min_depth: u32) -> Self {
            Self {
                config: TrimmingConfig { min_depth },
            }
        }

        pub fn set_min_depth(&mut self, depth: u32) {
            self.config.min_depth = depth;
        }

        pub fn checkpoint(&self) -> Snapshot {
            Snapshot {
                config: self.config.clone(),
            }
        }

        pub fn restore(&mut self, snapshot: &Snapshot) {
            self.config = snapshot.config.clone();
        }

        pub fn min_depth(&self) -> u32 {
            self.config.min_depth
        }
    }
}

// The caretaker: lives outside the module, so the snapshot is a pure token.
struct History {
    saved: Vec<editor::Snapshot>,
}

fn main() {
    let mut curator = editor::VariantCurator::new(20);
    let mut history = History { saved: Vec::new() };

    history.saved.push(curator.checkpoint());
    curator.set_min_depth(60);
    assert_eq!(curator.min_depth(), 60);

    // Undo by popping the token and handing it back — history never reads it.
    let token = history.saved.pop().expect("one checkpoint");
    curator.restore(&token);

    assert_eq!(curator.min_depth(), 20);
    println!("the caretaker stored what it could not read");
}
```

Why the rendering takes this shape: `Snapshot`'s fields have no `pub`, and
privacy in Rust is lexical — the originator module reads them, the caretaker
gets a compile error trying. GoF's wide/narrow pair, which OOP enforced with
friend declarations (C++'s access exception) and team discipline, becomes an
ordinary file boundary. And when opacity is *not* needed, the whole ceremony is
one derive. The write-time rule — snapshot with `Clone`/`Serialize` unless the
fence is the requirement — is [snapshot-state-with-serialize](../../../rust-review/references/idioms/snapshot-state-with-serialize.md).

*(contested)* **Position one — Memento survives as persistence and as a fence.**
A snapshot that must outlive the process is not a `Clone`: it is serialized
bytes with a schema, versioned, stored, and read back later —
design-patterns-rust presents the serde rendering for exactly this, and it is
real infrastructure, not ceremony.[^2] And handing *other people's* code
(plugins, frameworks, an undo stack in a library API) a token it can store but
not inspect is a genuine requirement — the opaque-module-token rendering above
is Memento with its original motivation intact.[^1]

**Position two — the language ate it.** GoF's problem was that state was locked
behind methods, so externalizing it threatened encapsulation; Rust inverts that
premise — a state struct is a value, `#[derive(Clone)]` is the snapshot, and
`serde` (or SQLite, or any format) is persistence. On this reading there is
nothing left to *call* Memento: `Clone` for in-memory undo, serialization for
durable checkpoints, and module privacy — a default, not a pattern — when the
past must stay sealed. The write-time rule counts a hand-rolled memento type as
a smell precisely because the one-line answer is so close.
[snapshot-state-with-serialize](../../../rust-review/references/idioms/snapshot-state-with-serialize.md)

## When it earns its keep

- Named, restorable checkpoints of a whole session — Williams's save/list/
  restore manager — where the snapshot set is itself product surface.[^3]
- Snapshots crossing process or time boundaries: versioned serialized state; in
  Rust that means serde-style derives, per design-patterns-rust's own second
  example.[^2]
- A fence: library or plugin code may store and return the past but must not
  read or edit it — the opaque-token rendering above, GoF's narrow interface
  made compile-time.[^1]

## When the language ate it

- In-memory undo for any value type: `#[derive(Clone)]` and a `Vec` — no roles,
  no split interfaces.
- Persistence: serialization frameworks own it; a "memento" that is really a
  stored JSON value is not running the pattern, it is running serde.[^2]
- Whole-state safety: `#[non_exhaustive]` (closed construction and matching for
  other crates) and private fields fence representations by default; GoF needed
  a whole pattern for what Rust gives you by omission.
- Undo of *single edits*: inverse commands are cheaper than whole snapshots —
  see [command-in-rust](command-in-rust.md).

## Related

- [snapshot-state-with-serialize](../../../rust-review/references/idioms/snapshot-state-with-serialize.md) — the write-time rule: `Clone`/`Serialize`
  by default, hand-rolled memento types only for the fence
- [command-in-rust](command-in-rust.md) — the other undo strategy: reversible deltas instead of
  snapshots
- [prototype-in-rust](prototype-in-rust.md) — the same `Clone` machinery, aimed at making new copies
  rather than parking old ones
- [flyweight-in-rust](flyweight-in-rust.md) — `Rc` sharing is what makes snapshot-heavy designs
  cheap enough to consider
- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — derive and privacy eat most of
  this one

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, undo/checkpoint motivation, wide/narrow interface split, resource
    cost.)

[^2]: RefactoringGuru/design-patterns-rust — `behavioral/memento`: the
    conceptual originator/memento/caretaker example, the note that saving and
    restoring can be done via the serde framework, and the `serde.rs` example
    deriving `Serialize`/`Deserialize` to convert state to formats such as JSON:
    <https://github.com/RefactoringGuru/design-patterns-rust/tree/main/behavioral/memento>
    — ideas paraphrased only (CC BY-NC-ND 4.0).

[^3]: Williams. *Design Patterns and Best Practices in Rust*, ch8 —
    `ch8/correct-calculator/src/memento.rs`: `CalculatorMemento` as a `Clone`
    bundle of variables/history/mode, and the `CalculatorStateManager` caretaker
    saving, listing, restoring, and deleting snapshots by name. Repo (MIT),
    ideas adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.
