<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/split-large-structs-for-independent-borrows.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Compose a large struct of sub-structs so fields borrow independently

> TL;DR: group a big struct's fields into named sub-structs and let helpers take
> the sub-struct they need, so an outstanding borrow on one part no longer
> blocks reads and writes of the rest.

## Use when / avoid when

Use when:

- A struct has grown many fields and helpers take `&Database` (or `&self`) — an
  existing borrow on one field now conflicts with reading or printing the
  others.
- A subset of fields always travels together and could answer questions on its
  own — decomposition reveals that smaller unit of functionality.
- Two operations must cooperate but each needs "the struct" at the same time.

Avoid when:

- The conflict lives only in one helper's signature — pass the specific fields;
  the borrow checker already borrows disjoint fields of a flat struct
  independently (`db.timeout` never conflicts with `db.connection_string`).
- The extracted structs would not be meaningful concepts — you gain verbosity
  and a worse design; the patterns book calls that a code smell pointing at a
  deeper refactor.
- The real problem is read/write ordering inside one method, not which fields
  sit in the struct.

## Idiomatic

```rust,run
#[derive(Clone, Copy)]
struct Timeout(u32);

#[derive(Clone, Copy)]
struct PoolSize(u32);

#[derive(Clone)]
struct ConnectionString(String);

struct Database {
    connection_string: ConnectionString,
    timeout: Timeout,
    pool_size: PoolSize,
}

fn print_settings(connection: &ConnectionString, timeout: Timeout, pool: PoolSize) {
    println!(
        "connect {}, timeout {}s, pool {}",
        connection.0, timeout.0, pool.0
    );
}

fn main() {
    let mut db = Database {
        connection_string: ConnectionString(String::from("db.example.invalid")),
        timeout: Timeout(30),
        pool_size: PoolSize(100),
    };
    let conn = &mut db.connection_string;
    print_settings(conn, db.timeout, db.pool_size);
    *conn = ConnectionString(String::from("db.example.invalid"));
    assert_eq!(conn.0, "db.example.invalid");
}
```

`Database`, decomposed: each field is now a named type, so `print_settings`
takes the pieces it prints instead of the whole struct. The live
`&mut db.connection_string` no longer conflicts — the borrow checker sees
disjoint field paths (`db.connection_string` vs `db.timeout`, `db.pool_size`)
and never borrows all of `db`.

## Non-idiomatic

```rust,ignore
// fails: cannot borrow `db` as immutable because it is also borrowed as mutable
struct Database {
    connection_string: String,
    timeout: u32,
    pool_size: u32,
}

fn print_database(database: &Database) {
    println!("Connection string: {}", database.connection_string);
    println!("Timeout: {}", database.timeout);
    println!("Pool size: {}", database.pool_size);
}

fn main() {
    let mut db = Database {
        connection_string: String::from("initial string"),
        timeout: 30,
        pool_size: 100,
    };
    let connection_string = &mut db.connection_string;
    print_database(&db);
    *connection_string = String::from("new string");
}
```

Worse — this shape cannot compile: `print_database(&db)` borrows the *whole*
struct while a `&mut` into one field is live (E0502). The flat fields could
still borrow independently; what breaks is any helper that takes `&Database`.
Cloning the struct to dodge the error is the other (worse) escape. The pattern
makes the durable fix: compose named sub-structs back into `Database` so helpers
reach for exactly the part they need. The book notes the payoff beyond borrowing
— decomposition "often reveals smaller units of functionality" — and the honest
cost: more verbose code, and a bad design if the split is arbitrary.

## Related

- [phase-split-read-write-borrows](phase-split-read-write-borrows.md) — the same restructure-applied-to-borrows
  move, split by time instead of by structure
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — the sub-structs here
  (`Timeout(u32)`) are newtypes; they pay rent when the unit is a real concept
- [no-self-referential-structs](no-self-referential-structs.md) — another case where the fix is reshaping the
  struct, not fighting the checker
- [avoid-clone-to-satisfy-borrow-checker](avoid-clone-to-satisfy-borrow-checker.md) — the other escape the paragraph
  above names: cloning the whole struct to silence the conflict, at the cost of
  a silently diverging copy

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/patterns/structural/compose-structs.md: the flat `Database`
  where `let connection_string = &mut db.connection_string;` conflicts with
  `print_database(&db)` (E0502); the fix decomposes into `ConnectionString`,
  `Timeout`, `PoolSize` composed back into `Database` and `print_database`
  taking the three structs; the caveats that it adds verbosity and that
  non-abstractions among the smaller structs signal a code smell
