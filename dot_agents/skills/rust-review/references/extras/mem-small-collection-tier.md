# Tier small collections by measurement: Vec, then Box<[T]>, smallvec, ThinVec

> TL;DR: `Vec` is the default for a reason — move to `Box<[T]>` when the
> size is fixed after build, to `smallvec`/`arrayvec` only after a
> profile blames allocation, and to `ThinVec` for often-empty fields
> in many instances.

## Use when / avoid when

Use when:

- A collection never grows after construction: `into_boxed_slice()`
  drops the capacity word (24 → 16 bytes per instance) and states the
  intent in the type; same for `Box<str>` vs `String`.
- A profile shows allocation churn in a collection almost always ≤ N
  elements: `SmallVec<[T; N]>` keeps the common case inline and spills
  beyond N. Hard cap with no heap at all (embedded): `ArrayVec<T, N>`.
- Many instances carry an often-empty list field: `ThinVec<T>` is one
  pointer (8 bytes empty) and makes `Option<ThinVec<T>>` free, where
  `Option<Vec<T>>` still costs 24.

Avoid when:

- No profile yet — the inline tier makes the container *larger* than
  `Vec` and every operation branches on inline-vs-heap; picked cold,
  `SmallVec` is a downgrade.
- The inline tier inflates a moved-around struct: `size_of` the type
  before committing.

## The tiers

| Shape | Reach for | Why |
|---|---|---|
| may grow, size unknown | `Vec<T>` | amortized growth, the default |
| fixed after build | `Box<[T]>`, `Box<str>` | 24 → 16 bytes; intent in type |
| usually ≤ N, profiled | `SmallVec<[T; N]>` | inline to N, heap beyond |
| hard cap, no heap allowed | `ArrayVec<T, N>` | never allocates; `try_push` errors |
| many instances, often empty | `ThinVec<T>` | empty = 8 bytes; `Option` free |

Asymptotics stay the bigger question —
[benchmark-data-structure-choices](../idioms/benchmark-data-structure-choices.md)
and [prefer-vec-over-std-linkedlist](../idioms/prefer-vec-over-std-linkedlist.md).

## Idiomatic

```rust
use smallvec::SmallVec;

struct Document {
    // Never grows after load: Box<[T]> drops the capacity word and
    // says so in the type.
    paragraphs: Box<[String]>,
}

fn load(paragraphs: Vec<String>) -> Document {
    Document {
        paragraphs: paragraphs.into_boxed_slice(),
    }
}

// Usually a handful, occasionally long: inline tier absorbs the
// common case, heap tier covers the rest.
fn path_parts(path: &str) -> SmallVec<[&str; 8]> {
    path.split('/').collect()
}
```

## Non-idiomatic

```rust
use smallvec::SmallVec;

// Reflex SmallVec, no profile: the inline tier makes every Note far
// larger than the Vec<String> it replaced, so moves and storage got
// more expensive to save one allocation no measurement ever showed.
struct Note {
    tags: SmallVec<[String; 8]>,
}
```

Worse: eight inline `String` slots are ~200 bytes per `Note` versus 24
for a `Vec`, paid on every construction, move, and swap. The tier pays
only when elements are small, the count is measured under N, and the
allocation appeared in the profile.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `mem-smallvec`,
  `mem-arrayvec`, `mem-boxed-slice`, `mem-thinvec` — https://github.com/leonardomso/rust-skills
- Rust Performance Book, data structures and containers — https://nnethercote.github.io/perf-book/data-structures.html
