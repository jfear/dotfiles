<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/use-builder-for-complex-construction.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Use a builder when construction has many optional parts, validation, or flavors

> TL;DR: when a constructor would need placeholder arguments or must validate
> before a `T` may exist, accumulate `Option<T>` fields in a builder and let a
> consuming `build()` enforce the invariant.

## Use when / avoid when

Use a builder when:

- You are about to write `Server::new(host, port, None, None, 0)`: Rust
  functions neither overload nor default parameters, so the patterns book
  reaches for builders to prevent "proliferation of constructors", and
  api-guidelines' C-BUILDER rule triggers on exactly these construction inputs —
  a large number of inputs, compound data, optional configuration, or a choice
  between several flavors.
- An invariant must hold before any `T` exists: `build(self) -> Result<T, E>`
  checks it once, at the single point where values are produced —
  Design-Patterns-and-Best-Practices-in-Rust ch5's `ExpressionBuilder::build`
  enforces parenthesis balance and expression shape before handing out an
  `Expression`.
- The struct is expected to grow: the patterns book notes that adding a field
  can update only the builder and leave client code backwards compatible, while
  a positional constructor rewrites every call site.

Skip the builder when:

- The parts are plain data with nothing to enforce: public fields plus
  struct-update syntax — idiomatic-rust-book ch05 ends its fluent-builder crate
  demoing `Bicycle { size: 58, ..bicycle1 }` with no builder at all. The base
  value moves and nothing is validated, which is the price, not a bug, when the
  struct is just data ([config-struct-over-many-params](config-struct-over-many-params.md) is the middle shape
  for parameter packs).
- Construction needs no optional parts and no checks: one associated `new()` is
  honest machinery ([provide-new-associated-constructors](provide-new-associated-constructors.md)).
- The "builder" is a live object callers configure, run, and reconfigure — std's
  `Command` is a builder for `Child` that stays useful in its own right; the
  patterns book says the `T`/`TBuilder` naming is dropped there and the builder
  *is* the API.

## Idiomatic

```rust
use std::path::PathBuf;

struct Server {
    host: String,
    port: u16,
    tls_cert: Option<PathBuf>,
    max_connections: u32,
}

struct ServerBuilder {
    host: Option<String>,
    port: Option<u16>,
    tls_cert: Option<PathBuf>,
    max_connections: u32,
}

impl Server {
    fn builder() -> ServerBuilder {
        ServerBuilder {
            host: None,
            port: None,
            tls_cert: None,
            max_connections: 64,
        }
    }
}

impl ServerBuilder {
    fn host(self, host: &str) -> Self {
        Self {
            host: Some(host.into()),
            ..self
        }
    }

    fn port(self, port: u16) -> Self {
        Self {
            port: Some(port),
            ..self
        }
    }

    fn tls_cert(self, cert: PathBuf) -> Self {
        Self {
            tls_cert: Some(cert),
            ..self
        }
    }

    fn build(self) -> Result<Server, String> {
        let host = self.host.ok_or(String::from("host is required"))?;
        let port = self.port.ok_or(String::from("port is required"))?;
        Ok(Server {
            host,
            port,
            tls_cert: self.tls_cert,
            max_connections: self.max_connections,
        })
    }
}

fn main() -> Result<(), String> {
    let server = Server::builder()
        .host("127.0.0.1")
        .port(8080)
        .tls_cert(PathBuf::from("server.pem"))
        .build()?;
    assert_eq!(server.host, "127.0.0.1");
    assert_eq!(server.port, 8080);
    assert_eq!(server.max_connections, 64);
    assert!(server.tls_cert.is_some());
    assert!(Server::builder().host("127.0.0.1").build().is_err());
    Ok(())
}
```

## Non-idiomatic

```rust
use std::path::PathBuf;

struct Server {
    host: String,
    port: u16,
    tls_cert: Option<PathBuf>,
    max_connections: u32,
}

impl Server {
    fn new(host: &str, port: u16, max_connections: u32) -> Server {
        Server {
            host: host.into(),
            port,
            tls_cert: None,
            max_connections,
        }
    }

    fn new_with_tls(
        host: &str,
        port: u16,
        tls_cert: PathBuf,
        max_connections: u32,
    ) -> Server {
        Server {
            host: host.into(),
            port,
            tls_cert: Some(tls_cert),
            max_connections,
        }
    }
}

fn main() {
    let plain = Server::new("127.0.0.1", 8080, 0);
    let secure = Server::new_with_tls("127.0.0.1", 8443, PathBuf::from("server.pem"), 0);
    assert_eq!(plain.max_connections, 0);
    assert!(secure.tls_cert.is_some());
}
```

