# Reuse collection allocations instead of reallocating in loops

> TL;DR: reserve up front with `with_capacity`, clear-and-reuse a
> scratch buffer across iterations, refill with `extend`, `drain`, and
> `clone_from`, and `shrink_to_fit` once after the last push.

## Use when / avoid when

Use when:

- Final size known: `Vec::with_capacity(n)` (or `collect()` over an
  honest `size_hint`) allocates once, not ~log₂ n times.
- A loop builds a temporary each round: hoist it above the loop and
  `clear()` per iteration, keeping capacity already paid for.
- Refilling wholesale: `dst.extend(src.drain(..))` moves elements
  while both keep capacity; `clone_from` refills in place instead of
  dropping and reallocating.
- Push-built collection that lives on: `shrink_to_fit()` once after
  the last push returns the up-to-2× geometric slack.

Avoid when:

- Ownership must move to a new holder or thread — a fresh `Vec` per
  owner is the point, not waste.
- The buffer is tiny, or growth continues after the shrink: it
  reallocates, so in a loop that is churn, not savings.

## Idiomatic

```rust
struct Row {
    cells: Vec<u32>,
}

fn aggregate(values: &[u32]) -> u64 {
    values.iter().map(|&v| u64::from(v)).sum()
}

fn process_rows(rows: &[Row]) -> Vec<u64> {
    let mut results = Vec::with_capacity(rows.len());
    let mut scratch: Vec<u32> = Vec::new();
    for row in rows {
        scratch.clear();
        scratch.extend(row.cells.iter().copied().filter(|v| *v > 1));
        results.push(aggregate(&scratch));
    }
    // Lives on after the last push: release the geometric slack once.
    results.shrink_to_fit();
    results
}

fn refresh_cache(latest: &Vec<String>, cache: &mut Vec<String>) {
    // clone_from refills in place; `*cache = latest.clone()` reallocates.
    cache.clone_from(latest);
}
```

## Non-idiomatic

```rust
struct Row {
    cells: Vec<u32>,
}

fn process_rows(rows: &[Row]) -> Vec<u64> {
    let mut results = Vec::new();
    for row in rows {
        // Fresh Vec per round: allocate, relearn growth, then free.
        let scratch: Vec<u32> = row.cells.iter().copied().filter(|v| *v > 1).collect();
        results.push(scratch.iter().sum::<u32>() as u64);
    }
    results
}
```

Worse: malloc, growth reallocs, and free run every iteration and none
of it survives to the next round — the growth schedule is relearned
each time; `perf` shows `malloc`/`memcpy` where the code shows logic.

| Operation | Elements | Capacity |
|---|---|---|
| `clear()` | dropped | kept |
| `drain(..)` | moved out | kept |
| `clone_from(&src)` | overwritten | reused |

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `mem-with-capacity`,
  `mem-reuse-collections`, `perf-drain-reuse`, `mem-clone-from`,
  `perf-extend-batch`, `mem-shrink-to-fit` — https://github.com/leonardomso/rust-skills
- Rust Performance Book, minimizing allocations — https://nnethercote.github.io/perf-book/minimizing-allocations.html
