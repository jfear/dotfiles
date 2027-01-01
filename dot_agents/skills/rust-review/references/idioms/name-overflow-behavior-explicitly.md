<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/name-overflow-behavior-explicitly.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Name the overflow behavior explicitly with `checked_`, `saturating_`, or `wrapping_`

> TL;DR: where an operand can exceed the type's range, pick the semantics —
> `checked_` returns `Option`, `saturating_` clamps, `wrapping_` wraps — because
> a bare operator panics in debug builds and silently wraps in release.

## Use when / avoid when

Use when:

- An operand comes from outside the function (user input, network, accumulated
  totals) and overflow is a domain condition to report: `checked_add` /
  `checked_sub` return `Option`, and `None` is the error as a value.
- Clamping is the meaning: scores, percentages, and counters that top out rather
  than roll over use `saturating_add` / `saturating_sub`.
- Wraparound *is* the specification: hashes, checksums, PRNGs, and circular
  indices use `wrapping_add` / `wrapping_mul`, which also documents the intent.

Avoid when:

- Overflow is impossible by construction — small bounded loop counters, bit
  twiddling, constant-folded bounds: plain `+` and `-` stay readable.
- You are about to `unwrap()` a `checked_` result unconditionally: that
  reinstates the debug panic unless the no-overflow argument is shown nearby
  ([unwrap-in-tiny-scopes](unwrap-in-tiny-scopes.md)).

## Idiomatic

```rust,run
#[derive(Debug, PartialEq)]
struct Amount(u16);

/// Over-refunding is a domain error, not a wrap: `checked_sub` says so.
fn refund(balance: Amount, amount: Amount) -> Option<Amount> {
    balance
        .0
        .checked_sub(amount.0)
        .map(Amount)
}

/// Experience tops out at the scale's maximum instead of rolling over.
fn add_xp(level: u8, gained: u8) -> u8 {
    level.saturating_add(gained)
}

/// A checksum is defined modulo 2^8; the wrap is the specification.
fn checksum_fold(checksum: u8, byte: u8) -> u8 {
    checksum.wrapping_add(byte)
}

fn main() {
    assert_eq!(refund(Amount(90), Amount(80)), Some(Amount(10)));
    assert_eq!(refund(Amount(50), Amount(80)), None);

    assert_eq!(add_xp(200, 100), 255);

    assert_eq!(checksum_fold(200, 100), 44);

    // Where overflow cannot happen, the plain operator stays.
    let mut total = 0u32;
    for lines in [3u32, 4, 5] {
        total += lines;
    }
    assert_eq!(total, 12);

    println!("checked: None, saturating: 255, wrapping: 44");
}
```

Each method states its overflow semantics in its name, so the behavior is the
same in debug and release: `None` on over-refund, `255` at the cap, `44` for
`300 mod 256`. The cheat sheet's advice for a panicking addition is exactly this
— "Consider `checked_`, `wrapping_`, … instead" — the chosen variant *pins* the
behavior instead of leaving it to the build profile.

## Non-idiomatic

```rust
/// One subtraction, two profiles: this panics in a debug build and
/// silently wraps in a release build.
fn withdraw(balance: u16, amount: u16) -> u16 {
    balance - amount
}

fn main() {
    // The amount is opaque to the compiler, so no constant folding catches
    // the over-spend; a literal `50u16 - 100u16` would already be a compile
    // error. Only runtime values get to ship this fork.
    let amount = std::env::args().count() as u16 * 50;
    println!("remaining balance: {}", withdraw(50, amount));
}
```

Worse: the bare `-` means two different programs. The cheat sheet's Arithmetic
Pitfalls table spells out the split — `200_u8 + _200` (a leading `_` marks a
compiler-opaque value) panics in a debug build but yields `144` in release ("In
release mode this will overflow"), and `-128_i8 * _1neg` overflows back to
`-128`; only fully constant expressions (its `-128_i8 * -1` row) are caught at
compile time, and here the operands are runtime values, so the divergence ships.
Debug and CI see a panic; release sees `65486` (`50 - 100` wrapped in `u16`)
credited from an overdraft. Branching on `#[cfg(debug_assertions)]` is not the
fix either — the question is not which profile ran but what overflow *should
mean*, and only `checked_`, `saturating_`, or `wrapping_` answers it.

## Related

- [panic-only-unrecoverable](panic-only-unrecoverable.md) — the debug-mode overflow panic is a broken
  invariant, not a recovery plan; a plausible overflow belongs in the `Result`
- [unwrap-in-tiny-scopes](unwrap-in-tiny-scopes.md) — an unexplained `unwrap()` on a `checked_` result
  re-creates the bare-operator panic with extra steps
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — `Amount(u16)` above:
  naming the unit narrows which ranges a value can honestly reach

## Sources

Upstream: <https://github.com/ralfbiedert/cheats.rs>

- cheats.rs — content/\_index.md (Basic Types, "Arithmetic Pitfalls"):
  `200_u8 + _200` panics in a debug build (`d`) and gives `144` in release
  (`r`), with the note "Consider `checked_`, `wrapping_`, … instead" linking
  `checked_add`; `-128_i8 * _1neg` overflows back to `-128` in release, while
  the constant expression `-128_i8 * -1` is a compile error; footnotes define
  `_100` as a compiler-opaque value and `d`/`r` as debug/release builds
