# Give CPU-bound data-parallel work to rayon's `par_iter`, and IO-bound work elsewhere

> TL;DR: turning `.iter()` into `.par_iter()` is a one-word change that puts
> a work-stealing pool behind map/filter/reduce chains — but rayon threads
> are made for computation; blocking IO on them starves the pool, so IO-bound
> concurrency belongs to async.

## Use when / avoid when

Use when:

- A large collection (`Vec`, slice, hash map) is transformed, filtered,
  sorted, or folded with per-element CPU work that dwarfs dispatch overhead —
  image pixels, parsing batches, numeric kernels.
- The adapter chain composes on stable iterator semantics: `par_iter`,
  `par_iter_mut`, `par_sort_unstable_by`, `reduce`, `collect` all have
  sequential counterparts, so the change stays reviewable.
- You want load balancing without writing chunking code: rayon splits,
  steals, and merges work automatically (tune granularity with
  `with_min_len`/`with_max_len` only after measuring).

Avoid when:

- The per-element work blocks — file/socket reads, sleep, sync drivers:
  rayon threads then idle together; use async, or one
  `spawn_blocking` ([async-spawn-blocking](async-spawn-blocking.md)) around
  rayon for pure computation.
- The collection is small or the per-element work is tens of nanoseconds —
  dispatch overhead can make `par_iter` slower than plain `iter`; profile.
- Elements need a shared mutable accumulator — that serializes on a mutex
  and erases the win; restructure as map-then-reduce instead.

## Idiomatic

```rust
use rayon::prelude::*;

fn sum_of_squares(data: &[f64]) -> f64 {
    data.par_iter().map(|x| x * x).sum()
}

fn normalize(data: &mut [f64]) {
    let max = data.par_iter().copied().reduce(f64::NEG_INFINITY, f64::max);
    data.par_iter_mut().for_each(|x| *x /= max);
}

fn keep_positive(data: &[f64]) -> Vec<f64> {
    data.par_iter().copied().filter(|&x| x > 0.0).collect()
}
```

## Non-idiomatic

```rust
use rayon::prelude::*;

// Wasted cores: a CPU-bound fold stays single-threaded.
fn sum_of_squares(data: &[f64]) -> f64 {
    data.iter().map(|x| x * x).sum()
}

// Misused cores: rayon workers parked on file reads, results collected
// through one contended Mutex.
fn load_all(paths: &[std::path::PathBuf]) -> Vec<String> {
    let acc = std::sync::Mutex::new(Vec::new());
    paths.par_iter().for_each(|p| {
        let text = std::fs::read_to_string(p).unwrap();
        acc.lock().unwrap().push(text);
    });
    acc.into_inner().unwrap()
}
```

Worse, in two directions: the sequential fold leaves every core but one idle
on work that splits perfectly, while the IO example turns rayon's strength
against it — workers block on syscalls (the pool cannot steal around a
thread stuck in the kernel) and the shared `Mutex` re-serializes what the
parallel iterator just decentralized. The `par_iter` version above keeps
each element's result in the pipeline and lets rayon's reduce merge
partials, which is the shape the scheduler is built for.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `conc-rayon-par-iter` — https://github.com/leonardomso/rust-skills
- rayon tutorial (when parallelism pays) — https://rayon.rs/basics/
