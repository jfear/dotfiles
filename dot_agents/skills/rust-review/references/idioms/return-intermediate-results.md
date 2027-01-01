<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/return-intermediate-results.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Return intermediate results (index, offset, remaining data) callers plausibly want

> TL;DR: when a function computes interesting data on the way to its answer,
> return that too — a caller who needs it will otherwise redo the work; that is
> why `Vec::binary_search` hands back an insertion point instead of a `bool`.

## Use when / avoid when

Expose the intermediate when:

- You are writing the next-token step of a parser, lexer, or finder: the scan
  that answers "what is next" also discovers "where it stops" — hand back the
  offset or remaining input so the caller advances without rescanning.
- A search or insert computes an index the caller almost always wants:
  api-guidelines' std examples are `Vec::binary_search` (found index, or the
  insertion point if absent) and `HashMap::insert` (the pre-existing value, so
  recovery costs no second lookup).
- A fallible transform consumes its input progressively: on failure, expose how
  far validity reached and hand the input back — `String::from_utf8` returns the
  byte offset of the first invalid sequence plus ownership of the bytes
  ([return-consumed-argument-in-error](return-consumed-argument-in-error.md)).

Hold it back when:

- Nobody plausibly wants the intermediate: every extra tuple slot taxes all call
  sites, and the rule is a deliberate "consider ... if this data is potentially
  of interest to the client", not a mandate to return everything.
- The positions in a multi-value return would not be self-evident — then the
  return should be a small named struct, or the "generous" tuple becomes a
  transpose bug waiting to happen ([return-values-not-out-params](return-values-not-out-params.md)).

## Idiomatic

```rust,run
// The scan that finds the next word also finds where it ends; the return
// carries both, so advancing costs nothing.
fn parse_word(input: &str) -> Option<(&str, &str)> {
    let text = input.trim_start();
    let end = text.find(char::is_whitespace).unwrap_or(text.len());
    if end == 0 {
        return None;
    }
    Some((&text[..end], &text[end..]))
}

fn main() {
    let mut rest = "  alpha beta  gamma";
    let mut words = Vec::new();
    while let Some((word, next)) = parse_word(rest) {
        words.push(word);
        rest = next;
    }
    assert_eq!(words, ["alpha", "beta", "gamma"]);
    println!("{} words, one scan per boundary", words.len());
}
```

## Non-idiomatic

```rust
// The answer only: the end-of-word offset is computed and thrown away.
fn parse_word(input: &str) -> Option<&str> {
    let text = input.trim_start();
    let end = text.find(char::is_whitespace).unwrap_or(text.len());
    if end == 0 {
        return None;
    }
    Some(&text[..end])
}

// so the caller is forced to derive that offset a second time.
fn rest_after_word(input: &str) -> &str {
    let text = input.trim_start();
    match text.find(char::is_whitespace) {
        Some(end) => &text[end..],
        None => "",
    }
}

fn main() {
    let mut rest = "  alpha beta  gamma";
    let mut words = Vec::new();
    while let Some(word) = parse_word(rest) {
        words.push(word);
        rest = rest_after_word(rest);
    }
    assert_eq!(words, ["alpha", "beta", "gamma"]);
}
```

Worse: every word boundary is walked twice. `parse_word` finds the end, returns
the word, discards the offset; `rest_after_word` then re-runs the same
`trim_start` and `find` over text the parser just scanned — C-INTERMEDIATE's
"avoid duplicate work" in the title, stated as: "Many functions that answer a
question also compute interesting related data. If this data is potentially of
interest to the client, consider exposing it in the API." The duplication is
also a drift hazard: two functions now encode the whitespace rule, and fixing
one without the other splits words wrong with nothing to point at. The std
shapes the same section cites make the payoff concrete — `binary_search` gives
an inserting caller the position for free, `HashMap::insert` returns the
pre-existing value — this "avoids the user having to do a second hash table
lookup" — and `String::from_utf8`'s error carries the valid-prefix offset while
handing back the bytes.

## Related

- [return-values-not-out-params](return-values-not-out-params.md) — the same return-shape instinct: results
  leave through the return position as tuple or struct, never as out-params
- [return-consumed-argument-in-error](return-consumed-argument-in-error.md) — the error half of this rule: the
  failure path hands back the consumed input instead of destroying it
- [let-callers-own-allocations](let-callers-own-allocations.md) — same chapter (C-CALLER-CONTROL):
  `(word, rest)` stays zero-copy because both halves are slices the caller's
  input already owns

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- api-guidelines — src/flexibility.md (C-INTERMEDIATE): "Functions expose
  intermediate results to avoid duplicate work"; std examples —
  `Vec::binary_search` found-index/insertion-point instead of `bool` or
  `Option<usize>`, `String::from_utf8` exposing the valid-byte offset and
  returning the input bytes, `HashMap::insert` returning the pre-existing value
  to save a second lookup
