<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/name-lifetimes-from-references.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Name lifetimes after the reference's role (`'db`, `'ctx`), not `'a`

> TL;DR: a lifetime name is documentation the compiler ignores — name it for
> what the reference points at (`'db`, `'cursor`), keep one name for the same
> borrowed data, and treat the compiler's suggested `'a` as nearly always bad.

## Use when / avoid when

Use when:

- Writing any struct or signature that carries a borrow: name the lifetime after
  the reference it represents — `'db` for rows borrowed from a database buffer,
  `'cursor`/`'tree` for the two sources a query match spans — so the signature
  says where the data comes from.
- The same borrowed data flows through several items: reuse the same lifetime
  name across them, "link[ing] together different parts of an API in the mind of
  a user".

Avoid when:

- You are about to keep `'a` because the compiler suggested it — it suggests
  that name precisely because it "lacks wider context information", and the
  source rules `'a` "nearly always a bad one".
- The name describes the type or counts occurrences: `Value<'value>` names the
  type instead of the reference, and numbers (`'a1`) are banned outright.
- A single letter is genuinely the well-understood abbreviation for a
  heavily-used structure (`Value<'h>` over a heap): that is the source's own
  sanctioned exception, not the `'a` the compiler guessed.

## Idiomatic

```rust
struct Catalog<'db> {
    rows: Vec<&'db str>,
}

impl<'db> Catalog<'db> {
    fn new(rows: Vec<&'db str>) -> Self {
        Self { rows }
    }

    fn first(&self) -> Option<&'db str> {
        self.rows.first().copied()
    }
}

fn main() {
    let database = String::from("alpha beta");
    let rows: Vec<&str> = database.split_whitespace().collect();
    let catalog = Catalog::new(rows);
    assert_eq!(catalog.first(), Some("alpha"));
    println!("catalog rows still borrow the {database:?} buffer");
}
```

Reading `Catalog<'db>` answers the only question that matters — every row is a
borrow into one database-shaped buffer — without opening a single method body.
`first(&self) -> Option<&'db str>` further shows the payoff of the name: the
returned row is tied to the buffer, not to `&self`, and `'db` is what proves it.
Same type, same rules as the counter-example below; the entire difference is
what the name tells the next reader.

## Non-idiomatic

```rust
struct Catalog<'a> {
    rows: Vec<&'a str>,
}

impl<'a> Catalog<'a> {
    fn new(rows: Vec<&'a str>) -> Self {
        Self { rows }
    }

    fn first(&self) -> Option<&'a str> {
        self.rows.first().copied()
    }
}

struct Report<'report> {
    title: &'report str,
}

fn main() {
    let database = String::from("alpha beta");
    let rows: Vec<&str> = database.split_whitespace().collect();
    let catalog = Catalog::new(rows);
    let report = Report { title: "alpha" };
    assert_eq!(catalog.first(), Some(report.title));
    println!("{} rows, first title {:?}", catalog.rows.len(), report.title);
}
```

Compiles, and tells the reader nothing. `'a` is a placeholder: when a signature
grows to `fn tag(catalog: &Catalog<'a>, label: &'a str)` you must redo lifetime
inference to learn that label and rows share a buffer — with role names the
sharing is literally spelled out. `'report` makes the opposite mistake, naming
the *type* rather than the reference (the source's mirror counter-example is
`Value<'value>`); it also breaks the concision rule, since names should be a
single letter, a short word, or a well-understood acronym. Both names survive
the compiler because lifetime names are pure reader-facing information — which
is exactly why the source spends a section on them.

## Related

- [no-self-referential-structs](no-self-referential-structs.md) — the borrow-into-your-own-struct signature is
  exactly where a role-named lifetime makes the design smell visible
- [store-values-borrow-at-use-site](store-values-borrow-at-use-site.md) — store owned and borrow at the use site
  and the lifetime you had to name disappears entirely
- [name-overflow-behavior-explicitly](name-overflow-behavior-explicitly.md) — same instinct from the same community:
  where the compiler enforces nothing, the name must carry the information

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/naming-discipline.md, "Lifetime parameter
  naming": names "derived from the reference they represent, not from the type
  they are passed to"; single letter, short word, or extremely well understood
  acronym; no numbers; `'a` "nearly always a bad one" because the compiler
  "lacks wider context information"; single letters acceptable for very many
  times used structures (`Value<'h>` over a heap); matching lifetime names tie
  the same data across an API; Do `ASTQueryMatch<'cursor, 'tree>` and
  `Value<'h>`, Avoid `ASTQueryMatch<'a, 'b>` and `Value<'value>`