Worse: the `0` in both call sites silently means "whatever the server should
use", a fact only the constructor body knows — and here it does not even
translate the sentinel, so a server that accepts zero connections is legal. TLS
forked its own constructor, and each further optional part doubles the `new_*`
family: api-guidelines names this outcome directly ("a large number of distinct
constructors with many arguments each"), and the patterns book's whole
motivation is preventing that proliferation in a language without overloading or
default arguments. Positional `&str`/`PathBuf` arguments are swappable by
accident, and adding a field later breaks every caller — the builder absorbs new
parts behind unchanged call sites.

The other camps, fairly stated: design-patterns-rust teaches the GoF shape and
disqualifies the block above — its README calls fluent chaining "not the
Builder", just a Fluent Interface, because *Builder* there is a shared building
trait with `type OutputType` plus a Director (a separate object that drives the
builder through the recipe; [builder-in-rust](../../../rust-patterns/references/patterns/builder-in-rust.md)): one `construct_sports_car`
recipe fills either a `CarBuilder` or a `CarManualBuilder` and yields different
products. Its due: when one construction recipe must produce several product
kinds, or build steps must travel as trait objects, trait + Director buys
precisely that — and even there `car.rs` accumulates `Option<T>` fields and
consumes them in `build(self)`, so accumulate-then-build is the common skeleton.
The quieter dissenter is idiomatic-rust-book's own ch05: for one-off variants of
an all-public, already-valid struct, struct-update syntax replaces builder
machinery entirely (`Bicycle { size: 58, ..bicycle1 }`), and the book's
commented-out line records the cost — the base is moved. The receiver question
inside the dominant camp, consuming `self` versus `&mut self`, is
[builder-setters-consume-self](builder-setters-consume-self.md).

## Related

- [builder-setters-consume-self](builder-setters-consume-self.md) — the receiver shape of this builder's
  setters, the other live side of the builder-shape debate
- [hide-builder-constructor-behind-type-builder](hide-builder-constructor-behind-type-builder.md) — how callers reach this
  builder: `Server::builder()`, not `ServerBuilder::new()`
- [model-optional-arguments-with-builders-or-options](model-optional-arguments-with-builders-or-options.md) — function arguments
  meet the same optionality question; this is the builder side of that answer
- [config-struct-over-many-params](config-struct-over-many-params.md) — optional parts as one plain `Config`
  struct when no validation is needed
- [provide-new-associated-constructors](provide-new-associated-constructors.md) — construction simple enough to need
  no builder at all
- [scope-mut-to-construction](scope-mut-to-construction.md) — the builder holds the mutable state so the
  caller writes no `let mut`

## Sources

Upstream: <https://github.com/rust-unofficial/patterns> ,
<https://github.com/brndnmtthws/idiomatic-rust-book> ,
<https://github.com/rust-lang/api-guidelines> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>
, <https://github.com/RefactoringGuru/design-patterns-rust>

- patterns — src/patterns/creational/builder.md: `Foo`/`FooBuilder` example
  (`builder()` "will help users to discover the builder"); motivation is many
  constructors or construction with side effects; advantages include preventing
  constructor proliferation and backwards-compatible field additions; discussion
  — Rust's lack of overloading and default values makes builders more common
  than in C++/Java, and a builder useful in its own right
  (`std::process::Command` for `Child`) drops the `T`/`TBuilder` naming
- idiomatic-rust-book — ch05/builder/src/main.rs: `Builder<T>` trait with
  `new()` and consuming `build()`, accumulating `Bicycle` fields;
  ch05/fluent-builder/src/main.rs: the same builder with consuming struct-update
  setters and a chained `main`, ending with `Bicycle { size: 58, ..bicycle1 }`
  as the builder-free one-off variant (base moved — the follow-up `println!` is
  commented out as an error)
- api-guidelines — src/type-safety.md, C-BUILDER: construction complexity (many
  inputs, compound data, optional configuration, several flavors) "can easily
  lead to a large number of distinct constructors with many arguments each";
  introduce `TBuilder` whose constructor takes only required data, configuration
  methods returning `self`, one or more terminal methods
- Design-Patterns-and-Best-Practices-in-Rust — ch5 correct-calculator, file
  `src/builder.rs`: consuming-`self` setters accumulating tokens;
  `build(self) -> Result<Expression, String>` enforces parenthesis balance,
  non-empty tokens, no consecutive operators
- design-patterns-rust — creational/builder/README.md, builders/mod.rs,
  builders/car.rs (counter-position): GoF Builder as
  `trait Builder { type OutputType; ... }` plus `Director`, one recipe
  constructing `Car` or `Manual`; README calls fluent chaining "not the
  Builder"; `CarBuilder` still accumulates `Option<T>` fields and `expect`s
  required parts in `build(self)`
