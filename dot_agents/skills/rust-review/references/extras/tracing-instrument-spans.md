# Instrument entry points with `#[tracing::instrument]`, not println!

> TL;DR: A span carries the request/task context that makes lines from
> concurrent tasks attributable. `#[tracing::instrument]` on public
> async and entry-point functions wraps the *whole future*, so the
> span follows the task across `.await`; `skip` large or sensitive
> args. `println!` has no levels, fields, or spans; `log` adds levels
> but still no spans. Never hold a `span.enter()` guard across an
> `.await` — attach with `.instrument(span)`.

## Use when / avoid when

Use when:

- Instrumenting boundaries, not lines: HTTP handlers, spawned jobs,
  public API functions. Spans nest automatically, so a child records
  its parent's context and traces become waterfalls.
- Async especially: `#[instrument]` wraps the future internally, the
  correct attach mechanism when a task can resume on any worker
  thread; manual spans must use `.instrument(span)` the same way.
- `skip(pool, buf)` for arguments that are large, non-`Debug`, or
  sensitive; `fields(user.id = user_id)` to name what to capture.

Avoid when:

- Tiny synchronous helpers whose span costs more than the work.
- `let _guard = span.enter()` around anything that awaits — it is a
  thread-local entry guard, and tasks move between threads.
- Auto-capturing arguments that hold sensitive data: see
  [obs-no-secrets-in-logs.md](obs-no-secrets-in-logs.md).

| Mechanism | Levels | Structured fields | Spans across `.await` |
|---|---|---|---|
| `println!` | no | no | no |
| `log` | yes | no | no |
| `tracing` | yes | yes | yes |

## Idiomatic

```rust
use tracing::{Instrument, info, info_span, instrument};

// #[instrument] captures the named fields and wraps the whole
// future, so the span follows the task across every await point.
#[instrument(skip(pool), fields(user.id = user_id))]
async fn fetch_user(user_id: u64, pool: &Pool) -> Result<String, ()> {
    let name = lookup(user_id).await?;
    info!(name = %name, "user loaded");
    Ok(name)
}

// Manual span, correct async attach: the future carries the span.
async fn process_job(job_id: u64) {
    let span = info_span!("process_job", job.id = job_id);
    async {
        info!("job started");
    }
    .instrument(span)
    .await;
}

struct Pool;

async fn lookup(_user_id: u64) -> Result<String, ()> {
    Ok("ada".to_string())
}
```

## Non-idiomatic

```rust
use tracing::{Level, span};

async fn fetch_user(user_id: u64) -> Result<String, ()> {
    let span = span!(Level::INFO, "fetch_user", user_id);
    let _guard = span.enter(); // a thread-local entry point...
    // ...held across this await: when the executor resumes the task
    // on another worker, the guard is on the wrong thread and the
    // span context is lost or attached to unrelated work.
    lookup(user_id).await
}

async fn lookup(_user_id: u64) -> Result<String, ()> {
    println!("lookup done"); // unconditional stdout, nothing to filter
    Ok(String::new())
}
```

Worse: with concurrent tasks, uncorrelated lines make "which request
produced this?" unanswerable, and the guard-across-`.await` bug is
the same family as holding a `MutexGuard` across an await — an RAII
guard assumes the thread never moves. Field shape:
[obs-structured-fields.md](obs-structured-fields.md); who may
install the subscriber: [obs-library-facade.md](obs-library-facade.md).

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `obs-instrument-spans`, `obs-tracing-over-log` — https://github.com/leonardomso/rust-skills
