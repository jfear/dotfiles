# Build uninitialized memory with `MaybeUninit`, never `mem::uninitialized`

> TL;DR: `mem::uninitialized()` and `mem::zeroed()` fabricate `bool`,
> `&T`, `char`, `NonZero*`, and enum values from arbitrary bits — UB on
> birth. `MaybeUninit<T>` means "may not hold a `T` yet"; `assume_init`
> is sound only once a provable path initialized every byte.

## Use when / avoid when

Use when:

- Preparing a buffer for an FFI call or in-place construction: write
  each slot through `MaybeUninit`, then commit once, deliberately.
- Filling `Vec` spare capacity: `spare_capacity_mut()` yields
  `&mut [MaybeUninit<T>]`; `set_len` counts exactly what you wrote.
- Arrays of a non-`Copy` type: `[const { MaybeUninit::uninit() }; N]`
  works for any `T`; commit the fully written array via
  `MaybeUninit::<[T; N]>::from` + `assume_init` (since Rust 1.95).

Avoid when:

- A safe spelling costs the same: `vec![0u8; n]` zeroes a buffer with
  no `unsafe` at all.
- The write/commit sequences would scatter: they belong in the minimal
  module that upholds the invariants
  ([contain-unsafe-in-minimal-module](../idioms/contain-unsafe-in-minimal-module.md)).

## Idiomatic

```rust
use std::mem::MaybeUninit;

/// A zeroed array with no `Default` bound: every slot is written
/// through `MaybeUninit` before the array is committed.
pub fn zeroed_array<const N: usize>() -> [u8; N] {
    let mut buf: [MaybeUninit<u8>; N] = [const { MaybeUninit::uninit() }; N];
    for slot in &mut buf {
        slot.write(0);
    }
    // SAFETY: the loop initialized every element.
    unsafe { MaybeUninit::<[u8; N]>::from(buf).assume_init() }
}

/// Appends `extra` zero bytes: write spare capacity, extend the length
/// by exactly the number written.
pub fn push_zeros(buf: &mut Vec<u8>, extra: usize) {
    buf.reserve(extra);
    for slot in buf.spare_capacity_mut().iter_mut().take(extra) {
        slot.write(0);
    }
    // SAFETY: exactly `extra` new elements were initialized.
    unsafe { buf.set_len(buf.len() + extra) };
}

fn main() {
    assert_eq!(zeroed_array::<4>(), [0; 4]);
    let mut buf = vec![1u8];
    push_zeros(&mut buf, 2);
    assert_eq!(buf, [1, 0, 0]);
}
```

## Non-idiomatic

```rust
use std::mem;

// UB before a single instruction runs: `bool` admits exactly the bit
// patterns 0 and 1; uninitialized memory promises neither.
pub fn stale_flag() -> bool {
    unsafe { mem::uninitialized() }
}

// Zero is not a valid `&u32` either: references are non-null by
// invariant, so this manufactures the invalid value on purpose.
pub fn phantom_ref() -> &'static u32 {
    unsafe { mem::zeroed() }
}
```

Worse, neither misbehaves reliably: the optimizer may assume
`stale_flag` returned a valid `bool` and delete the branches that would
have caught the garbage — hence the 1.39 deprecation, and no safe
mechanical migration that keeps the same zeroing behavior. The `// SAFETY:` comment above `assume_init` follows
[document-unsafe-preconditions](../idioms/document-unsafe-preconditions.md): name the write path that initialized every byte.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `unsafe-maybeuninit` — https://github.com/leonardomso/rust-skills
- std `mem::MaybeUninit` — https://doc.rust-lang.org/std/mem/struct.MaybeUninit.html
