<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/mem-take-replace-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# `mem::take`/`mem::replace` in Rust — the borrow checker's sanctioned artifact swap: leave a cheap placeholder where the value was and carry the original out owned; when mutability was only setup, close that door too with a nested block or a rebind

> TL;DR: moving out of a `&mut` is rejected by the borrow checker (E0507), so
> reassembling a value in place tempts a clone; `mem::take` swaps in the type's
> (non-allocating) `Default` and hands back the original, `mem::replace` names
> the placeholder — and the twin problem, mutability leaking past setup, is
> closed by doing the mutation in a nested block or rebinding `let data = data;`
> so the rest of the scope *cannot* mutate.

## The problem in unidiomatic Rust

Two faces of one habit — *a value must change, and the borrow rules get in the
way*.

First face: you hold `&mut MyEnum` and want to migrate a variant while keeping
its payload — `A { name, x }` becomes `B { name }` when `x` hits zero. Taking
`name` by value out of the borrow is forbidden (*something* must stay there), so
the two-phase dance ends in `name.clone()`: allocate, copy, free the original —
what the community book cross-links as the *clone to satisfy the borrow checker*
anti-pattern.[^1]

Second face: `let mut data` built, sorted, deduped — and then left `mut` for the
whole rest of the scope. Nothing later may accidentally mutate it, except that
everything later still *can*, because the mutability was setup-only but the
binding declares it forever.[^2]

## The Rust rendering

The swap: `mem::take` "lets us swap out the value, replacing it with its default
value, and returning the previous value" — for `String` and `Vec` the default
doesn't allocate, so the new variant owns the *original* buffer; `mem::replace`
is the general form, naming the placeholder explicitly (for a `String`,
`mem::take(name)` is exactly `mem::replace(name, String::new())`), and for an
`Option` whose placeholder would be `None`, `option.take()` says it shorter.[^1]
The book's own image: like Indiana Jones, replacing the artifact with the bag of
sand — except the artifact leaves owned.[^1]

```rust,warn
use std::mem;

#[derive(Debug, PartialEq)]
enum QcRecord {
    Raw {
        sample: String,
        bases: String,
        trimmed: bool,
    },
    Trimmed {
        sample: String,
        bases: String,
    },
}

fn adjudicate(record: &mut QcRecord) {
    if let QcRecord::Raw {
        sample,
        bases,
        trimmed: true,
    } = record
    {
        *record = QcRecord::Trimmed {
            sample: mem::take(sample),
            bases: mem::take(bases),
        };
    }
}

struct ActiveReference {
    fasta: String,
}

impl ActiveReference {
    fn swap_genome(&mut self, fasta: String) -> String {
        mem::replace(&mut self.fasta, fasta)
    }
}

fn main() {
    let mut record = QcRecord::Raw {
        sample: String::from("lung_A"),
        bases: String::from("ACGT"),
        trimmed: true,
    };
    adjudicate(&mut record);
    assert_eq!(
        record,
        QcRecord::Trimmed {
            sample: String::from("lung_A"),
            bases: String::from("ACGT"),
        }
    );

    let mut active = ActiveReference {
        fasta: String::from("grch38"),
    };
    let previous = active.swap_genome(String::from("grch39"));
    assert_eq!((previous.as_str(), active.fasta.as_str()), ("grch38", "grch39"));
    println!("moved out of `&mut` with no clone; the old value came back owned");
}
```

Why the shape is a *swap* and not a move: an owned value has exactly one owner,
so taking one out of live storage means putting something back — the alternative
placement answers are `Cell::replace`/`take` when you only hold `&`, and
`Option` fields with `take()` when the empty state is meaningful.[^1] The costs
the book states plainly: wordiness, a `Default` requirement (use `mem::replace`
when the type has none), and a double store the compiler may not always optimize
away.[^1]

The closing of the mutability door — both forms the community book gives, nested
block and rebind:[^2]

```rust,warn
fn fetch_samples() -> Vec<String> {
    vec![
        String::from("lung_A"),
        String::from("blood_B"),
        String::from("lung_A"),
    ]
}

fn main() {
    let samples = {
        let mut samples = fetch_samples();
        samples.sort();
        samples.dedup();
        samples
    };
    assert_eq!(samples, ["blood_B", "lung_A"]);

    let mut counts = vec![0u32; samples.len()];
    counts[0] += 7;
    let counts = counts;

    assert_eq!(counts, [7, 0]);
    println!("setup mutated; the scope that kept `mut` is over");
}
```

The compiler now enforces the intention — "you don't accidentally mutate data
after some point"[^2] — where the naive `let mut` merely forgot to:

```rust,ignore
fn main() {
    let mut counts = vec![1u32, 2];
    counts[0] += 1;
    let counts = counts;
    // fails: cannot borrow `counts` as mutable, as it is not declared as mutable
    counts.push(3);
    println!("{counts:?}");
}
```

The costs, also the book's: the nested block buys an indent and a return line;
the rebind buys a line.[^2] The rebinding habit generalizes as
shadowing-after-setup; the nested block is the form that also ends the mutable
borrow itself, which is what lets the block return the value into a fresh
immutable binding.

