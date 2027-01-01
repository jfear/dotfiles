# Keep the logic in lib.rs; main.rs and src/bin/ are thin glue

> TL;DR: Integration tests under `tests/` can import the library crate
> and nothing from a binary crate — logic living in `main.rs` is
> untestable without spawning the process. `lib.rs` exports the types
> and a `run()`; `main.rs` parses arguments and delegates; extra
> executables go in `src/bin/`, where each file becomes a target named
> after itself with no `[[bin]]` stanza.

## Use when / avoid when

Use when:

- Structuring any binary beyond a throwaway script: config, domain,
  and handlers in library modules; `main.rs` at parse-args-and-call-`run`.
- Shipping several related executables: `src/bin/server.rs`,
  `src/bin/cli.rs` over one shared library, run with
  `cargo run --bin server`; a binary needing its own modules lives at
  `src/bin/server/main.rs`. Set `default-run` when several candidates
  would make a bare `cargo run` ambiguous.

Avoid when:

- A genuinely one-shot script — the split is ceremony for code that
  will never be tested or reused.
- Library-only crates: there is no binary to thin down.

## Idiomatic

```rust,ignore
// src/lib.rs — the crate that tests and every binary import.
pub mod config;
pub mod handlers;

pub use config::Config;

pub fn run(config: Config) -> anyhow::Result<()> {
    let db = handlers::connect(&config)?;
    handlers::serve(&db)
}
```

```rust,ignore
// src/main.rs — thin glue: parse, initialize, delegate. Everything
// with real logic is reachable from tests/.
use my_app::{Config, run};

fn main() -> anyhow::Result<()> {
    let config = Config::from_env()?;
    run(config)
}
```

```rust,ignore
// src/bin/migrate.rs — a second executable sharing the same library;
// auto-discovered and named after the file, no Cargo.toml entry.
use my_app::Config;
use my_app::handlers;

fn main() -> anyhow::Result<()> {
    let config = Config::from_file("app.toml")?;
    handlers::migrate(&config)
}
```

```rust,ignore
// tests/integration.rs — only possible because the logic lives in
// the library crate.
use my_app::{Config, run};

#[test]
fn run_succeeds_with_a_test_config() {
    assert!(run(Config::for_tests()).is_ok());
}
```

## Non-idiomatic

```rust,ignore
// src/main.rs — everything in the binary: config, database,
// handlers. tests/integration.rs cannot import any of it (pub grants
// nothing in a bin crate), so exercising this code means spawning the
// process and scraping its output.
fn main() {
    let config = load_config();
    serve(&connect(&config));
}

fn load_config() -> Config {
    Config
}

fn connect(_config: &Config) -> Db {
    Db
}

fn serve(_db: &Db) {}

struct Config;
struct Db;
```

Worse: the cost compounds. Untestable-by-import logic gets no
integration coverage, so bugs surface only end-to-end; and the moment
a second executable appears there is no library to share — either
`[[bin]]` stanzas multiply or the logic gets copy-pasted. The split
is nearly free on day one and load-bearing by month three.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `proj-lib-main-split`, `proj-bin-dir` — https://github.com/leonardomso/rust-skills
- The Cargo Book, targets — https://doc.rust-lang.org/cargo/reference/cargo-targets.html
