<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/prefer-iterator-adapters-over-loops.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Express transforms with iterator adapters, not manual loops — but fall back to control flow when combinators strain

> TL;DR: state *what* a pipeline does with `map`/`filter`/`fold`; keep plain
> `for`/`if`/`match` the moment a chain needs `break`, effects (`?`/`.await`),
> or a comment to read.

## Use when / avoid when

Use adapters when:

- The pipeline is linear — each element maps, filters, or collects toward the
  next stage with no early exit — so `map`, `filter`, `filter_map`, `collect`
  say *what* happens instead of *how*.
- The accumulator has a standard name: `sum`, `max`, `count`, `partition`,
  `fold`. The patterns book replaces a whole mutable-sum `for` loop (whose
  reader must "play compiler to see what is happening") with one `fold`.
- You are maintaining mutable accumulators and flags alongside the loop — an
  adapter owns that state for you.

Fall back to control flow when:

- The body needs `break`, `continue`, early `return`, or interleaved side
  effects: a chain that simulates them with tuple-carried flags strains, and
  rust-analyzer's style guide says if a chain of combinators creates friction,
  replace them with `for`, `if`, `match`.
- A combinator is indirection rather than work —
  `Some(x).filter(|it| it.cond())` hides an early-returning `if` and is "more
  crowded" to scan (rust-analyzer mostly avoids `bool::then` and
  `Option::filter` for this reason).
- A stage needs `?` or `.await` mid-pipeline: effects are not first-class inside
  closures, so a `for` loop keeps them working.

## Idiomatic

```rust,run
fn main() {
    let words = ["duck", "1", "2", "goose", "3", "4"];

    // Parse what parses, drop what doesn't, total it, take the max:
    // four declarative steps, no mutable accumulator.
    let numbers: Vec<i32> = words
        .iter()
        .filter_map(|word| word.parse::<i32>().ok())
        .collect();
    let total: i32 = numbers.iter().sum();
    let biggest = numbers.iter().max().copied();

    assert_eq!(numbers, [1, 2, 3, 4]);
    assert_eq!(total, 10);
    assert_eq!(biggest, Some(4));
    println!("numbers={numbers:?} total={total} biggest={biggest:?}");
}
```

## Non-idiomatic

```rust,run
fn main() {
    let words = ["duck", "1", "2", "goose", "3", "4"];
    let mut numbers: Vec<i32> = Vec::new();
    let mut total = 0;
    for word in words {
        match word.parse::<i32>() {
            Ok(number) => {
                numbers.push(number);
                total += number;
            }
            Err(_) => {}
        }
    }
    let mut biggest = 0;
    for number in &numbers {
        if *number > biggest {
            biggest = *number;
        }
    }
    assert_eq!(numbers, [1, 2, 3, 4]);
    assert_eq!(total, 10);
    assert_eq!(biggest, 4);
    println!("numbers={numbers:?} total={total} biggest={biggest}");
}
```

Worse: the reader must play compiler — the patterns book's own verdict on the
imperative form — because intent ("parse, keep the successes, total them, take
the max") is recovered by simulating two loops and three mutable accumulators
(`numbers`, `total`, `biggest`) that stay live across the whole function. The
empty `Err(_) => {}` arm buries the decision "failures are dropped on purpose",
and every new requirement grows a loop body instead of adding one composable
stage. The same book's declarative counterpart — `(1..11).fold(0, |a, b| a + b)`
for a ten-line mutable sum — is the paradigm shift it teaches: imperative code
describes *how*, declarative code describes *what*.

The other camp, fairly stated: rust-analyzer's style guide calls its combinator
rule "more 'soft' than others" and grounds it in the language — "Rust has
first-class support for imperative control flow constructs like `for` and `if`,
while functions are less first-class due to lack of universal function type,
currying, and non-first-class effects (`?`, `.await`)". Use combinators "when
they are a natural choice; don't bend the code to fit into some combinator." Its
worked counter-example is exactly the over-chained indirection: an
early-returning `if` beats `Some(x).filter(|it| it.cond())`, which contains
*less* computation (the `filter` is an `if` in disguise) while crowding more
onto the line. Both camps tie-break the same way — what the next reader scans
fastest — and this rule's own caveat encodes that tie-break: adapters by
default, control flow on friction, not loops as a law.

## Related

- [de-nest-combinator-chains](de-nest-combinator-chains.md) — before abandoning a long chain, split it into
  named intermediates
- [implement-std-iterator-trait](implement-std-iterator-trait.md) — one `next` method is what buys a custom
  type this whole adapter vocabulary
- [treat-option-as-zero-or-one-iterator](treat-option-as-zero-or-one-iterator.md) — `Option` joins adapter chains as a
  0-or-1 iterator for `extend`/`chain` glue
- [scope-mut-to-construction](scope-mut-to-construction.md) — the same bias in miniature: `let mut` for
  building, a functional expression for the rest

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://github.com/rust-lang/rust-analyzer>

- patterns — src/functional/paradigms.md: imperative mutable-sum loop ("we have
  to play compiler to see what is happening") vs the one-line `fold`;
  declarative programs describe *what*, imperative programs *how*
- idiomatic-rust-book — ch03/functional-tour/src/main.rs: the adapter vocabulary
  in one tour — `map`+`collect`, `flat_map` into a `LinkedList`, `partition` on
  `Result`, `enumerate`+`rev`
- rust-analyzer — docs/book/src/contributing/style.md, "Functional Combinators"
  (counter-position): use combinators when natural, replace a friction-causing
  chain with `for`/`if`/`match`; mostly avoid `bool::then` and `Option::filter`;
  rationale — first-class control flow, non-first-class effects
