<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/pattern-match-params-in-body.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Unpack tuple and struct parameters in the body, not the signature

> TL;DR: the signature names the type (`config: ServerConfig`, `a: (f64, f64)`);
> destructure the pieces with a `let` on the first line of the body — which
> fields a call reads is an implementation detail, not part of the contract.

## Use when / avoid when

Use body destructuring when:

- A `fn` takes a config struct or a tuple parameter and the body wants the
  pieces by name: `let ServerConfig { host, port } = config;` costs one line and
  the signature stays a single type name.
- The parameter type is defined elsewhere (std, a dependency, another module): a
  pattern in the signature duplicates a definition held outside the function, so
  a future field change now edits both places.

Leave patterns out when:

- The callable is a closure — the source excludes them explicitly: closures
  serve as small, locally scoped helper functions whose types are inferred, so
  `.map(|(name, score)| ...)` keeps its pattern.
- The body forwards the value onward or reads one field at its use site
  (`config.port`) — nothing is being unpacked, so the rule never triggers.

## Idiomatic

```rust
struct ServerConfig {
    host: String,
    port: u16,
}

struct Server {
    addr: String,
}

impl Server {
    fn new(config: ServerConfig) -> Self {
        let ServerConfig { host, port } = config;
        Self {
            addr: format!("{host}:{port}"),
        }
    }
}

fn midpoint(a: (f64, f64), b: (f64, f64)) -> (f64, f64) {
    let (ax, ay) = a;
    let (bx, by) = b;
    ((ax + bx) / 2.0, (ay + by) / 2.0)
}

fn main() {
    let server = Server::new(ServerConfig {
        host: "127.0.0.1".into(),
        port: 8080,
    });
    assert_eq!(server.addr, "127.0.0.1:8080");
    assert_eq!(midpoint((0.0, 0.0), (2.0, 4.0)), (1.0, 2.0));
    println!("listening on {}", server.addr);
}
```

## Non-idiomatic

```rust
struct ServerConfig {
    host: String,
    port: u16,
}

struct Server {
    addr: String,
}

impl Server {
    fn new(ServerConfig { host, port }: ServerConfig) -> Self {
        Self {
            addr: format!("{host}:{port}"),
        }
    }
}

fn midpoint((ax, ay): (f64, f64), (bx, by): (f64, f64)) -> (f64, f64) {
    ((ax + bx) / 2.0, (ay + by) / 2.0)
}

fn main() {
    let server = Server::new(ServerConfig {
        host: "127.0.0.1".into(),
        port: 8080,
    });
    assert_eq!(server.addr, "127.0.0.1:8080");
    assert_eq!(midpoint((0.0, 0.0), (2.0, 4.0)), (1.0, 2.0));
    println!("identical behavior, louder signature");
}
```

Worse: the blocks compile and pass the same assertions — the difference is
entirely what the signature says.
`fn new(ServerConfig { host, port }: ServerConfig)` recites the struct's field
list inside the contract; the source calls this "extra noise to a function's
signature by duplicating definitions held elsewhere", because whether a
parameter is pattern-matched inside "is not important to the user—it is an
unwelcome implementation detail and should be hidden as such." The field names
belong to the `ServerConfig` definition; echoing them in the signature means a
rename, or a field the constructor will ignore until later, edits the interface
as well as the type. Unpacking on the first line of the body keeps the docs
reading `new(config: ServerConfig)` and localizes the destructuring to the scope
that uses the pieces.

## Related

- [destructure-tuples-not-index](destructure-tuples-not-index.md) — same chapter, sibling discipline: once the
  value is in the body, give its pieces names by pattern, not `.0`/`.1` chains
- [dereference-explicitly-in-patterns](dereference-explicitly-in-patterns.md) — the same source's other pattern rule:
  patterns match structure, value extraction (`*x`) stays visible at the use
  site
- [config-struct-over-many-params](config-struct-over-many-params.md) — why a `ServerConfig` is the parameter in
  the first place; this note decides where its fields get named
- [provide-new-associated-constructors](provide-new-associated-constructors.md) — `Server::new(config)` is the
  constructor shape the source's example unpacks

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — src/pattern-matching-discipline.md ("Pattern-matched
  parameters"): matching in `fn` parameters "adds extra noise to a function's
  signature by duplicating definitions held elsewhere"; unpacking "is not
  important to the user—it is an unwelcome implementation detail"; "If
  parameters are to be unpacked, do this at the first line of a particular
  function"; the `Server::new` do/avoid pair reproduced above; closures excluded
  because they are small, locally scoped helpers whose types are inferred
