<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/snapshot-state-with-serialize.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Take Mementos by deriving `Clone`/`Serialize`, not by hand-rolling a memento type

> TL;DR: a snapshot is just another value of the same type — `#[derive(Clone)]`
> plus a `Vec<T>` caretaker (the snapshot holder) for in-process history,
> serde's `Serialize`/`Deserialize` when snapshots must persist; the Gang of
> Four (GoF) sidecar "backup" type duplicates fields by hand and drifts.

## Use when / avoid when

Use when:

- You need "snapshots of an object's state and restoring it in future" over a
  plain data value: the derive gives a whole-state copy, the caretaker is a
  plain `Vec<T>` you `push`/`pop` — no second type, no conversion.
- Snapshots must outlive the process or cross a boundary: derive
  `Serialize`/`Deserialize` and store the encoded form — design-patterns-rust's
  serde rendering keeps the history as `Vec<String>` of JSON, with `save` as
  `serde_json::to_string(self)` and `restore` as `serde_json::from_str`.
- The state graph owns resources (open files, sockets): decide what cloning
  *means* for them before snapshotting — the derive copies data, not handles.

Avoid when:

- Whole-state copies are too expensive for the cadence (huge structures,
  snapshot per keystroke): undo via command inverses
  ([render-command-objects-for-deferred-undo](render-command-objects-for-deferred-undo.md)) or diffs costs less, at the
  price of writing the inverse.
- The snapshot type is published in a library and only some consumers serialize:
  gate the serde impls behind the `serde` feature
  ([gate-serde-impls-behind-feature](gate-serde-impls-behind-feature.md)).
- You are about to hand-write a backup struct mirroring the real one: that is
  this note's anti-pattern, whatever the GoF class diagram implies.

## Idiomatic

```rust,run
#[derive(Clone, Debug, PartialEq, Eq)]
struct Editor {
    text: String,
    version: u32,
}

fn main() {
    let mut editor = Editor {
        text: String::from("draft"),
        version: 1,
    };
    // The caretaker is a plain Vec of the type itself; no memento type exists.
    let mut history: Vec<Editor> = Vec::new();

    history.push(editor.clone());
    editor.text = String::from("revised");
    editor.version += 1;

    history.push(editor.clone());
    editor.text = String::from("final");
    editor.version += 1;

    let snapshot = history.pop().unwrap();
    editor = snapshot;
    assert_eq!(
        editor,
        Editor {
            text: String::from("revised"),
            version: 2,
        }
    );
    assert_eq!(history.pop().unwrap().text, "draft");
    println!("restored twice through Vec<Editor>, one derive line");
}
```

The derive is the entire pattern machinery for in-process undo: adding a field
to `Editor` adds it to every snapshot automatically, because the snapshot *is*
an `Editor`. When history must survive a restart, swap the element type, not the
shape: `#[derive(Serialize, Deserialize)]` on the originator (the object being
snapshotted) turns each snapshot into bytes — the book's `serde.rs` is precisely
this program with `Vec<String>` in place of `Vec<Editor>`. Its README states the
ordering of the two options outright: "saving and restoring objects can be done
via `serde` framework". A library exposing such a snapshot type gates the
serialization impls so non-serializing builds do not pay
([gate-serde-impls-behind-feature](gate-serde-impls-behind-feature.md), [keep-serde-types-local](keep-serde-types-local.md)).

## Non-idiomatic

```rust
#[derive(Debug, PartialEq, Eq)]
struct Editor {
    text: String,
    version: u32,
}

// The GoF memento transliterated: a parallel struct mirroring the originator,
// with hand-written conversion in both directions.
#[derive(Debug, PartialEq, Eq)]
struct EditorBackup {
    text: String,
    version: String,
}

impl Editor {
    fn save(&self) -> EditorBackup {
        EditorBackup {
            text: self.text.clone(),
            version: self.version.to_string(),
        }
    }
}

impl EditorBackup {
    fn restore(&self) -> Editor {
        Editor {
            text: self.text.clone(),
            version: self.version.parse().unwrap(),
        }
    }
}

fn main() {
    let mut editor = Editor {
        text: String::from("draft"),
        version: 1,
    };
    let backup = editor.save();
    editor.text = String::from("final");
    assert_eq!(
        backup.restore(),
        Editor {
            text: String::from("draft"),
            version: 1,
        }
    );
    println!("two types, two hand-written conversions, one derive's work");
}
```

Worse: every new `Editor` field must be added in three places — the backup
struct, `save`, `restore` — and forgetting one is a silent state-loss bug in the
one operation whose whole job is not losing state. The hand-rolled version even
invented a round-trip the derive does not need: `version` goes `u32` → `String`
→ `u32`, with a `parse().unwrap()` that exists only because the copy changed the
type. Encoders are what serialize derives are for; within a process `Clone` is
free of both problems. If snapshots are separate *types* on purpose — a
restricted view for an outer caretaker, GoF's "interface only the spawner may
see" — say so in the type's doc comment; as a transcription of the pattern
sketch it is pure tax.

## Related

- [derive-common-traits-on-data-types](derive-common-traits-on-data-types.md) — `Clone` for data types is the habit;
  this note spends it on history
- [gate-serde-impls-behind-feature](gate-serde-impls-behind-feature.md) — the published-library form of the
  `Serialize` variant
- [keep-serde-types-local](keep-serde-types-local.md) — which types may carry serde derives at all
- [render-command-objects-for-deferred-undo](render-command-objects-for-deferred-undo.md) — undo the cheap operations
  instead of snapshotting the whole state
- [avoid-clone-to-satisfy-borrow-checker](avoid-clone-to-satisfy-borrow-checker.md) — the counter-habit: clone as a
  reflex is bad, clone *as the snapshot* is the point

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust>

- design-patterns-rust — behavioral/memento/README.md: Memento as snapshots of
  an object's state restored in future, and the chapter's own steer that "saving
  and restoring objects can be done via `serde` framework, see an example
  below", with the derive recipe
  `#[derive(Serialize, Deserialize)] struct Originator { state: u32 }`.
- design-patterns-rust — behavioral/memento/serde.rs: the caretaker as
  `Vec<String>` of JSON; `save` is `serde_json::to_string(self)`, `restore` is
  `serde_json::from_str(json)`, history replayed by `pop`.
