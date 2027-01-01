<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/combinator-idioms-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Combinator idioms for `Option` and `Result` in Rust — the two effect types compose like values: `map` transforms the inside, `and_then`/`or_else` sequence the effects, defaults are lazy, and a failed `collect` hands you the first error

> TL;DR: branching on `Option`/`Result` by hand is the port of a habit Rust
> replaced — a small combinator algebra (`map`/`map_err` keep the effect,
> `and_then`/`or_else` chain it, `unwrap_or_else` defaults lazily) plus `?` for
> the function-level chain, `Option` doubling as a zero-or-one iterator, and
> `collect::<Result<Vec<_>, _>>` short-circuiting at the first error.

## The problem in unidiomatic Rust

Configuration loading in ported style checks each step separately:
`if config.contains_key(...) { let v = config.get(...).unwrap(); ... }`, a
nested match pyramid per field, a hand-rolled loop that pushes errors into a
`Vec` and hope nobody indexes it after the first failure. The smells are
mechanical:

- `is_some()` followed by `unwrap()` — two checks for one fact, with a panic in
  the gap if anything runs between them;
- a default value *computed unconditionally* because it is passed as a plain
  argument, even when it is never needed;
- "try A, else B, else default" written as nested `match` arms that duplicate
  the success path three times;
- per-item fallible work with an accumulator that reports *all* the errors after
  doing work whose results are already discarded.

None of this is forced on Rust: `Option<T>` and `Result<T, E>` are ordinary
enums, and ordinary enums get methods — std ships a whole algebra whose rule is
one sentence: combinators that *transform* keep the effect shell (the
`Option`/`Result` wrapper), combinators that *sequence* let the next step choose
the shell.[^1]

## The Rust rendering

Two axes cover the vocabulary:

  | want                      | `Option`               | `Result`           |
  | ---                       | ---                    | ---                |
  | transform the inside      | `map`                  | `map`              |
  | sequence on success       | `and_then`             | `and_then`         |
  | recover / fallback        | `or_else`              | `or_else`          |
  | change the error          | —                      | `map_err`          |
  | turn `None` into an error | `ok_or` / `ok_or_else` | —                  |
  | extract with a default    | `unwrap_or(_else)`     | `unwrap_or(_else)` |
  | discard the success value | —                      | `?`, `ok()`        |

The `_else` forms take a closure, so the fallback runs only on the failure path
— the distinction the eager-argument version of the habit can't express.[^1] `?`
is the same `and_then` spelled at function scope: it returns early with the
error (or `None`) and unwraps the success value otherwise
([propagate-errors-with-question-mark](../../../rust-review/references/idioms/propagate-errors-with-question-mark.md)).

The book's chapter-12 configuration loader is the fallback-chain showcase: try
one source, `or_else` into the next, and land on a default; per-field parsing
converts text with `map_err` and validates with `ok_or_else`.[^4] Same shape,
original writing — a QC threshold resolver where each setting tries an override,
then the file value, then a default:

```rust,warn
#[derive(Debug, PartialEq)]
struct QcThresholds {
    min_quality: u8,
    min_length: usize,
}

fn to_u8(raw: Option<&str>, what: &str) -> Result<u8, String> {
    let v = raw.ok_or_else(|| format!("{what} missing"))?;
    v.parse::<u8>()
        .map_err(|_| format!("bad {what} {v:?}"))
}

fn main() {
    let override_val: Option<&str> = None;
    let file_val: Option<&str> = Some("35");

    // Fallback chain: override, else file, else default — one success path.
    let min_quality = to_u8(override_val, "min_quality")
        .or_else(|_| to_u8(file_val, "min_quality"))
        .unwrap_or(20);

    // Lazy default: the expensive fallback closure never runs on Some.
    let min_length: usize = None
        .or_else(|| Some(50))
        .unwrap_or_else(|| panic!("closure must not run for Some(50)"));

    let thresholds = QcThresholds {
        min_quality,
        min_length,
    };
    assert_eq!(
        thresholds,
        QcThresholds {
            min_quality: 35,
            min_length: 50
        }
    );
    println!("branches became data: parse → map_err → or_else → unwrap_or");
}
```

