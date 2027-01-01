<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/return-values-not-out-params.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Return multiple values as a tuple or struct, not `&mut` out-parameters

> TL;DR: compute results and return them — tuples and structs compile to
> registers or the stack with no heap; `&mut` out-parameters hide which data
> flows out and force the caller to pre-declare what it has not seen yet.

## Use when / avoid when

Return values when:

- The function computes new values from its inputs, one or several: a tuple
  `(usize, usize)` — or, when positions are not self-evident, a small named
  struct — says in the signature exactly what flows out.
- You find yourself pre-declaring variables just so the callee can fill them:
  one `let (count, longest) = word_stats(text)` is shorter than two `let mut`
  bindings and leaves the results immutable.
- The caller should not be able to forget the result: a return value cannot be
  silently left unfilled the way an out-parameter can.

An out-parameter is the sanctioned exception when:

- The function exists to modify data the caller already owns — C-NO-OUT's named
  exception is buffer reuse,
  `fn read(&mut self, buf: &mut [u8]) -> io::Result<usize>` — writing into the
  caller's buffer instead of allocating inside the callee
  ([let-callers-own-allocations](let-callers-own-allocations.md)).
- Mutation is the operation itself — sort, retain, extend a value the caller
  holds ([mutate-through-mut-references](mutate-through-mut-references.md)).

## Idiomatic

```rust,run
// Two results, one return position: the tuple carries them out.
fn word_stats(text: &str) -> (usize, usize) {
    let mut count = 0;
    let mut longest = 0;
    for word in text.split_whitespace() {
        count += 1;
        longest = longest.max(word.len());
    }
    (count, longest)
}

fn main() {
    let (count, longest) = word_stats("one two three");
    assert_eq!((count, longest), (3, 5));
    println!("{count} words, longest {longest}");
}
```

## Non-idiomatic

```rust
fn word_stats(text: &str, count: &mut usize, longest: &mut usize) {
    for word in text.split_whitespace() {
        *count += 1;
        *longest = (*longest).max(word.len());
    }
}

fn main() {
    let mut count = 0;
    let mut longest = 0;
    word_stats("one two three", &mut count, &mut longest);
    assert_eq!((count, longest), (3, 5));
}
```

Worse: outputs disguised as inputs. The signature's return position says
"nothing comes out" while two of the three parameters do; the caller must
declare and initialize `count` and `longest` before it can see them, binding
`mut` across the whole region where the results live. The body accumulates
(`*count += 1`), so a caller who reuses the bindings across two calls gets a
silent running total instead of the second scan's stats — a bug with no type and
no warning. The results cannot be `let`-immutable or composed inline; the
intermediate variables exist only because the signature forbids returning them.
C-NO-OUT closes the cost argument: "compound return types like tuples and
structs are efficiently compiled and do not require heap allocation", so the
out-parameter is saving nothing.

The `read` exception, stated fairly: "sometimes a function is meant to modify
data that the caller already owns, for example to re-use a buffer" —
`fn read(&mut self, buf: &mut [u8]) -> io::Result<usize>` fills a buffer the
caller allocated and keeps alive across many reads, which no return type does as
well. The distinction from `word_stats`: there the `&mut` data is the caller's
own long-lived resource being written, not a scratch variable the callee forced
into existence to smuggle a result out.

## Related

- [return-intermediate-results](return-intermediate-results.md) — same chapter's instinct one step further:
  when the return grows, include the index or remainder callers plausibly want
- [mutate-through-mut-references](mutate-through-mut-references.md) — the mirror case where `&mut` is right:
  mutation as the goal, not as a side effect
- [let-callers-own-allocations](let-callers-own-allocations.md) — the sanctioned out-parameter in use: fill
  the caller's buffer rather than allocate inside

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- api-guidelines — src/predictability.md (C-NO-OUT): "functions do not take
  out-parameters"; prefer `fn foo() -> (Bar, Bar)` over
  `fn foo(output: &mut Bar) -> Bar`; "compound return types like tuples and
  structs are efficiently compiled and do not require heap allocation"; the
  primary exception — a function meant to modify data the caller already owns,
  e.g. buffer reuse in `fn read(&mut self, buf: &mut [u8]) -> io::Result<usize>`
