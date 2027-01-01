# Profile under a realistic workload before optimizing

> TL;DR: hotspot intuition is wrong often enough to ignore — profile a
> realistic load, change only the measured hotspot, and wrap benchmark
> inputs and results in `std::hint::black_box` so LLVM cannot delete
> the work you meant to time.

## Use when / avoid when

Use when:

- Something feels slow: `cargo flamegraph --bin app` (or `perf
  record`) under realistic load, change the widest bar, re-measure
  before touching anything else.
- Writing or reviewing a criterion benchmark: `black_box` the inputs
  (no constant folding) and the result (no dead-code elimination), or
  the benchmark times an empty loop.

Avoid when:

- Nothing is slow yet — the simple version is right; algorithm and
  data-structure changes outrank low-level tuning anyway.
- The bottleneck is I/O or lock contention; once the hotspot is real
  code, pair it with [perf-release-profile](perf-release-profile.md).

## Idiomatic

```rust
use criterion::{Criterion, criterion_group, criterion_main};
use std::hint::black_box;

#[derive(Clone)]
struct Item(u64);

fn expensive(item: &Item) -> u64 {
    (0..item.0).sum()
}

fn process(items: &[Item]) -> Vec<u64> {
    let copied = items.to_vec();
    copied.iter().map(expensive).collect()
}

fn bench_process(c: &mut Criterion) {
    let items = vec![Item(1_000); 256];
    // black_box on the input blocks constant folding, on the output
    // blocks dead-code elimination.
    c.bench_function("process", |b| {
        b.iter(|| black_box(process(black_box(&items))));
    });
}

criterion_group!(benches, bench_process);
criterion_main!(benches);
```

## Non-idiomatic

```rust
use criterion::{Criterion, criterion_group, criterion_main};

fn expensive(n: u64) -> u64 {
    (0..n).sum()
}

fn bench_expensive(c: &mut Criterion) {
    // Chosen by guesswork; no profile was ever taken.
    c.bench_function("expensive", |b| {
        b.iter(|| {
            let result = expensive(42);
            // `result` is never observed, so LLVM deletes the call and
            // the loop times nothing but its own counter.
        })
    });
}

criterion_group!(benches, bench_expensive);
criterion_main!(benches);
```

Worse: without the barrier the benchmark cheerfully reports nanoseconds
for work that never ran — and the "optimization" targeted a `clone` a
profile would have exonerated. Record measured numbers next to any
optimization that survives, so it reads as data, not folklore.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `perf-profile-first`,
  `perf-black-box-bench` — https://github.com/leonardomso/rust-skills
- Rust Performance Book, measuring performance — https://nnethercote.github.io/perf-book/measuring.html
