<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/minimal-type-annotations.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Annotate only what inference cannot decide

> TL;DR: delete every type annotation the compiler doesn't complain about; when
> a hole must be filled, fill the minimum (`Vec<_>`, not
> `Vec<SomeLongType<...>>`), placed on the `let`, not the turbofish (`::<T>`).

## Use when / avoid when

Use when:

- The compiler actually complains — `collect` with nothing pinning the
  collection is the classic case (rustc: "type annotations needed"): put the
  smallest fact it lacks, `Vec<_>`, on the `let` declaration, the source's
  first-choice placement.
- Type information is needed mid-expression: the turbofish is the source's
  second choice — and if the turbofish lands on a `collect` in the middle of a
  chain, look for the cleaner rewrite the source says usually exists.
- Two same-name items from different traits collide: fully-qualified syntax
  `<value as Trait>::item`, explicitly the tool of last resort — an API that
  causes abundant name clashes needs a refactor, not more annotations.

Avoid when:

- The function's return type (or any later use) already decides the type — the
  source's test is mechanical: "If the compiler does not complain if a type
  annotation is removed, then it should be removed."
- You would state one type twice in the same expression — `let` annotation *and*
  turbofish on the same `collect`.
- You feel a type parameter is needed because the variable name is vague: "If a
  type parameter seems necessary as a variable name is not sufficiently
  descriptive, improve the name."

## Idiomatic

```rust
fn longest_words(sentence: &str) -> Vec<&str> {
    sentence
        .split_whitespace()
        .filter(|word| word.len() > 3)
        .collect()
}

fn main() {
    let words: Vec<_> = longest_words("the quick brown fox")
        .iter()
        .map(|word| word.to_lowercase())
        .collect();
    assert_eq!(words, ["quick", "brown"]);
    println!("{words:?}");
}
```

Two boundary facts, no more. Inside `longest_words` the return type already pins
the `collect` — zero inner annotations needed. In `main` the `collect` genuinely
cannot decide its collection (deleting the annotation is a hard E0283 — type
annotations needed — verified on rustc 1.101), so the `let` states only what
inference lacks — "this is a `Vec`" — and leaves the element as `_`, derived
from `to_lowercase`. The name `words` does the documentation job the source's
counter-example tries to do with a giant type.

## Non-idiomatic

```rust
fn longest_words(sentence: &str) -> Vec<&str> {
    let filtered: Vec<&str> = sentence
        .split_whitespace()
        .filter(|word| word.len() > 3)
        .collect();
    filtered
}

fn main() {
    let words: Vec<String> = longest_words("the quick brown fox")
        .iter()
        .map(|word| word.to_lowercase())
        .collect::<Vec<String>>();
    assert_eq!(words, ["quick", "brown"]);
    println!("{words:?}");
}
```

Same behavior, three places shouting what inference already knows. In
`longest_words`, `filtered`'s annotation is dead weight — remove it and the file
still compiles clean (checked on the same toolchain), which is the source's
mechanical test for "this annotation should be removed". In `main`, the `let`
type and the turbofish state the same `Vec<String>` twice; either alone would
do, together they are noise that "draws the eye" to information that changes
twice as often as it must. Full element types also freeze the code: when the
element type evolves, every spelled-out copy breaks — one of the source's stated
benefits of `Vec<_>` is "the types we handle are allowed to change".

## Related

- [construct-empty-vec-with-new](construct-empty-vec-with-new.md) — same chapter: `Vec::new()` forces the
  element type onto the `let`, exactly this rule's preferred placement
- [de-nest-combinator-chains](de-nest-combinator-chains.md) — named intermediates give each minimal
  annotation a short line of its own to live on
- [shadowing-discipline](shadowing-discipline.md) — same chapter, same restraint: one rebind, one type
  change, and a name instead of a type when the concept changes

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — site/src/code-discipline.md, "Type annotations":
  "Provide only the minimum amount of information required to help the
  compiler"; "If the compiler does not complain if a type annotation is removed,
  then it should be removed"; the current function's return type often makes
  inner annotations obsolete; `Vec<_>` over `Vec<SomeLongType<...>>` for three
  benefits (cleaner, more maintainable, less wrist ache); placement order of
  preference `let`/`static`/`const` → turbofish → fully-qualified syntax, the
  last being "tool of last-resort"; "If a type parameter seems necessary as a
  variable name is not sufficiently descriptive, improve the name"; Do/Avoid
  examples annotate (or don't) a `collect` chain
