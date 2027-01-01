<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/mod-rs-declarations-only.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Keep `mod.rs` to re-exports and declarations; definitions live in the module files

> TL;DR: a `mod.rs` states a module's structure and nothing else — sub-module
> declarations, then re-exports, "no other items"; every definition belongs in
> the file of the module that owns it.

## Use when / avoid when

Apply the rule when:

- You open or author the `mod.rs` of a multi-file module: its job is "declaring
  sub-modules and the current module's interface", and the reader opens one
  "knowing what they'll see" only if that job is all it does.
- You are about to drop a helper function or constant "just here" at the module
  root beside the re-exports — push it down into the sub-module that owns it.
- You choose the layout of a module: the same guide prefers a directory with
  `mod.rs` over a sibling `foo.rs` precisely because the `mod.rs` is a
  predictable, declaration-only place.

The guide's own order and exceptions:

- Declarations first, most public first — `pub mod`, `pub(crate) mod`, `mod` —
  then the use lines, `pub use` before `pub(crate) use`; `#[cfg(...)]`-gated
  items go last, in the same order.
- The rule also holds for `lib.rs`, "with the one exception that a crate's
  `Error` and `Result` types are permitted" there, given their importance.
- A leaf `foo.rs` full of definitions is not covered by this rule at all — leaf
  files are exactly where those definitions belong.

## Idiomatic

```rust
// One file stands in for the module: the outer `net` block is `net/mod.rs`,
// and the inline inner modules stand for its sibling files `net/http.rs` and
// `net/tls.rs`. The idiom is the module's contents, not the filesystem.
mod net {
    // Stands for `net/http.rs` — all the behavior lives here.
    pub mod http {
        const DEFAULT_PORT: u16 = 8443;

        fn with_port(host: &str) -> String {
            if host.contains(':') {
                host.to_string()
            } else {
                format!("{host}:{DEFAULT_PORT}")
            }
        }

        pub fn get(host: &str) -> String {
            format!("GET http://{}", with_port(host))
        }
    }

    // Stands for `net/tls.rs`.
    pub mod tls {
        pub fn handshake() -> &'static str {
            "tls ok"
        }
    }

    // The mod.rs content itself: the interface, nothing else.
    pub use http::get;
    pub use tls::handshake;
}

fn main() {
    assert_eq!(net::handshake(), "tls ok");
    assert_eq!(
        net::get("example.invalid"),
        "GET http://example.invalid:8443"
    );
}
```

## Non-idiomatic

```rust
// The same module with the definitions sitting in the mod.rs position:
// constants, a helper, and even a one-function sub-module crowd the module
// root next to its re-exports.
mod net {
    pub const DEFAULT_PORT: u16 = 8443;

    pub fn with_port(host: &str) -> String {
        if host.contains(':') {
            host.to_string()
        } else {
            format!("{host}:{DEFAULT_PORT}")
        }
    }

    pub mod http {
        pub fn get(host: &str) -> String {
            format!("GET http://{}", super::with_port(host))
        }
    }

    pub use http::get;
}

fn main() {
    assert_eq!(
        net::get("example.invalid"),
        "GET http://example.invalid:8443"
    );
}
```

Worse: the module root now answers three questions at once — which sub-modules
exist, what the module exports, and how a URL gets normalized. The guide names
the failure mode directly: files named `mod.rs` "must only be used to specify
the structure of a project, if definitions are added, they quickly become messy,
ultimately detracting from their core purpose of declaring sub-modules and the
current module's interface", and closes the door with "No other items should be
present." Once one helper lives at the root, the ordering rule — declarations
above re-exports, most public first, gated items last — stops being checkable,
the next contributor adds a second helper, and finding the module's interface
becomes a scroll past behavior. Note the dependency the mess creates in the
other direction too: `http::get` now reaches "up" through `super::with_port`,
coupling a sub-module to whatever its root file happens to hold.

## Related

- [expose-prelude-module](expose-prelude-module.md) — the opt-in version of the same split: a face made
  of pure re-exports, definitions kept elsewhere
- [no-glob-imports](no-glob-imports.md) — the re-export lines list items explicitly rather than
  dumping sub-module namespaces
- [hide-return-representation-behind-newtype-or-impl-trait](hide-return-representation-behind-newtype-or-impl-trait.md) — the same
  instinct one layer up: the interface states promises, construction stays out
  of view

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — src/structural-discipline.md ("How to structure
  `mod.rs`"): `mod.rs` is only for project structure; definitions "quickly
  become messy, ultimately detracting from their core purpose of declaring
  sub-modules and the current module's interface"; a fixed block order —
  `pub mod` / `pub(crate) mod` / `mod` declarations, then `pub use` /
  `pub(crate) use` — "keeping the most public items first", with `#[cfg(...)]`
  items at the end; "No other items should be present"; same rules for `lib.rs`
  except its `Error`/`Result` types
- rust-best-practices — src/structural-discipline.md ("Use `mod.rs` to declare a
  module-root"): `foo/mod.rs` preferred over sibling `foo.rs` because "the
  reader knows what they'll see" when opening a `mod.rs`
