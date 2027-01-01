<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/mark-public-types-non-exhaustive.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Mark public types `#[non_exhaustive]` when adding fields or variants must stay legal

> TL;DR: decide extension at publish time — `#[non_exhaustive]` on the public
> struct/enum (a private `()` field inside your own crate) makes adding fields
> or variants a non-breaking change; an unmarked public type freezes them.

## Use when / avoid when

Use `#[non_exhaustive]` when:

- The type models an external resource that changes out of sync with your
  library — the patterns book's own case — so new fields or enum variants will
  legitimately appear in a semver-minor release.
- You must add a public field or variant later without a major bump, and you
  accept that every downstream `match` is forced to carry a wildcard arm and
  struct literals are replaced by accessors or constructors.
- Inside your own crate: the attribute has no effect there, so mirror it with a
  private `_private: ()` field, which blocks direct instantiation and forces
  `..` in patterns at zero runtime cost.

Avoid it when:

- Bumping the major version on extension is acceptable — the patterns book says
  incrementing the major version "is often a better option" and the attribute
  "is not a general purpose tool".
- Consumers have no sensible action for an unknown variant — the forced wildcard
  becomes a dead arm or a `panic!`, where a compile error listing every site
  would have served better.
- The type is a data-transfer struct whose ergonomics depend on struct-literal
  construction; `#[non_exhaustive]` removes it for all downstream crates.

## Idiomatic

```rust
mod api {
    // The enum models an upstream service whose event list grows out of sync
    // with releases: marking it now keeps new variants a non-breaking change,
    // at the price of a forced wildcard arm in every downstream `match`.
    #[non_exhaustive]
    pub enum ServerEvent {
        Started,
        Stopped,
    }

    // Same for the struct: downstream crates cannot use the struct literal and
    // read fields through patterns ending in `..`.
    #[non_exhaustive]
    pub struct Config {
        pub retries: u32,
    }

    // `#[non_exhaustive]` only applies across crate boundaries; inside your
    // own crate the private `()` field is the mirror-image trick — no
    // literal construction, `..` forced in patterns, no runtime cost.
    pub struct Connection {
        pub host: String,
        _private: (),
    }

    impl Connection {
        pub fn new(host: String) -> Self {
            Self { host, _private: () }
        }
    }
}

fn describe(event: api::ServerEvent) -> String {
    match event {
        api::ServerEvent::Started => "started".to_string(),
        // The arm downstream crates are forced to write — the price of
        // keeping extension legal.
        _ => "an event this code predates".to_string(),
    }
}

fn main() {
    let config = api::Config { retries: 3 };
    let api::Config { retries, .. } = config;
    assert_eq!(retries, 3);
    assert_eq!(describe(api::ServerEvent::Started), "started");
    // A variant today; upstream may add more tomorrow, and this arm is
    // already written to survive that.
    assert_eq!(
        describe(api::ServerEvent::Stopped),
        "an event this code predates"
    );
    let conn = api::Connection::new("db".to_string());
    assert_eq!(conn.host, "db");
    println!("retries {retries}, connection to {}", conn.host);
}
```

## Non-idiomatic

```rust
mod api {
    // A public API published as if it could never grow: the exact field and
    // variant lists are now part of the contract.
    pub struct Config {
        pub retries: u32,
        pub timeout_ms: u64,
    }

    pub enum Event {
        Started,
        Stopped,
    }
}

fn describe(event: api::Event) -> String {
    match event {
        // No wildcard arm: one new variant turns every consumer's
        // exhaustive match into a compile error.
        api::Event::Started => "started".to_string(),
        api::Event::Stopped => "stopped".to_string(),
    }
}

fn main() {
    // Full-list literal: one new public field breaks this line too.
    let config = api::Config {
        retries: 3,
        timeout_ms: 1000,
    };
    assert_eq!(config.retries, 3);
    assert_eq!(config.timeout_ms, 1000);
    assert_eq!(describe(api::Event::Started), "started");
    println!("closed types: every future extension is a breaking change");
}
```

Worse — only if extension is ever needed: the unmarked type freezes its layout
into the semver contract. Consumers write full-list struct literals and
wildcard-free matches (both above), so adding one field or one variant is a
breaking change at every such site, and the author pays either a major bump per
growth spurt or a silent break. Marking is cheap at publish and impossible to
add later without breaking exactly the consumers you were protecting. That is
also the honest limit of the rule: the patterns book warns the attribute "can
make your code much less ergonomic to use", clients must handle a "Something
else" case that rarely has a sensible action, and if a major bump on growth is
acceptable, leaving the type closed — the "non-idiomatic" shape — is the better
API. Mark types whose domain genuinely evolves, not all types.

## Related

- [keep-struct-fields-private-unless-data-only](keep-struct-fields-private-unless-data-only.md) — the same future-proofing
  posture from the field side: private by default, public only for data
- [seal-traits-for-controlled-extension](seal-traits-for-controlled-extension.md) — the same extension decision on the
  trait side: seal to forbid downstream implementors, mark to keep growth legal
- [provide-new-associated-constructors](provide-new-associated-constructors.md) — the constructor path consumers fall
  back to once struct-literal syntax is gone
- [hide-return-representation-behind-newtype-or-impl-trait](hide-return-representation-behind-newtype-or-impl-trait.md) — the same goal,
  "change without breaking", applied to return representations

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/idioms/priv-extend.md: `#[non_exhaustive]` on structs, enums,
  and enum variants; `..` in patterns and wildcard arms forced on clients; the
  private `_b: ()` field alternative inside a crate; the attribute works only
  across crate boundaries; "incrementing the major version when adding fields or
  variants is often a better option" and the ergonomics warning against using it
  as a general-purpose tool
