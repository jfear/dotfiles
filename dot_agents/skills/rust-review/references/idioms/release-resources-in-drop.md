<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/release-resources-in-drop.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Release resources in `Drop` (RAII guards), not in `finally` blocks or manual release calls

> TL;DR: acquire in the constructor, release in `Drop`; the scope exit — normal,
> early return, or panic — is the only release path you must maintain.

## Use when / avoid when

Use when:

- A resource needs finalisation on every exit path and the exits multiply (early
  `return`, `?`, panic): Rust has no `finally`, so a destructor-bound value is
  the way to say "this runs however the function is left".
- You hand out access to a lock, pooled connection, or transaction: wrap it in a
  guard whose constructor acquires and whose `Drop` releases, so the borrow
  checker also rules out touching the resource after release.
- Cleanup written by hand at each return point risks one path forgetting it —
  the leak in the Non-idiomatic block is exactly that bug.

Avoid when:

- Finalisation must be *guaranteed*: destructors are not (an infinite loop
  before scope exit, a process abort, or a panic while already panicking skips
  them), so absolute-must-run teardown needs an explicit checkpoint instead.
- Teardown can fail or block — expose a `close()` returning `Result` and keep
  `Drop` infallible, see [destructors-never-fail-or-block](destructors-never-fail-or-block.md).
- The resource must go before the end of the enclosing scope: close a `{ }`
  block around the user, do not sprinkle `drop()` calls
  ([avoid-explicit-drop](avoid-explicit-drop.md)).

## Idiomatic

```rust,run
struct Connection(usize);

struct Pool {
    idle: Vec<Connection>,
}

struct PoolGuard<'a> {
    connection: Option<Connection>,
    pool: &'a mut Pool,
}

impl PoolGuard<'_> {
    fn connection(&self) -> &Connection {
        self.connection
            .as_ref()
            .expect("the guard releases the connection in Drop")
    }
}

impl Drop for PoolGuard<'_> {
    fn drop(&mut self) {
        // The only release path: runs on scope exit, early return, and panic.
        if let Some(connection) = self.connection.take() {
            self.pool.idle.push(connection);
        }
    }
}

impl Pool {
    fn new() -> Self {
        Self {
            idle: vec![Connection(1), Connection(2)],
        }
    }

    fn acquire(&mut self) -> Result<PoolGuard<'_>, &'static str> {
        let connection = self.idle.pop().ok_or("pool exhausted")?;
        Ok(PoolGuard {
            connection: Some(connection),
            pool: self,
        })
    }
}

fn work(pool: &mut Pool, fail: bool) -> Result<(), &'static str> {
    let guard = pool.acquire()?;
    let _id = guard.connection().0;
    if fail {
        return Err("mid-work failure"); // the guard's Drop still runs here
    }
    Ok(())
}

fn main() {
    let mut pool = Pool::new();
    {
        let guard = pool.acquire().expect("two idle connections");
        assert_eq!(guard.connection().0, 2); // LIFO: Connection(2) was last in
    }
    assert_eq!(pool.idle.len(), 2);

    assert_eq!(work(&mut pool, true), Err("mid-work failure"));
    assert_eq!(pool.idle.len(), 2);

    println!("released on normal exit and on the error return, with no finally block");
}
```

`PoolGuard` is the RAII shape — resource acquisition is initialization — from
the patterns book: acquisition in `acquire`, finalisation in `Drop`, and — while
the guard lives — the pool is borrowed, so no other path through the pool
compiles; use-after-release is a compile error, not a runtime hazard. Bind the
guard to a name (`let guard = …` or `let _guard = …`): a bare
`let _ = pool.acquire()` drops the guard *immediately*, and the
leading-underscore name silences the unused-variable warning without changing
when the destructor runs. Implementing `Deref` for the guard is optional
ergonomics (how `MutexGuard` lets you call through to the lock's data), not part
of the pattern.

## Non-idiomatic

```rust,run
struct Pool {
    idle: Vec<usize>,
}

impl Pool {
    fn acquire(&mut self) -> Result<usize, &'static str> {
        self.idle.pop().ok_or("pool exhausted")
    }

    fn release(&mut self, id: usize) {
        self.idle.push(id);
    }
}

fn work(pool: &mut Pool, fail: bool) -> Result<(), &'static str> {
    let id = pool.acquire()?;
    println!("using connection {id}");
    if fail {
        return Err("mid-work failure"); // nobody calls release on this path
    }
    pool.release(id);
    Ok(())
}

fn main() {
    let mut pool = Pool { idle: vec![1, 2] };
    assert_eq!(work(&mut pool, false), Ok(()));
    assert_eq!(pool.idle.len(), 2);

    assert_eq!(work(&mut pool, true), Err("mid-work failure"));
    assert_eq!(pool.idle.len(), 1); // the leaked connection proves it

    println!("manual release forgot the error path");
}
```

Worse: every exit path must remember `pool.release(id)`, and the assert shows
the one that didn't — the early return leaks a connection. Nothing in the type
system pairs `acquire` with `release`, so each new `return`, `?`, or `panic!`
reopens the hole, and use-after-release is equally invisible. The same code with
`guard: PoolGuard` instead of `id: usize` cannot leak: releasing is what
dropping *is*.

## Related

- [destructors-never-fail-or-block](destructors-never-fail-or-block.md) — the constraint on what this `Drop` may
  do: infallible and nonblocking, with a `close()` for real teardown errors
- [avoid-explicit-drop](avoid-explicit-drop.md) — the same scope-exit mechanism viewed from the
  caller: end borrows with a block, not a hand-placed `drop()`
- [reserve-deref-for-smart-pointers](reserve-deref-for-smart-pointers.md) — implementing `Deref` on the guard is
  legitimate smart-pointer ergonomics, the misuse is pretending inheritance

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- patterns — src/patterns/behavioural/RAII.md: `MutexGuard` sketch — `lock`
  returns a guard, `Drop` unlocks, `Deref` is only ergonomics; the borrow
  checker keeps references to the resource from outliving the guard
- patterns — src/idioms/dtor-finally.md: no `finally` equivalent; destructors
  run on normal return, `?` early return, and panic unwinding; the finalizer
  must be bound to a `_`-prefixed variable (never bare `_`); not guaranteed to
  run (infinite loop, abort, panic while panicking)
- idiomatic-rust-book — ch04/raii/src/main.rs: std `MutexGuard` held across a
  `Condvar::wait` loop, the lock releasing by itself at scope end
- Design-Patterns-and-Best-Practices-in-Rust — ch12/samsa/src/resources.rs:
  `ConnectionGuard` returns the pooled connection on `Drop` (`Option` plus
  `take`); `TransactionGuard` rolls back unless `commit()` was called
