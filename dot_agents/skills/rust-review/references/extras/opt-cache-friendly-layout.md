# Lay hot data out for linear access: SoA, iterator patterns, likely paths

> TL;DR: keep the fields a hot loop reads contiguous (SoA when only a
> subset is hot), iterate with `zip`/`windows`/slice patterns so bounds
> checks vanish without `unsafe`, and shape branches for the predictor
> via early return plus `#[cold]` / `std::hint::cold_path()`.

## Use when / avoid when

Use when:

- A hot loop touches only some fields of a struct array: an L3 miss
  costs 100+ cycles, so the loop pays for `id`/`label` bytes it never
  reads — split hot from cold.
- Indexing in the inner loop: `a.iter().zip(b)`, `windows(k)`,
  `chunks_exact(k)`, or a slice pattern (`let [a, b, rest @ ..]`) give
  LLVM one bound to prove, not one per element, and enable
  vectorization.
- A branch almost always goes one way: early-return the rare case into
  a `#[cold]` fn or mark it `std::hint::cold_path()` (stable 1.95).

Avoid when:

- Access is genuinely random or the loop is not hot: keep the readable
  array-of-structs; layout surgery is for measured loops.
- Tempted by `get_unchecked`: iterators already remove the checks —
  `unsafe` only with a `cargo asm` proof and a `// SAFETY:` note.

## Idiomatic

```rust
// SoA split: the hot loop streams x/vx/y/vy only; cold fields such as
// `ids: Vec<u64>` live in arrays the loop never touches.
struct Bodies {
    x: Vec<f32>,
    y: Vec<f32>,
    vx: Vec<f32>,
    vy: Vec<f32>,
}

fn step(bodies: &mut Bodies, dt: f32) {
    for (x, vx) in bodies.x.iter_mut().zip(&bodies.vx) {
        *x += *vx * dt;
    }
    for (y, vy) in bodies.y.iter_mut().zip(&bodies.vy) {
        *y += *vy * dt;
    }
}

// One length check via slice pattern; the rare short case is hinted.
fn parse_header(data: &[u8]) -> Option<u32> {
    let [version, len_lo, len_hi] = data else {
        std::hint::cold_path();
        return None;
    };
    Some(u32::from(*version) | u32::from(*len_lo) << 8 | u32::from(*len_hi) << 16)
}
```

## Non-idiomatic

```rust
struct Particle {
    position: [f32; 2],
    velocity: [f32; 2],
    id: u64,
    label: String,
}

fn step(particles: &mut [Particle], dt: f32) {
    // Indexed loop: a check per index, no vectorization, and each cache
    // line drags id and label bytes along.
    for i in 0..particles.len() {
        particles[i].position[0] += particles[i].velocity[0] * dt;
        particles[i].position[1] += particles[i].velocity[1] * dt;
    }
}
```

Worse: the stride is `size_of::<Particle>()`, so the prefetcher streams
mostly-unused bytes, and each `particles[i]` rechecks the index and
blocks vectorization. Fix structure before instructions; confirm with
`perf stat -e cache-misses` and the assembly.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `opt-cache-friendly`,
  `opt-bounds-check`, `opt-likely-hint` — https://github.com/leonardomso/rust-skills
- Rust Performance Book, data structures — https://nnethercote.github.io/perf-book/data-structures.html
- Rust Performance Book, bounds checking — https://nnethercote.github.io/perf-book/bounds-checking.html
