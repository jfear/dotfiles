<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/implement-iterator-trio-for-collections.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Implement `iter`/`iter_mut`/`into_iter` and all three `IntoIterator` impls for custom collections

> TL;DR: a custom collection is iterable when `for x in &c`, `for x in &mut c`
> and `for x in c` all work: three inherent methods, three iterator structs,
> three `IntoIterator` impls — the handshake std collections perform.

## Use when / avoid when

Use when:

- You wrap storage in your own type (a newtype — a single-field wrapper — over
  `Vec`, an arena, a tree) and callers should loop it in all three ownership
  positions: shared, exclusive, by value.
- You have written one `IntoIterator` impl and stopped — the handshake is three:
  for `&C`, for `&mut C`, and for `C`. The missing two are why `for x in &c`
  fails to compile on half-written collections.
- You want the ecosystem to accept your type: anything taking
  `impl IntoIterator`, plus `collect`, `Debug` built on `entries(self.iter())`
  and slice-like APIs, works once the impls exist.

Avoid when:

- The type is not a collection but a one-shot traversal or handle — implement
  `Iterator` on it and hand it out from a constructor; the trio is for types
  that can be looped over repeatedly ([implement-std-iterator-trait](implement-std-iterator-trait.md)).
- Re-iteration would lie about the semantics — a live stream or channel can
  honestly implement only the by-value `IntoIterator`; ship what the type can
  actually replay.

## Idiomatic

```rust,run
/// A newtype over Vec — safe storage, so the trio needs no unsafe at all.
struct Grades(Vec<u32>);

struct Iter<'a, T> {
    inner: std::slice::Iter<'a, T>,
}

struct IterMut<'a, T> {
    inner: std::slice::IterMut<'a, T>,
}

struct IntoIter<T> {
    inner: std::vec::IntoIter<T>,
}

impl Grades {
    fn new(scores: &[u32]) -> Self {
        Self(scores.to_vec())
    }
    fn iter(&self) -> Iter<'_, u32> {
        Iter {
            inner: self.0.iter(),
        }
    }
    fn iter_mut(&mut self) -> IterMut<'_, u32> {
        IterMut {
            inner: self.0.iter_mut(),
        }
    }
    fn into_iter(self) -> IntoIter<u32> {
        IntoIter {
            inner: self.0.into_iter(),
        }
    }
}

impl<'a, T> Iterator for Iter<'a, T> {
    type Item = &'a T;
    fn next(&mut self) -> Option<Self::Item> {
        self.inner.next()
    }
}
impl<'a, T> Iterator for IterMut<'a, T> {
    type Item = &'a mut T;
    fn next(&mut self) -> Option<Self::Item> {
        self.inner.next()
    }
}
impl<T> Iterator for IntoIter<T> {
    type Item = T;
    fn next(&mut self) -> Option<Self::Item> {
        self.inner.next()
    }
}

impl<'a> IntoIterator for &'a Grades {
    type IntoIter = Iter<'a, u32>;
    type Item = &'a u32;
    fn into_iter(self) -> Self::IntoIter {
        self.iter()
    }
}
impl<'a> IntoIterator for &'a mut Grades {
    type IntoIter = IterMut<'a, u32>;
    type Item = &'a mut u32;
    fn into_iter(self) -> Self::IntoIter {
        self.iter_mut()
    }
}
impl IntoIterator for Grades {
    type IntoIter = IntoIter<u32>;
    type Item = u32;
    fn into_iter(self) -> Self::IntoIter {
        self.into_iter()
    }
}

fn main() {
    let mut grades = Grades::new(&[88, 92, 75]);

    let total: u32 = grades.iter().sum();
    assert_eq!(total, 255);

    for grade in &mut grades {
        *grade += 5;
    }
    let after_bonus: Vec<u32> = (&grades).into_iter().copied().collect();
    assert_eq!(after_bonus, [93, 97, 80]);

    let owned: Vec<u32> = grades.into_iter().collect();
    assert_eq!(owned, [93, 97, 80]);
    println!("for over &, &mut and by-value all work");
}
```

The protocol has three layers, all visible in the upstream example: three
inherent methods named `iter`/`iter_mut`/`into_iter` (those names are the de
facto standard), one iterator struct per position (`Iter<'a, T>`,
`IterMut<'a, T>`, `IntoIter<T>`, each an `Iterator` implemented by forwarding
`next`), and three `IntoIterator` impls whose `into_iter` merely delegates to
the matching method. The payoff: `for` desugars to `IntoIterator`, so `&c`,
`&mut c` and `c` all loop, and `Debug` comes almost free —
`fmt.debug_list().entries(self.iter()).finish()`. A caution on that upstream
shape: its linked list stores nodes in `Rc<RefCell<…>>` and its `Iter`/`IterMut`
fabricate references through raw pointers inside `unsafe` blocks to appease the
borrow checker — that part is an aliasing hazard, not protocol. A `Vec`-backed
type runs the identical handshake with zero `unsafe`, as above.

## Non-idiomatic

```rust,run
struct Grades(Vec<u32>);

impl Grades {
    fn new(scores: &[u32]) -> Self {
        Self(scores.to_vec())
    }
    fn len(&self) -> usize {
        self.0.len()
    }
    fn get(&self, index: usize) -> Option<&u32> {
        self.0.get(index)
    }
}

fn main() {
    let grades = Grades::new(&[88, 92, 75]);
    let mut total = 0u32;
    let mut index = 0;
    while index < grades.len() {
        total += grades.get(index).copied().unwrap_or(0);
        index += 1;
    }
    assert_eq!(total, 255);
    println!("sum via index loop: {total}");
}
```

Worse: the collection opts out of the iterable ecosystem entirely.
`for grade in &grades` is a compile error because `&Grades` implements no
`IntoIterator`; no adapter (`sum`, `map`, `collect`) is reachable, so every call
site re-writes the same index loop, carries its own bounds story (`unwrap_or(0)`
papers over an off-by-one instead of ending the loop), and keeps a mutable index
alive the way the idiomatic version keeps nothing. Mutating in place needs a
parallel `get_mut`/`len` pair, and no function generic over `impl IntoIterator`
will accept the type — it participates in none of the machinery that makes std
collections compose.

## Related

- [implement-std-iterator-trait](implement-std-iterator-trait.md) — each of the three structs is just an
  `Iterator` with one `next` method; that note covers the trait itself
- [prefer-iterator-adapters-over-loops](prefer-iterator-adapters-over-loops.md) — the `IntoIterator` impls are the
  door to the adapters: `for`, `collect`, `sum` all walk through it
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — `Grades(Vec<u32>)` is that
  newtype; the trio is what makes a wrapper feel like a collection

## Sources

Upstream: <https://github.com/brndnmtthws/idiomatic-rust-book>

- idiomatic-rust-book — ch06/linkedlist/src/lib.rs: the full handshake — public
  `iter`/`iter_mut`/`into_iter` methods, `Iter<'a, T>`/`IterMut<'a, T>`/
  `IntoIter<T>` structs, three `IntoIterator` impls (`&LinkedList<T>`,
  `&mut LinkedList<T>`, `LinkedList<T>`) each delegating to the matching method,
  and `Debug` via `debug_list().entries(self.iter())`; its
  `Iter`/`IterMut::next` fabricate references through `as_ptr()` under `unsafe`
  — shape to copy, aliasing trick not to
- idiomatic-rust-book — ch03/linkedlist-iterator/src/main.rs: the same protocol
  single-file; `main` exercises `for data in &list`, `iter()`, `iter_mut()`,
  `into_iter()` side by side
