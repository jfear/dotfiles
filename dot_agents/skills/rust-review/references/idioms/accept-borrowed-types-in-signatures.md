<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/accept-borrowed-types-in-signatures.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Accept `&str`, `&[T]`, `&T` in signatures; return owned for data you built

> TL;DR: parameters take the borrowed type — `&str` not `&String`, `&[T]` not
> `&Vec<T>`, `&T` not `&Box<T>` — because deref coercion (automatic conversion
> such as `&String → &str`) accepts strictly more call sites for free; accessors
> hand out `&[T]`/`&str` views, and only data the function itself constructed
> comes back as owned `String`/`Vec<T>`.

## Use when / avoid when

Use when:

- You are writing a function that reads text or a collection without owning it:
  `&str` accepts `&String`, string literals, and the slices `split` and indexing
  produce, while `&String` accepts only `&String`.
- You are writing an accessor over an owned `Vec<T>` or `String` field: return
  `&[T]`/`&str`, because `Vec<T>: Deref<Target = [T]>` and the slice carries
  most of the methods callers actually want.
- You are returning text or a collection the function created: return owned
  `String`/`Vec<T>` so the caller can own the result instead of copying out of a
  borrow.

Avoid when:

- The function needs to store the input — take `String`/`T` by value rather than
  borrowing and cloning inside ([let-callers-own-allocations](let-callers-own-allocations.md)).
- The contract is mutation of the collection itself, where `&mut Vec<T>` is the
  legitimate view ([mutate-through-mut-references](mutate-through-mut-references.md)).
- You are reaching for `impl AsRef<str>` polymorphism at a crate boundary — that
  is the generics trade-off of [generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md) vs
  [avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md); the concrete borrowed type is
  the middle ground that still coerces.

## Idiomatic

```rust,run
#[derive(Debug)]
struct Sentence {
    words: Vec<String>,
}

impl Sentence {
    // Borrowed slice view, not `&Vec<String>`: the slice owns the methods.
    fn words(&self) -> &[String] {
        &self.words
    }
}

fn shout(word: &str) -> String {
    word.to_uppercase()
}

fn main() {
    // One `&str` parameter accepts every borrowed flavor of the data.
    assert_eq!(shout("Ferris"), "FERRIS");
    let owned = String::from("curious");
    assert_eq!(shout(&owned), "CURIOUS");
    let text = String::from("friendly crab");
    let shouted: Vec<String> = text.split(' ').map(shout).collect();
    assert_eq!(shouted, ["FRIENDLY", "CRAB"]);

    let sentence = Sentence {
        words: vec![owned, String::from("crab")],
    };
    assert_eq!(sentence.words().len(), 2);
    println!("{sentence:?}");
}
```

## Non-idiomatic

```rust,ignore
// fails: expected `&String`, found `&str`
struct Sentence {
    words: Vec<String>,
}

impl Sentence {
    fn words(&self) -> &Vec<String> {
        &self.words
    }
}

fn shout(word: &String) -> String {
    word.to_uppercase()
}

fn main() {
    let owned = String::from("curious");
    println!("{}", shout(&owned));
    println!("{}", shout("Ferris"));
}
```

Worse: the `&String` parameter compiles for one input type and rejects the two
others the `&str` version served — the literal here fails with E0308, and so
would any slice from `split`, because `&str` coerces to nothing richer than
itself while `String → &str` is cheap and implicit (the conversion in the other
direction would need an allocation). The patterns book's verdict generalises
beyond strings: "always prefer using the borrowed type over borrowing the owned
type" — `&String` also adds a second layer of indirection on top of the one
`String` already has. `&[String]` vs `&Vec<String>` in the accessor is the same
mistake seen from the type system's side: `Vec<T>` implements
`Deref<Target = [T]>` precisely so the borrowed view carries the methods, and
rust-analyzer's "Useless Types" rule lists `&[T]`/`&str`/`Option<&T>`/`&Path`
over their owned-borrowed twins — the borrowed form is "strictly more general",
and a borrowed owned type "discloses irrelevant details about internal
representation".

## Related

- [let-callers-own-allocations](let-callers-own-allocations.md) — the other half of the decision: when the
  callee needs ownership, take `String`/`T` by value
- [implement-deref-to-expose-borrowed-view](implement-deref-to-expose-borrowed-view.md) — the mechanism that makes the
  `&Vec<T>` → `&[T]` coercion free for collections
- [generics-minimize-parameter-assumptions](generics-minimize-parameter-assumptions.md) — the next step up in generality:
  `impl AsRef<str>`/`impl IntoIterator` bounds instead of concrete borrowed
  types
- [avoid-monomorphization-at-crate-boundaries](avoid-monomorphization-at-crate-boundaries.md) — the counter-pressure that
  keeps boundary signatures on concrete `&str`/`&Path`
- [store-values-borrow-at-use-site](store-values-borrow-at-use-site.md) — the same preference for borrowed views
  inside function bodies

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://github.com/rust-lang/rust-analyzer>

- patterns — src/idioms/coercion-arguments.md: `three_vowels(word: &String)`
  rejects `"Ferris"` and `split`-produced slices; the `&str` version accepts
  both because `String → &str` is cheap and implicit; `&String` is two layers of
  indirection
- patterns — src/idioms/deref.md: `Vec<T>: Deref<Target = [T]>` — an owning
  collection offers a borrowed view, and most methods live on the borrowed view
- idiomatic-rust-book — ch04/pass-by-reference/src/main.rs:
  `reverse(s: &str) -> String` borrows the text and returns a new owned `String`
- idiomatic-rust-book — ch04/pass-by-value/src/main.rs: the counterpart
  `reverse(s: String)` that takes ownership when the body needs it
- idiomatic-rust-book — ch04/pizza/src/main.rs: `toppings(&self) -> &[String]`
  accessor over a private `Vec<String>` field
- rust-analyzer — docs/book/src/contributing/style.md, "Useless Types" and
  "Getters & Setters": prefer `&[T]`, `&str`, `Option<&T>`, `&Path` over
  `&Vec<T>`, `&String`, `&Option<T>`, `&PathBuf`; getters return borrowed data