A second identity: `Option` is a *container of zero or one*, implementing
`IntoIterator` — so optional elements join collections without a branch:
`extend(opt)` appends zero-or-one, `chain` tacks an `Option` onto an iterator,
and `filter_map` is `map` specialized to functions that return `Option`.[^3] The
community book also marks the etiquette: when the value is always `Some`,
`std::iter::once` reads better, and for plain destructuring prefer `if let`.[^3]

```rust,warn
fn main() {
    let mut files = vec!["sample_R1.fastq".to_owned()];
    let mate: Option<String> = Some("sample_R2.fastq".to_owned());
    files.extend(mate); // zero-or-one append, no if-let

    // Optional index file chained onto the read list:
    let index: Option<String> = None;
    let all: Vec<String> = files.iter().cloned().chain(index).collect();
    assert_eq!(all.len(), 2);

    // filter_map: map to Option, keep the Somes, unwrap them.
    let raw = vec![Some("37"), None, Some("30")];
    let qualities: Vec<u8> = raw.iter().filter_map(|q| q.and_then(|s| s.parse().ok())).collect();
    assert_eq!(qualities, vec![37, 30]);
    println!("Option as a 0-or-1 iterator: extend, chain, filter_map");
}
```

And the third: an iterator whose items are already `Result` collapses with
`collect::<Result<Vec<_>, _>>()` — "to see if any of them failed": all the `Ok`
values, or the first `Err`.[^2] Forgetting the `Result` in the annotation is the
standard stumble:

```rust,ignore
fn parse_depth(raw: &&str) -> Result<u32, String> {
    raw.parse::<u32>().map_err(|_| format!("bad depth {raw:?}"))
}

fn main() {
    let raw = ["10", "20", "thirty"];
    // fails: a `Result` is not an iterator
    let depths: Vec<u32> = raw.iter().map(parse_depth).collect();
    assert!(depths.len() > 0);
}
```

```rust,warn
fn parse_depth(raw: &&str) -> Result<u32, String> {
    raw.parse::<u32>().map_err(|_| format!("bad depth {raw:?}"))
}

fn main() {
    let raw = ["10", "20", "thirty"];
    let depths: Result<Vec<u32>, String> = raw.iter().map(parse_depth).collect();
    assert_eq!(depths.unwrap_err(), "bad depth \"thirty\"");
    println!("collect::<Result<Vec<_>, _>>() yields the first error and stops");
}
```

Past three or four links, the chain stops paying for itself: split it into named
`let` bindings per stage, or rewrite as a loop ([de-nest-combinator-chains](../../../rust-review/references/idioms/de-nest-combinator-chains.md)).

