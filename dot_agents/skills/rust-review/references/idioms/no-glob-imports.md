<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/no-glob-imports.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Import items explicitly — never `use path::*`

> TL;DR: no glob imports (`use path::*`) of crates, ordinary modules, or enum
> variants — only two things are built to be globbed: `super` inside a test
> module and a curated `prelude` designed for the purpose; every other glob
> hides which names the file needs, so a dependency update breaks the build with
> errors pointing nowhere or name clashes — rename a long enum name locally
> (`use SomeEnum as Se`) instead of globbing its variants.

## Use when / avoid when

Import explicitly when:

- You depend on crates you do not control: when an update *removes* an item, the
  compiler complains of undefined symbols "with absolutely no idea where these
  came from", because the glob line records none of the items the file uses;
  when an update *adds* an item, it can clash with a bare name you already use.
- You are tempted to `use SomeEnum::*` to shorten variant-heavy code — bare
  variants "obscure the types and in some cases the fact that an enum is being
  handled"; the sanctioned shortcut is renaming the enum itself with
  `use SomeEnum as Se;` in the small scope that needs it (an acronym of the
  type, placed at the top of that function).
- A module glob looks like convenience — `use some_crate::utils::*;` saves a few
  keystrokes today and costs a provenance hunt tomorrow; that convenience is
  prototyping-grade.

Avoid when (the sanctioned exceptions):

- Unit-test modules: `use super::*` is "a well-defined idiom" and the guide
  carves it out by name.
- You are on the consuming end of a deliberately curated crate prelude —
  authoring one for others to glob is good practice ([expose-prelude-module](expose-prelude-module.md)),
  and the ecosystem treats globbing one as shipped-code-appropriate: clippy's
  `wildcard_imports` is pedantic (off by default) and exempts any module with
  `prelude` in its name, and `rand` and `rayon` document
  `use <crate>::prelude::*` as the intended entry. rust-best-practices is the
  strict voice here — preludes "should not be used in production code" even
  while being "still worth providing" — and this note follows the tooling
  instead: the exception is the *curated* prelude, and this rule binds
  everything else you import.

## Idiomatic

```rust
mod remote_service {
    #[derive(PartialEq, Debug)]
    pub enum ConnectionState {
        Idle,
        Connected,
        Closed,
    }

    pub struct Endpoint {
        pub host: String,
    }

    pub fn endpoint(host: &str) -> Endpoint {
        Endpoint {
            host: host.to_string(),
        }
    }
}

use remote_service::{endpoint, ConnectionState};

fn describe(state: &ConnectionState) -> &'static str {
    // Long enum name, small scope: rename it; never glob its variants.
    use ConnectionState as Cs;
    match state {
        Cs::Idle => "idle",
        Cs::Connected => "connected",
        Cs::Closed => "closed",
    }
}

fn main() {
    let site = endpoint("cache.internal");
    assert_eq!(site.host, "cache.internal");
    assert_eq!(describe(&ConnectionState::Idle), "idle");
    assert_eq!(describe(&ConnectionState::Connected), "connected");
    assert_eq!(describe(&ConnectionState::Closed), "closed");
}
```

## Non-idiomatic

```rust
mod remote_service {
    #[derive(PartialEq, Debug)]
    pub enum ConnectionState {
        Idle,
        Connected,
        Closed,
    }

    pub struct Endpoint {
        pub host: String,
    }

    pub fn endpoint(host: &str) -> Endpoint {
        Endpoint {
            host: host.to_string(),
        }
    }
}

use remote_service::*;
use ConnectionState::*;

fn describe(state: &ConnectionState) -> &'static str {
    match state {
        Idle => "idle",
        Connected => "connected",
        Closed => "closed",
    }
}

fn main() {
    let site = endpoint("cache.internal");
    assert_eq!(site.host, "cache.internal");
    assert_eq!(describe(&Idle), "idle");
    assert_eq!(describe(&Connected), "connected");
    assert_eq!(describe(&Closed), "closed");
}
```

Worse: shorter, legal — and the file no longer declares what it needs. The
concrete bill arrives on a dependency update: an item removed behind a glob
surfaces as an unresolved-name error on a line that never listed what it
imported, so the audit is "read the whole file for bare names"; an item *added*
upstream can collide with one of your bare names and break the build from
someone else's release. rust-analyzer's cognate rule — qualify `hir` and `ast`
items rather than importing them bare — exists for the same failure: "avoids
name clashes, makes the layer clear at a glance". The variant glob does a
quieter damage: `Idle =>` in the `match` arm reads like a local constant, hiding
both the type and the fact that an enum is being handled, and a second glob from
another crate can shadow the bare name invisibly. Neither tool saves you —
rustfmt has no opinion on globbing and no clippy lint rejects it by default —
and rust-analyzer's flat "avoid local `use MyEnum::*` imports" backs the same
rule for consistency, enforced by review.

## Related

- [expose-prelude-module](expose-prelude-module.md) — the other side of the transaction: authors ship a
  curated prelude for users to glob; this rule governs every *other* import
- [mod-rs-declarations-only](mod-rs-declarations-only.md) — next-door rule in the same chapter: interface
  lines (declarations, re-exports) kept apart from definitions
- [extend-foreign-types-via-extension-traits](extend-foreign-types-via-extension-traits.md) — why the explicit import is
  load-bearing documentation: an extension trait's methods silently do not exist
  unless the trait is in scope

## Sources

Upstream: <https://github.com/canonical/rust-best-practices> ,
<https://github.com/rust-lang/rust-analyzer> ,
<https://github.com/rust-lang/rust-clippy>

- rust-best-practices — site/src/import-discipline.md, "Don't import all": do
  not use `*` from a crate — updated crates removing items leave the compiler
  "complain of undefined symbols, but with absolutely no idea where these came
  from", and "updates can now cause name-clashes"; preludes should not be used
  in production code though they remain handy for prototypers (and are still
  worth *providing*); do not bring enum variants into scope with `*` ("obscures
  the types and in some cases the fact that an enum is being handled"); a
  too-long enum name may be renamed locally with `use ... as ...` (acronym, e.g.
  `TaskStatus` → `Ts`, placed at the top of the function needing it);
  `use super::*` is the accepted exception inside a unit-test module
- rust-analyzer — docs/book/src/contributing/style.md, "Import Style": "avoid
  local `use MyEnum::*` imports" (consistency); qualify items from `hir` and
  `ast` — rationale "avoids name clashes, makes the layer clear at a glance";
  prefer `use crate::foo::bar`, the form that works in all cases
- rust-clippy — `wildcard_imports` (pedantic group, so allow-by-default):
  "Wildcard imports are allowed from modules that their name contains `prelude`.
  Many crates (including the standard library) provide modules named 'prelude'
  specifically designed for wildcard import."; the lint configuration docs add
  that "Paths with any segment that containing the word 'prelude' are already
  allowed by default"
- rand / rayon — prelude modules written for the glob: rand — "the contents of
  this module must be imported manually: `use rand::prelude::*;`"
  (<https://docs.rs/rand/latest/rand/prelude/index.html>); rayon — "The
  intention is that one can include `use rayon::prelude::*` and have easy access
  to the various traits and methods you will need"
  (<https://docs.rs/rayon/latest/rayon/prelude/index.html>)
