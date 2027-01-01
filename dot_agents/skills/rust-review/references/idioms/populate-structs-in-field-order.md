<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/populate-structs-in-field-order.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Populate struct fields in declaration order, shorthand where possible

> TL;DR: compute values in `let` bindings first, then fill the literal as
> `Entry { id, key, value, pretty_modified }` — fields in declaration order,
> same-name shorthand, no inline computations.

## Use when / avoid when

Use when:

- Building a struct literal whose field values come from several fetches or
  calls, so the literal would otherwise mix shorthand with method-call
  expressions.
- A field is filled from a differently-named local, forfeiting the shorthand —
  rename the binding to the field name, or read the messier-concepts signal
  below.
- Field construction has dependencies (shared state mutated mid-literal) — the
  rule's own remedy is `let` declarations per field plus shorthand.

Avoid when:

- The literal is one or two trivial values (`Point { x: 0, y: 1 }`); hoisting to
  `let` adds ceremony, not clarity.
- Every field is already a uniform one-line expression — the discipline the
  source demands is consistency ("all fields … computed or none"); this note
  targets the mixed style.

## Idiomatic

```rust,run
#[derive(Debug)]
struct Entry {
    id: u64,
    key: String,
    value: String,
    pretty_modified: String,
}

struct Index;

impl Index {
    fn id_of(&self, key: &str) -> u64 {
        key.len() as u64
    }

    fn get(&self, key: &str) -> String {
        format!("value-of-{key}")
    }

    fn modified_at(&self, key: &str) -> String {
        format!("2026-12-29T{:02}:00:00", key.len())
    }
}

fn entry_for(index: &Index, key: &str) -> Entry {
    let key = key.to_string();
    let id = index.id_of(&key);
    let value = index.get(&key);
    let pretty_modified = index.modified_at(&key).replace('T', " ");
    Entry {
        id,
        key,
        value,
        pretty_modified,
    }
}

fn main() {
    let index = Index;
    let entry = entry_for(&index, "alpha");
    assert_eq!(entry.id, 5);
    assert_eq!(entry.key, "alpha");
    assert_eq!(entry.value, "value-of-alpha");
    assert_eq!(entry.pretty_modified, "2026-12-29 05:00:00");
    println!("{entry:?}");
}
```

Each `let` is one field, computed independently, in the order the fields are
declared; the literal itself is pure shorthand. The source's argument: the
same-name form "uses the least characters" and "implies that the concepts being
handled are very compatible and that there is a clear flow of data" — the reader
maps line *n* of the `let` run to line *n* of the literal without reordering
anything in their head.

## Non-idiomatic

```rust
#[derive(Debug)]
struct Entry {
    id: u64,
    key: String,
    value: String,
    pretty_modified: String,
}

struct Index;

impl Index {
    fn id_of(&self, key: &str) -> u64 {
        key.len() as u64
    }

    fn get(&self, key: &str) -> String {
        format!("value-of-{key}")
    }

    fn modified_at(&self, key: &str) -> String {
        format!("2026-12-29T{:02}:00:00", key.len())
    }
}

fn entry_for(index: &Index, key: &str) -> Entry {
    let value_stored_at_key = index.get(key);
    Entry {
        pretty_modified: index.modified_at(key).replace('T', " "),
        id: index.id_of(key),
        value: value_stored_at_key,
        key: key.to_string(),
    }
}

fn main() {
    let index = Index;
    let entry = entry_for(&index, "alpha");
    assert_eq!(entry.id, 5);
    println!("{entry:?}");
}
```

Worse, though it compiles identically: fields arrive out of declaration order,
so the reader plays name-matching against the struct definition ("alphabet
soup"); `pretty_modified`'s inline call chain draws the eye while the plain
fields hide beside it — the "sore thumb" the source names — and
`value_stored_at_key` forfeits the shorthand, making the reader confirm that
this renamed local really is the `value` concept. When name-tuning can't make
binding and field agree, the source reads that as messy concepts signalling a
refactor.

## Related

- [construct-empty-vec-with-new](construct-empty-vec-with-new.md) — same chapter's construction discipline: the
  construction site should state its intent without decoration
- [shadowing-discipline](shadowing-discipline.md) — the `let key = key.to_string();` here is exactly
  the conversion-shadowing that discipline permits

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/code-discipline.md §Struct population: the
  three field-population forms and why same-name shorthand is cleanest; "all
  fields of a struct should be computed or none should be"; "The order in which
  fields are populated must be the same as the type declaration"; independence
  of field lines and the `let`-declaration remedy for dependencies; the `Entry`
  do/don't pair this note mirrors
