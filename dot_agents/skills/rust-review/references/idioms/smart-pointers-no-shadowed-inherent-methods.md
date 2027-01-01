<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/smart-pointers-no-shadowed-inherent-methods.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Give smart pointers no inherent methods that `Deref` would shadow

> TL;DR: an inherent method (defined on the type itself, not in a trait impl)
> whose name matches a `Deref`-target method silently wins method resolution —
> the call compiles and does something the reader did not intend; name pointer
> capabilities uniquely, or make them associated functions taking the pointer by
> value, like `Box::into_raw`.

## Use when / avoid when

Avoid when:

- You are about to name an inherent method on a `Deref`-implementing wrapper
  with a name the target type already carries — `len`, `clear`, `is_empty`:
  method resolution finds the inherent method on the outer type first, so the
  call compiles, returns the wrapper's meaning, and never warns.
- The new capability came to your hand while writing `impl Wrapper`, where the
  collision with `str::len` or `Vec::len` is invisible — the hazard is created
  by the author, not the caller.

Rename or restructure when:

- The wrapper genuinely needs an operation whose natural name collides: rename
  it to what it means for the pointer (`revision_count`, not `len`), or take the
  pointer by value in an associated function — `Envelope::seal(env)`,
  `Box::into_raw(b)` — so the call site cannot be misread.
- You find both meanings legitimately needed at one call site: that is the
  signal the names, not just the methods, are wrong.
- The type does not implement `Deref` at all: no shadowing exists, though
  api-guidelines' C-DEREF says a non-smart-pointer probably should not have
  implemented `Deref` in the first place ([reserve-deref-for-smart-pointers](reserve-deref-for-smart-pointers.md)).

## Idiomatic

```rust,run
use std::ops::Deref;

struct Envelope(String);

impl Envelope {
    // A capability of the wrapper, named so nothing on `str` or `String`
    // can collide with it.
    fn seal(self) -> String {
        self.0
    }
}

impl Deref for Envelope {
    type Target = String;

    fn deref(&self) -> &String {
        &self.0
    }
}

fn main() {
    let note = Envelope(String::from("memo"));
    // These resolve through Deref to the string: nothing shadows them.
    assert_eq!(note.len(), 4);
    assert_eq!(note.to_uppercase(), "MEMO");
    assert_eq!(note.seal(), "memo");
}
```

## Non-idiomatic

```rust,run
use std::ops::Deref;

struct Envelope(String, usize);

impl Envelope {
    // Same name as `str::len`, different meaning: the revision count.
    fn len(&self) -> usize {
        self.1
    }
}

impl Deref for Envelope {
    type Target = String;

    fn deref(&self) -> &String {
        &self.0
    }
}

fn main() {
    let note = Envelope(String::from("memo"), 7);
    // Reads as "length of the text"; the inherent method wins and answers 7.
    assert_eq!(note.len(), 7);
    // Only bypassing the wrapper reaches the string's own length.
    assert_eq!(note.0.len(), 4);
    assert_eq!(note.to_uppercase(), "MEMO");
}
```

Worse, and the compiler will not tell you: method resolution tries inherent
methods on the receiver's type before candidates reachable through `Deref`, so
`note.len()` silently means `Envelope::len`, while the very next line
`note.to_uppercase()` silently means a `String` method reached through `Deref`.
Both calls are legal, both compile at `-D warnings`, and the call site gives the
reader no way to see which type answered. That unanswerable "which type answered
this call?" moment is precisely the confusion api-guidelines' C-SMART-PTR names:
with an inherent `into_raw` on `Box<T>`, a call like `boxed_str.into_raw()`
could be the box's operation or something reached through the `Deref` impl —
which is why the real `Box::into_raw` is an associated function taking the box
by value, spelling its receiver out at every call. Rename or delete the
colliding method; never make the caller audit method resolution.

## Related

- [reserve-deref-for-smart-pointers](reserve-deref-for-smart-pointers.md) — C-DEREF restricts `Deref` to smart
  pointers; this rule governs what those smart pointers may then be called
- [implement-deref-to-expose-borrowed-view](implement-deref-to-expose-borrowed-view.md) — the disciplined `Deref` whose
  convenience is exactly what a shadowed name corrupts: target methods stay
  visible through the wrapper
- [prefer-methods-over-free-functions](prefer-methods-over-free-functions.md) — C-METHOD's sibling in
  predictability.md; `into_raw`-style associated functions are the exception the
  shadowing hazard forces on methods-preference

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- api-guidelines — src/predictability.md (C-SMART-PTR): "smart pointers do not
  add inherent methods"; `Box::into_raw` "is defined the way it is" for this
  reason; an inherent `into_raw` would leave the call site confused about
  whether the method is on `Box<T>` or on `T`, next to the unambiguous
  `boxed_str.chars()` reached through the `Deref` impl