Ecosystem lens: blessed.rs lists no `mem::take`-family crate (checked
2026-12-30)[^3] — this is std function machinery (`std::mem`), not a dependency;
the nearest ecosystem statements are style guides, the community book among
them.[^1]

## When it earns its keep

- In-place variant migration behind `&mut`, where cloning the payload is the
  tempting wrong answer — enums of reads, records, tasks changing shape as they
  flow.[^1]
- Slot-swap APIs: `fn swap_genome(&mut self, new: String) -> String` hands the
  old value back owned, no clone on either side.[^1]
- Hot paths where allocate-copy-free is per-record churn: `String::new()` and
  `Vec::new()` placeholders cost nothing to leave behind.[^1]
- Setup-then-freeze data (sorted indices, deduped sample lists) where a later
  accidental mutation is a correctness bug: the rebind or nested block makes the
  freeze compile-enforced.[^2]

## When the language ate it

- The field is `Option<T>`: `opt.take()` is the idiom, "shorter and more
  idiomatic" than the `mem::replace(opt, None)` spelling.[^1]
- You only have `&self`: the twins live in `Cell` — `Cell::replace`,
  `Cell::take` — which is the interior-mutability rung, not this swap.
  [cell-replace-to-mutate-behind-shared-ref](../../../rust-review/references/idioms/cell-replace-to-mutate-behind-shared-ref.md)
- `Default` exists but lies (`Default` for your type is a nonsense state):
  `mem::replace` with an explicitly chosen placeholder; if no placeholder is
  honest, the empty state belongs in the type — an enum variant or `Option`.
  [validate-newtypes-at-construction](../../../rust-review/references/idioms/validate-newtypes-at-construction.md)
- The freeze needs to outlive one scope: rebinding is a local courtesy; a type
  that cannot be mutated without going back through the constructor is the
  durable version — parse, don't validate at the boundary.
  [parse-dont-validate-in-rust](parse-dont-validate-in-rust.md)
- Reach for this to "satisfy the borrow checker" in general: the pattern removes
  one named instance of that anti-pattern, not the underlying design pressure.
  [avoid-clone-to-satisfy-borrow-checker](../../../rust-review/references/idioms/avoid-clone-to-satisfy-borrow-checker.md)

## Related

- [use-mem-take-to-move-out-of-borrow](../../../rust-review/references/idioms/use-mem-take-to-move-out-of-borrow.md) — the write-time rule: swap-shape beats
  clone-and-overwrite, with the applicability test
- [cell-replace-to-mutate-behind-shared-ref](../../../rust-review/references/idioms/cell-replace-to-mutate-behind-shared-ref.md) — the same swap through `&self`
  when the borrow isn't mutable
- [avoid-clone-to-satisfy-borrow-checker](../../../rust-review/references/idioms/avoid-clone-to-satisfy-borrow-checker.md) — the anti-pattern this is the named
  remedy for; the community book cross-links them
- [shadow-mut-as-immutable-after-setup](../../../rust-review/references/idioms/shadow-mut-as-immutable-after-setup.md) — the rebind form as a standing rule
- [scope-mut-to-construction](../../../rust-review/references/idioms/scope-mut-to-construction.md) — the stricter cousin: keep `mut` inside the
  constructor, hand out frozen values
- [interior-mutability-ladder-in-rust](interior-mutability-ladder-in-rust.md) — where swap-shaped mutation lives on
  the ladder of shared-mutability types

## References

[^1]: rust-unofficial. *Patterns* — "`mem::{take(_), replace(_)}` to keep owned
    values in changed enums": `a_to_b`/`swizzle` move `name` out of
    `&mut MyEnum` without cloning; `mem::take` "swap[s] out the value, replacing
    it with its default value, and returning the previous value" (empty `String`
    doesn't allocate); `mem::replace(name, String::new())` as the equivalent
    spelling and the `Default`-trait requirement, `Option::take()` as "a shorter
    and more idiomatic alternative"; advantages ("Look ma, no allocation!") and
    disadvantages (wordiness, the compiler "may fail to optimize away the double
    store"); the Indiana Jones artifact/bag-of-sand image; explicit cross-link
    to the "Clone to satisfy the borrow checker" anti-pattern:
    <https://github.com/rust-unofficial/patterns/blob/main/src/idioms/mem-replace.md>
    (MPL-2.0, attributed paraphrase).

[^2]: rust-unofficial. *Patterns* — "Temporary mutability": prepare/process data
    mutably, then let it be inspected only; "redefining the mutable variable as
    immutable" either by nested block
    (`let data = { let mut data = get_vec(); data.sort(); data };`) or by
    rebinding (`let data = data;`); advantage: "Compiler ensures that you don't
    accidentally mutate data after some point"; disadvantages: extra
    indentation, one more line:
    <https://github.com/rust-unofficial/patterns/blob/main/src/idioms/temporary-mutability.md>
    (MPL-2.0, attributed paraphrase).

[^3]: blessed.rs — *Crates for experienced Rust developers*; searched 2026-12-30
    for `mem::take`/`mem::replace`-family entries, none present:
    <https://blessed.rs/crates>.
