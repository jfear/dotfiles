<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/builder-setters-consume-self.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Write builder setters to consume `self`; keep `&mut self` for non-consuming builders

> TL;DR: when `build(self)` takes the accumulated data with it, setters should
> be `fn with_x(self) -> Self` — rust-best-practices' default — so values move
> through the chain; choose `&mut self` setters only when the terminal method
> (the final `build`) borrows, `Command`-style.

## Use when / avoid when

Consume `self` when:

- The terminal method needs ownership of what the setters supply — `build(self)`
  moves the accumulated `String`s and buffers into the `T`. rust-best-practices
  makes consuming `self` "the default ownership model" because it "encourages a
  simple flow of data, with values being neatly moved from one place to
  another", and one-liner chains work since ownership threads through each call.
- You ship the builder in a public API and want one product per builder: a
  consumed receiver turns builder reuse into a compile error instead of a
  convention.
- You are choosing between receivers right now and the terminal's receiver is
  undecided — write `build(self)`, and the consuming setters follow.

Use `&mut self` instead when:

- The terminal only borrows: api-guidelines' "Non-consuming builders
  (preferred)" applies when construction does not consume the configuration —
  `Command::spawn` takes `&self`, so every setter can take and return
  `&mut Self`, and one-liners *and* conditional statement-style configuration
  both work.
- Callers must reuse the configured value as a template for several products —
  then a re-callable terminal is the point; consuming setters would forbid the
  reuse.
- The builder lives in hot, local code where binding it once and mutating in
  steps is simply the shortest spelling.

## Idiomatic

```rust
#[derive(Debug, PartialEq)]
struct Query {
    table: String,
    limit: usize,
}

#[derive(Default)]
struct QueryBuilder {
    table: String,
    limit: usize,
}

impl Query {
    fn builder() -> QueryBuilder {
        QueryBuilder::default()
    }
}

impl QueryBuilder {
    // Consuming setters written with struct-update syntax, the shape
    // idiomatic-rust-book ch05's fluent-builder uses.
    fn table(self, table: String) -> Self {
        Self { table, ..self }
    }

    fn limit(self, limit: usize) -> Self {
        Self { limit, ..self }
    }

    fn build(self) -> Query {
        Query {
            table: self.table,
            limit: self.limit,
        }
    }
}

fn main() {
    let query = Query::builder()
        .table(String::from("users"))
        .limit(50)
        .build();
    assert_eq!(
        query,
        Query {
            table: String::from("users"),
            limit: 50,
        }
    );
}
```

## Non-idiomatic

```rust
#[derive(Debug, PartialEq)]
struct Query {
    table: String,
    limit: usize,
}

#[derive(Default)]
struct QueryBuilder {
    table: String,
    limit: usize,
}

impl Query {
    fn builder() -> QueryBuilder {
        QueryBuilder::default()
    }
}

impl QueryBuilder {
    fn table(&mut self, table: &str) -> &mut Self {
        self.table = table.into();
        self
    }

    fn limit(&mut self, limit: usize) -> &mut Self {
        self.limit = limit;
        self
    }

    // A borrowing terminal: nothing moves out, so the builder lives on.
    fn build(&self) -> Query {
        Query {
            table: self.table.clone(),
            limit: self.limit,
        }
    }
}

fn main() {
    let mut builder = Query::builder();
    builder.table("users");
    builder.limit(50);
    let first = builder.build();
    // The builder survived build, so it can mint a second product.
    builder.limit(10);
    let second = builder.build();
    assert_eq!(first.limit, 50);
    assert_eq!(second.limit, 10);
}
```

Both spellings compile; the mismatch is with what `build` needs. Here it
borrows, so it pays twice: `build(&self)` cannot move the `String`, so it clones
— rust-best-practices grants that "the optimiser may remove some unnecessary
cloning" but says "this should not be relied upon" — and the builder outlives
its own product, so `builder.limit(10); builder.build()` mints a second query; a
`.build` callable repeatedly, the guide says, "feels more like a *factory* than
a *builder*". The genuinely broken combination is mixing styles: `&mut self`
setters under a consuming `build(self)` kill the one-liner chain outright (the
temporary cannot be moved out of its borrow — rustc reports E0507), which is why
api-guidelines agrees that "all builder methods for a consuming builder should
take and return an owned `self`".

The other camp, fairly stated: api-guidelines titles its non-consuming variant
"(preferred)" — the preference is conditional on the terminal borrowing, and its
exemplar earns it: `Command::spawn` needs only a shared borrow of the
configuration, so `&mut self` setters give both the one-liner
(`Command::new("/bin/cat").arg("file.txt").spawn()`) and the conditional block
(`let mut cmd = ...; if size_sorted { cmd.arg("-S"); }`). Idiomatic-rust-book's
sibling crate ch05/builder codes exactly that receiver —
`with_make(&mut self, ..)` steps, then `build(self)` — on the same `Bicycle` the
fluent crate later chains. And the cost of the consuming default is not hidden
by either guide: conditional configuration with owned setters must reassign at
every step (`task = task.named("my_task_2")`, in api-guidelines' example) where
the borrowing shape just mutates. So pick receivers bottom-up from the terminal
method, not top-down by style; design-patterns-rust stands outside the whole
receiver fight by calling any fluent chain "not a Builder" — the terminology
dispute lives in [use-builder-for-complex-construction](use-builder-for-complex-construction.md).

## Related

- [use-builder-for-complex-construction](use-builder-for-complex-construction.md) — whether to have a builder at all;
  the GoF-versus-fluent debate this rule belongs to
- [hide-builder-constructor-behind-type-builder](hide-builder-constructor-behind-type-builder.md) — where this builder's entry
  point should live (`Query::builder()`)
- [model-optional-arguments-with-builders-or-options](model-optional-arguments-with-builders-or-options.md) — setters exist to
  collect optional arguments; that note argues which mechanism to prefer
- [show-mutation-in-self-receiver](show-mutation-in-self-receiver.md) — the same signature-honesty principle: the
  receiver spells out what happens to the receiver
- [pass-read-write-by-value](pass-read-write-by-value.md) — the same ownership question at I/O boundaries:
  move what you consume
- [let-callers-own-allocations](let-callers-own-allocations.md) — consuming setters move the caller's
  `String`s all the way into the product, no clones

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://github.com/canonical/rust-best-practices> ,
<https://github.com/rust-lang/api-guidelines>

- idiomatic-rust-book — ch05/fluent-builder/src/main.rs: setters
  `fn with_x(self, ..) -> Self` implemented via struct-update, chained in
  `main`; ch05/builder/src/main.rs (counter-shape): the same `Bicycle` builder
  with `&mut self` setters and a consuming `build(self)`, called in statement
  style
- rust-best-practices — src/function-discipline.md, "Builder ownership": two
  forms by receiver type; consuming `self` "should be the default ownership
  model"; `&mut self` eases conditional use but requires binding or cloning at
  `.build()`, cloning elision "should not be relied upon", and a
  reference-taking `.build` "feels more like a *factory* than a *builder*"
- api-guidelines — src/type-safety.md, C-BUILDER (counter-position):
  non-consuming builders "(preferred)" when the terminal borrows
  (`Command::spawn(&self)`); for consuming builders, owned-`self` setters, with
  the conceded cost that complex configuration "requires re-assigning the
  builder at each step"
