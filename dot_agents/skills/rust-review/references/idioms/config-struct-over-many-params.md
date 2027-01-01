<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/config-struct-over-many-params.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Pack many optional parameters into a `Config` struct the caller builds

> TL;DR: when a `fn` accumulates optional/boolean parameters, replace the tail
> of the signature with one `Config` struct — the caller names each field in a
> struct literal, and signature churn stops rippling through intermediaries.

## Use when / avoid when

Use when:

- A function signature has grown three or more optional or boolean parameters
  and the list keeps growing: rust-analyzer's rule: "Avoid creating functions
  with many optional or boolean parameters. Introduce a `Config` struct
  instead."
- The options change frequently — the rationale is "reducing churn": "If the
  function has many parameters, they most likely change frequently. By packing
  them into a struct we protect all intermediary functions from changes." A new
  knob edits the struct definition, not every pass-through signature.
- Intermediate layers only forward the options: `fn middle(config: Config)`
  survives every future knob; `fn middle(a: bool, b: bool, c: bool)` dies on
  each one.

Avoid when:

- There are only one or two truly optional arguments — a plain `Option<T>`
  parameter is lighter than a type per function
  ([model-optional-arguments-with-builders-or-options](model-optional-arguments-with-builders-or-options.md)).
- The parameters are a single choice between modes — name the choice with an
  enum instead ([replace-bool-params-with-named-types](replace-bool-params-with-named-types.md)).
- Variation is not only in the inputs but in the *return type* — rust-analyzer
  suggests a `Command` type there (`Query { .. }` with methods `all()` /
  `first()`), not one config feeding two differently-typed calls.

## Idiomatic

```rust
// Public fields are the point: a data-transfer struct the caller fills in.
pub struct ReportConfig {
    pub include_summary: bool,
    pub colorize: bool,
    pub fail_fast: bool,
}

fn report(config: ReportConfig, rows: &[u32]) -> String {
    let total: u32 = rows.iter().sum();
    let mut out = if config.colorize {
        format!("[{total}]")
    } else {
        format!("{total}")
    };
    if config.include_summary {
        out.push_str(&format!(" rows={}", rows.len()));
    }
    if config.fail_fast && total == 0 {
        out.push_str(" EMPTY");
    }
    out
}

// Intermediary layers forward one value, immune to new knobs.
fn report_via_layer(config: ReportConfig, rows: &[u32]) -> String {
    report(config, rows)
}

fn main() {
    // The caller names every option at the call site; no Default impl —
    // "the caller has more context to determine better defaults".
    let config = ReportConfig {
        include_summary: true,
        colorize: false,
        fail_fast: true,
    };
    assert_eq!(report_via_layer(config, &[1, 2, 3]), "6 rows=3");
}
```

## Non-idiomatic

```rust
fn report(
    include_summary: bool,
    colorize: bool,
    fail_fast: bool,
    rows: &[u32],
) -> String {
    let total: u32 = rows.iter().sum();
    let mut out = if colorize {
        format!("[{total}]")
    } else {
        format!("{total}")
    };
    if include_summary {
        out.push_str(&format!(" rows={}", rows.len()));
    }
    if fail_fast && total == 0 {
        out.push_str(" EMPTY");
    }
    out
}

// Every intermediary re-lists every knob and breaks when one is added.
fn report_via_layer(
    include_summary: bool,
    colorize: bool,
    fail_fast: bool,
    rows: &[u32],
) -> String {
    report(include_summary, colorize, fail_fast, rows)
}

fn main() {
    assert_eq!(report_via_layer(true, false, true, &[1, 2, 3]), "6 rows=3");
}
```

Worse: two ways the positionals cost you. At the call site,
`report_via_layer(true, false, true, &rows)` is a positional puzzle — the bools
are anonymous, and transposing two of the same type compiles silently (the
[replace-bool-params-with-named-types](replace-bool-params-with-named-types.md) failure, at larger scale). Across the
crate, the churn is structural: the fourth knob edits this signature, every
intermediary's signature, and every call position — while the `Config` version
edits one struct definition and leaves callers that don't care untouched. The
struct literal also *names* each field at the call site, recovering the
self-documentation the loose bools lost. Two constraints come with the pattern
(rust-analyzer, same section): do not implement `Default` for the config — "the
caller has more context to determine better defaults" — and do not store the
`Config` inside long-lived state, pass it explicitly — "This gives more
flexibility for the caller". That makes this a deliberate exception to deriving
`Default` eagerly ([derive-common-traits-on-data-types](derive-common-traits-on-data-types.md),
[implement-default-for-composeable-types](implement-default-for-composeable-types.md)): a config's defaults are policy the
caller owns, not a neutral empty value.

## Related

- [replace-bool-params-with-named-types](replace-bool-params-with-named-types.md) — the per-parameter fix for meaning;
  this note is the whole-signature fix for churn
- [split-function-called-with-literal-bool](split-function-called-with-literal-bool.md) — when a flag never varies, delete
  the parameter instead of packing it
- [model-optional-arguments-with-builders-or-options](model-optional-arguments-with-builders-or-options.md) — one or two optionals
  stay a plain `Option<T>`; this pattern starts where those strain
- [use-builder-for-complex-construction](use-builder-for-complex-construction.md) — the next step up: validation,
  required-field enforcement, or non-public fields want a builder, not an open
  struct
- [keep-struct-fields-private-unless-data-only](keep-struct-fields-private-unless-data-only.md) — the `pub` fields here are
  justified precisely because a config is a data-transfer struct
- [derive-common-traits-on-data-types](derive-common-traits-on-data-types.md) — the general eager-`Default` habit
  this pattern's no-`Default` rule carves out

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer>

- rust-analyzer — docs/book/src/contributing/style.md, "Functions with many
  parameters": GOOD
  `AnnotationConfig { binary_target, annotate_runnables, annotate_impls }`
  passed to `annotations(db, file_id, config)` vs BAD the same three bools as
  positional parameters; rationale "reducing churn" — many parameters change
  frequently and the struct protects intermediary functions; do not implement
  `Default` (caller has more context), do not store `Config` in state; when the
  return type varies too, introduce a `Command` type (`Query::all` /
  `Query::first` vs `query_all` / `query_first`)