Ecosystem lens: blessed.rs lists no combinator-library entry of its own beyond
`itertools` under "Iterator helpers" ("a bunch of useful methods on iterators
that aren't in the stdlib" — `fold_while`, `process_results`, which exist
precisely because iterator × `Result` composition is common enough to need
helpers); for the application-level end of the error path it points at `anyhow`
("provides a boxed error type that can hold any error, and helpers for
generating an application-level stack trace").[^5]

## When it earns its keep

- Every boundary crossing: parse (`and_then` + `map_err`), lookup (`ok_or` /
  `ok_or_else`), optional file or env var (fallback `or_else` chains).
- Defaults that cost anything — logging, allocation, IO — must be
  `unwrap_or_else`/`ok_or_else`, never the eager form.[^1]
- Collecting optional pieces into collections: `extend(opt)`, `chain(opt)`,
  `filter_map`.[^3]
- Batch fallible work: `collect::<Result<Vec<_>, _>>` for all-or-first-error, no
  accumulator.[^2]

## When the language ate it

- The nested-match pyramid and `is_some()`-then-`unwrap()`: eaten outright — the
  combinator *is* the branch.
- "Report every error at once": not eaten — the short-circuit `collect` is
  deliberately first-error; accumulating all errors wants a fold into `Vec<E>`
  (or a crate), and is a different contract.[^2]
- Chains that outgrew one line or mix effects a reader can't track: a loop is
  the honest rendering ([de-nest-combinator-chains](../../../rust-review/references/idioms/de-nest-combinator-chains.md)); laziness means a bare
  combinator chain with no consumer does nothing at all.
- Test-and-extract in one step: `is_some_and`/`is_ok_and` replace
  `.map(f).unwrap_or(false)`; `ok()` converts `Result` to `Option` when the
  error value is genuinely dead.[^1]

## Related

- [de-nest-combinator-chains](../../../rust-review/references/idioms/de-nest-combinator-chains.md) — the write-time stop rule for the chains above
- [collect-first-error](../../../rust-review/references/idioms/collect-first-error.md) — the `Result`-collecting trick as a rule
- [treat-option-as-zero-or-one-iterator](../../../rust-review/references/idioms/treat-option-as-zero-or-one-iterator.md) — the `extend`/`chain`/`once`
  etiquette this note re-states with sources
- [propagate-errors-with-question-mark](../../../rust-review/references/idioms/propagate-errors-with-question-mark.md) — `?`, the function-scope combinator
- [iterator-in-rust](iterator-in-rust.md) — where the lazy adapter vocabulary comes from
- [parse-dont-validate-in-rust](parse-dont-validate-in-rust.md) — combinators move data; parsing decides what
  may exist at all
- [error-result-at-root](../../../rust-review/references/idioms/error-result-at-root.md) — the error shell these combinators travel inside

## References

[^1]: Rust std docs — `Option` and `Result` combinators: `and_then` "can be used
    for control flow based on Result values" and is "often used to chain
    fallible operations that may return Err"; `or_else` returns the `Ok` value
    of `self` otherwise; and the eager/lazy rule stated on `unwrap_or`:
    "Arguments passed to `unwrap_or` are eagerly evaluated; if you are passing
    the result of a function call, it is recommended to use `unwrap_or_else`,
    which is lazily evaluated" (the same note appears on `and`/`or`/`map_or`);
    `is_some_and`: <https://doc.rust-lang.org/std/option/enum.Option.html>,
    <https://doc.rust-lang.org/std/result/enum.Result.html>.

[^2]: Rust std docs — `Iterator::collect`, failed-list example: "If you have a
    list of `Result<T, E>`s, you can use `collect()` to see if any of them
    failed", with
    `let result: Result<Vec<_>, &str> = results.into_iter().collect();` and the
    comment "gives us the first error":
    <https://doc.rust-lang.org/std/iter/trait.Iterator.html#method.collect>.

[^3]: rust-unofficial. *Patterns* (community book) — "Iterating over an
    `Option`": `Option` as "a container that contains either zero or one
    element", `extend`/`chain` usage, `std::iter::once` as the "more readable
    alternative" when the value is always `Some`, `filter_map` specialization,
    and the note to prefer `if let` for plain destructuring (MPL-2.0, attributed
    paraphrase with short quotes):
    <https://github.com/rust-unofficial/patterns/blob/main/src/idioms/option-iter.md>.

[^4]: Evan Williams. *Design Patterns and Best Practices in Rust* (Packt, 2026),
    ch12 "Rust's Unique Features… " — the configuration loader's `or_else`
    fallback chain (file, `/etc`, defaults), per-field `map_err` and
    `ok_or_else` validation, and the builder's `unwrap_or`/`unwrap_or_else`
    defaults; paraphrased, reworked into original examples. Repo (MIT), ideas
    adapted with attribution:
    <https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>.

[^5]: blessed.rs — *Crates for experienced Rust developers*: "Iterator helpers:
    itertools — a bunch of useful methods on iterators that aren't in the
    stdlib"; "For applications: anyhow — Provides a boxed error type that can
    hold any error, and helpers for generating an application-level stack trace"
    (accessed 2026-12-30): <https://blessed.rs/crates>.
