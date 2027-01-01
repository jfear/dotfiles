<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/model-trait-outputs-as-associated-types.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Model trait outputs as associated types; use a generic trait parameter only for multiple inputs

> TL;DR: if each implementor has exactly one output, declare `type Output;` and
> let the impl choose it — parameterizing the trait over the output
> (`trait Query<Output>`) buys no flexibility, only bounds that must name it.

## Use when / avoid when

Use an associated type when:

- Every implementor produces exactly one output type — the `Iterator::Item`
  shape — and call sites should not have to say which.
- Generic code wants "whatever the implementor chose": the bound stays
  `P: Query` and the output appears as `P::Output`, without threading a second
  type parameter through every function.
- You want the single-impl guarantee: with `trait T { type O; }` only one
  `impl T for S` is possible, so an implementor cannot grow a second,
  conflicting output.

Use a generic trait parameter when:

- One type really implements the trait for multiple inputs — `From<u8>` and
  `From<u16>` for the same type — inputs are the parameter a trait can be
  attached by more than once.
- Users or blanket impls should supply the input: `impl<T> Query<T> for Sled`
  forwards a family of implementations, which an output can never do.
- The trait needs both — many accepted inputs, one resulting output per input:
  `trait Query<I> { type O; }`, subject to the coherence rule — impls of a trait
  must not overlap — so outputs must be uniquely determined by the inputs.

Avoid parameterizing over the output when:

- The motivation is "let each impl return anything" — coherence already forces
  an output to be a function of `(Self, inputs)`, so the parameter adds columns
  to the relation without adding freedom (the failure shown below).

## Idiomatic

```rust
// Each store decides its output type once, inside its impl.
trait Query {
    type Output;
    fn search(&self, needle: &str) -> Self::Output;
}

struct Postgres;
struct Sled;

impl Query for Postgres {
    type Output = String;
    fn search(&self, needle: &str) -> String {
        format!("rows matching {needle}")
    }
}

impl Query for Sled {
    type Output = Vec<u8>;
    fn search(&self, needle: &str) -> Vec<u8> {
        needle.as_bytes().to_vec()
    }
}

// Generic code bounds on the trait alone and names the output as `P::Output`.
fn log_hits<P: Query>(store: &P)
where
    P::Output: std::fmt::Debug,
{
    println!("hits: {:?}", store.search("cat"));
}

fn main() {
    let from_sql: String = Postgres.search("cat");
    let from_store: Vec<u8> = Sled.search("cat");
    assert_eq!(from_sql, "rows matching cat");
    assert_eq!(from_store, "cat".as_bytes());
    log_hits(&Postgres);
    log_hits(&Sled);
}
```

## Non-idiomatic

```rust
// The output became an input column: `Query` is now a relation between types
// instead of a mapping from implementor to its output.
trait Query<Output> {
    fn search(&self, needle: &str) -> Output;
}

struct Postgres;
struct Sled;

impl Query<String> for Postgres {
    fn search(&self, needle: &str) -> String {
        format!("rows matching {needle}")
    }
}

impl Query<Vec<u8>> for Sled {
    fn search(&self, needle: &str) -> Vec<u8> {
        needle.as_bytes().to_vec()
    }
}

// Every generic user must now thread the output as an extra type parameter.
fn log_hits<P, O>(store: &P) -> O
where
    P: Query<O>,
{
    store.search("cat")
}

fn main() {
    let from_sql: String = log_hits(&Postgres);
    let from_store: Vec<u8> = log_hits(&Sled);
    assert_eq!(from_sql, "rows matching cat");
    assert_eq!(from_store, "cat".as_bytes());
    // The trait also no longer guarantees one output per type: a later
    // `impl Query<u32> for Postgres` would be legal, silently giving
    // Postgres a second answer to the same question.
    println!("relation traits carry their output in every bound");
}
```

Worse: the parameter buys nothing that coherence left on the table. cheats.rs's
framing is exact — a trait is a membership list, and generic parameters are
extra columns: an **output** `O` "must be uniquely determined by input
parameters `I`", with `Self` counting as an input.
`impl Query<String> for Postgres` therefore pins `Postgres ↦ String` just as
hard as `type Output = String` did; the difference is all cost. Every bound must
now name the output (`P: Query<String>` re-states a decision the implementor
already made), every generic helper grows `<P, O>`, and the single-impl
guarantee evaporates — nothing stops `Postgres` acquiring `Query<u32>` beside
`Query<String>`, so code written against "one answer per store" loses its
compiler-checked assumption. Keep `trait T<I>` for the case the rule allows:
`From<u8>` and `From<u16>` really can both attach to one type, because `I` is an
input; combine input parameter *with* associated output
(`trait Query<I> { type O; }`) when callers choose inputs and the implementor
still determines the result.

## Related

- [grant-capabilities-with-blanket-impls](grant-capabilities-with-blanket-impls.md) — the input-parameter case taken to
  its end: blanket impls let users materialize instantiations, which output
  parameters can never do
- [generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md) — the other question about trait
  parameters: bound on as little as possible; this note decides which parameters
  belong on the trait at all
- [bundle-bounds-behind-named-traits](bundle-bounds-behind-named-traits.md) — when `P::Output` plumbing grows bound
  lists, one named trait with a blanket impl tames them
- [implement-std-iterator-trait](implement-std-iterator-trait.md) — `Item` is std's canonical associated
  output: one impl per type, chosen by the implementor

## Sources

Upstream: <https://github.com/ralfbiedert/cheats.rs>

- cheats.rs — content/\_index.md, "Types, Traits, Generics"
  (#types-traits-generics): traits as membership lists with input (`From<I>`)
  and output (`type O`) parameters as extra columns; "any output `O` parameters
  must be uniquely determined by input parameters `I`" with `Self` as an input;
  input parameters allow multiple impls per type and family impls forwarded to
  users, while outputs must be pre-selected by the implementor; the `Query` vs
  `Query<I>` vs `Query`-with-`type O` vs `Query<I>`-with-`type O` authoring
  table and who may extend each shape
