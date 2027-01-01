# Widen with `From`, narrow with `TryFrom`, spend `as` only when proven

> TL;DR: `From` cannot compile if a widening would lose bits; `TryFrom`
> makes narrowing fail loudly with a concrete `Result`; `as` stays only
> where the code proves the range or truncation is the intent.

## Use when / avoid when

Use when:

- Widening: `u32::from(x)` is lossless by construction, while `as`
  looks identical for the lossy narrowing you did not mean.
- Narrowing external values: `u8::try_from(n)?` errors at the
  boundary; `n as u8` turns 300 into 44 with no panic and no trace.
- Writing your own fallible conversion: implement `TryFrom` with a
  concrete `Error` so callers get `.try_into()?` — not a bespoke fn
  returning `String`.

Avoid when:

- Casting pointers or `usize` ↔ pointer-sized ints: `as` is the tool,
  keep the intent comment.
- Float → int after an explicit range check above it: `as` is fine
  once `is_nan` and the bounds are proven in code.
- Arithmetic is the real question: overflow mode (`checked_`,
  `saturating_`, `wrapping_`) is separate — see
  [name-overflow-behavior-explicitly](../idioms/name-overflow-behavior-explicitly.md).

## Idiomatic

```rust
#[derive(Debug)]
struct Port(u16);

// Explicit failure; the blanket impl hands callers `.try_into()?` free.
impl TryFrom<u32> for Port {
    type Error = std::num::TryFromIntError;

    fn try_from(value: u32) -> Result<Self, Self::Error> {
        Ok(Port(u16::try_from(value)?))
    }
}

fn widen(x: u8) -> u32 {
    u32::from(x) // From would not compile if bits could be lost
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tryfrom_versus_as() {
        assert_eq!(300_u32 as u8, 44); // 300 % 256: silent truncation
        assert!(Port::try_from(70_000_u32).is_err());
        assert!(matches!(Port::try_from(8080_u32), Ok(Port(8080))));
    }
}
```

## Non-idiomatic

```rust
struct Port(u16);

fn narrow(x: u32) -> u8 {
    x as u8 // 300 arrives as 44: no panic, no error, review-invisible
}

fn to_index(f: f64) -> usize {
    f as usize // NaN lands on 0; out-of-range saturates
}

// Bespoke conversion: no `.try_into()`, String error nobody can match.
fn port_from_u32(n: u32) -> Result<Port, String> {
    if n > u16::MAX as u32 {
        return Err(format!("port {n} out of range"));
    }
    Ok(Port(n as u16))
}
```

Worse: `as` is a decision the compiler may not argue with — narrowing
wraps modulo the target width, float→int maps `NaN` to `0` — so the
bug surfaces as wrong data, never a crash at the faulty line.
`From`/`TryFrom` ask the type system instead: only lossless compiles,
the rest returns a `Result` that composes with `?`.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `num-cast-try-from`,
  `conv-tryfrom-fallible` — https://github.com/leonardomso/rust-skills
- std::convert module docs — https://doc.rust-lang.org/std/convert/index.html
