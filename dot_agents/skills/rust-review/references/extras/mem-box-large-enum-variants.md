# Box the outlier variant so the whole enum stays small

> TL;DR: an enum is as large as its biggest variant — put the outlier's
> payload behind a `Box` and every value, including the cheap variants,
> shrinks; measure `size_of` before and after instead of guessing.

## Use when / avoid when

Use when:

- One variant dwarfs the rest (a buffer, a parsed body, an AST node) and
  the enum is stored in collections, passed by value, or embedded in hot
  futures — the box converts per-value waste into one allocation on the
  path that already pays to build the payload.
- Clippy's default-on `large_enum_variant` fires: it measured the
  difference, you only have to decide it matters.

Avoid when:

- Variant sizes are similar or the largest is small (< ~64 bytes): the
  tag plus a pointer is not worth an allocation.
- Every construction is hot and the payload is always built: profile the
  allocation before reflex-boxing.
- The variant is recursive: boxing there is not a perf choice but a
  compile requirement ([box-recursive-types](../idioms/box-recursive-types.md)).

## Idiomatic

```rust
use std::mem::size_of;

struct Frame {
    pixels: [u8; 1024],
    width: u32,
    height: u32,
}

enum Message {
    Quit,
    Move { x: i32, y: i32 },
    Text(String),
    // The outlier pays for its own heap block; the enum does not.
    Frame(Box<Frame>),
}

#[cfg(test)]
mod tests {
    use super::*;

    // Measure before and after: String was the largest unboxed payload,
    // so the tag plus 24 bytes is the budget.
    #[test]
    fn enum_stays_small() {
        assert!(size_of::<Message>() <= 32);
    }
}
```

## Non-idiomatic

```rust
enum Message {
    Quit,
    Move {
        x: i32,
        y: i32,
    },
    Text(String),
    // One 1 KiB variant, and every Quit, Move, and Text pays for it.
    Frame {
        pixels: [u8; 1024],
        width: u32,
        height: u32,
    },
}
```

Worse: `size_of::<Message>()` here is roughly 1 KiB, so a
`Vec<Message>` of a thousand `Quit`s reserves about a megabyte instead
of thirty-two kilobytes; every move or swap of a `Message` memcpys the
outlier's footprint, and iteration blows the cache for values that
carry no payload at all. Boxed matching costs nothing to write —
`Message::Frame(frame)` binds a `Box<Frame>` and field access
auto-derefs — so the only real cost is the single allocation on the
variant that was never cheap anyway.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `mem-box-large-variant` — https://github.com/leonardomso/rust-skills
- clippy lint `large_enum_variant` — https://rust-lang.github.io/rust-clippy/master/index.html#large_enum_variant
