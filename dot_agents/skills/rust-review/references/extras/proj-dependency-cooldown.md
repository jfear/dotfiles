# Set a minimum publish age so the resolver waits out fresh releases

> TL;DR: a malicious or broken release is usually yanked within hours —
> the danger window is the first day. `registry.global-min-publish-age`
> (Cargo since Rust 1.100, RFC 3923) makes `cargo update` and `cargo add`
> ignore versions published more recently than the age you pick, so
> brand-new versions cannot enter your lockfile on time alone. Versions
> already in `Cargo.lock` are unaffected.

## Use when / avoid when

Use when:

- Hardening CI and local resolution for anything you ship:
  `global-min-publish-age = "7 days"` in `.cargo/config.toml`; accepted
  units run from seconds to months, and `cargo update` then reports that
  it locked packages "as of 7 days ago".
- Trusting your own registry differently: per-registry
  `[registries.name] min-publish-age = "0"` opts an internal registry in
  immediately while the public one keeps the cooldown.
- Taking today's security fix anyway, narrowly and loudly:
  `cargo update --config resolver.incompatible-publish-age='"allow"' -p <crate>`
  for one invocation, or `cargo update -p <crate> --precise <version>`
  to pin the reviewed number.
- Pairing with the rest of the supply-chain defaults: committed
  `Cargo.lock` plus `--locked` in CI, and MSRV-aware resolution
  ([proj-msrv-declare](proj-msrv-declare.md)).

Avoid when:

- Assuming the cooldown is active on every registry: the check needs
  publish timestamps in the registry index. A mirror whose index lacks
  them silently provides no cooldown — verify the mirror publishes
  timestamps (the vendor's index metadata shows them) before counting
  on the policy, and treat "mirror + cooldown" as unverified until you
  have watched an update skip a fresh version.
- Treating the age as a security review: it is a yank-window filter, a
  bet that time surfaces breakage and takedowns — not a substitute for
  watching advisories (`cargo audit`).

## Idiomatic

```toml
# .cargo/config.toml
[registry]
# Skip any version published less than 7 days ago.
global-min-publish-age = "7 days"

[resolver]
# Default behavior, written down: versions too new for the cooldown
# are ignored by resolution rather than merely discouraged.
incompatible-publish-age = "deny"

[registries.internal]
# Our own registry ships on our clock.
min-publish-age = "0"
```

```bash
# Security fix published today: bypass once, for one crate...
cargo update --config resolver.incompatible-publish-age='"allow"' -p vulnerable-crate
# ...or pin exactly the version a human reviewed.
cargo update -p vulnerable-crate --precise 1.2.4
```

## Non-idiomatic

```bash
# Takes whatever upstream published minutes ago. The window between a
# typosquatted or backdoored release landing and its yank is exactly
# when a bare `cargo update` is most likely to land on it — and the
# lockfile diff that arrives looks like an ordinary dependency bump.
cargo update
cargo add brand-new-crate
```

The policy costs one config line and changes nothing about builds you
already vetted — `Cargo.lock` entries stay selectable, so the cooldown
never forces a downgrade — while `cargo update` loses its ability to
elect the newest attacker. Registry mirrors are the silent failure mode:
where the index carries no publish times the setting is ignored without
an error, so the protection you configured is only as real as the index
you resolve against.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `proj-dependency-cooldown` — https://github.com/leonardomso/rust-skills
- The Cargo Book, configuration — https://doc.rust-lang.org/cargo/reference/config.html
