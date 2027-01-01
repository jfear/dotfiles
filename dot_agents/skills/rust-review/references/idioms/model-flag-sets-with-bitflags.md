<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/model-flag-sets-with-bitflags.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Model a set of flags with bitflags, not an enum with discriminants

> TL;DR: when an input is "any subset of N toggles", wrap `u32`/`u64` in a
> newtype (a one-field wrapper) with set operations (hand-rolled or the
> `bitflags` crate) — a raw integer accepts anything, and an enum cannot hold a
> subset at all.

## Use when / avoid when

Use when:

- An API's input is "the presence or absence of a set of flags", the C pattern
  where each flag owns a bit so one integer carries 32 or 64 of them
  (api-guidelines C-BITFLAG) — and any combination, including empty and full, is
  a legal value.
- Callers must compose options (`READ | WRITE`) and the implementation must test
  them (`settings.contains(WRITE)`); those two verbs define the type's surface.
- A growing pile of independent `bool` parameters is really one homogeneous set
  — the knobs are interchangeable members, unlike mixed configuration
  ([config-struct-over-many-params](config-struct-over-many-params.md)).

Avoid when:

- The API requests "exactly one choice from among many" — that is an enum's
  semantics ([replace-bool-params-with-named-types](replace-bool-params-with-named-types.md)); a set invites
  combinations the domain forbids.
- Flags are not independent — some pairs must never co-occur — then the valid
  states should be enum variants (or [encode-typestate-in-generic-parameter](encode-typestate-in-generic-parameter.md)),
  not bits that compile combinations the code then rejects at runtime.
- You are tempted by `enum Perm { Read = 0b0001, Write = 0b0010 }`: custom
  discriminants (the integer tag behind each variant) exist to serialize an enum
  compatibly with another system/language — they do not make the enum a set (see
  below).

## Idiomatic

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Permissions(u32);

impl Permissions {
    const READ: Self = Self(0b0001);
    const WRITE: Self = Self(0b0010);
    const EXEC: Self = Self(0b0100);

    fn contains(self, other: Self) -> bool {
        (self.0 & other.0) == other.0
    }
}

// `|` means set union — the semantics must match, which they do here
// (overload-operators-only-with-matching-semantics).
impl std::ops::BitOr for Permissions {
    type Output = Self;

    fn bitor(self, rhs: Self) -> Self {
        Self(self.0 | rhs.0)
    }
}

fn describe(perms: Permissions) -> String {
    let mut out = String::new();
    if perms.contains(Permissions::READ) {
        out.push('r');
    }
    if perms.contains(Permissions::WRITE) {
        out.push('w');
    }
    if perms.contains(Permissions::EXEC) {
        out.push('x');
    }
    out
}

fn main() {
    let rw = Permissions::READ | Permissions::WRITE;
    assert!(rw.contains(Permissions::READ));
    assert!(!rw.contains(Permissions::EXEC));
    assert_eq!(describe(rw), "rw");
    println!("{rw:?}");
}
```

## Non-idiomatic

```rust
// The C pattern with none of Rust's types: flags as a bare integer.
const FLAG_READ: u32 = 0b0001;
const FLAG_WRITE: u32 = 0b0010;
const FLAG_EXEC: u32 = 0b0100;

fn describe(perms: u32) -> String {
    let mut out = String::new();
    if (perms & FLAG_READ) != 0 {
        out.push('r');
    }
    if (perms & FLAG_WRITE) != 0 {
        out.push('w');
    }
    if (perms & FLAG_EXEC) != 0 {
        out.push('x');
    }
    out
}

fn main() {
    let rw = FLAG_READ | FLAG_WRITE;
    assert_eq!(describe(rw), "rw");
    // Any u32 is a valid-looking Permissions — an unrelated value reads
    // straight through as full rights:
    let file_descriptor: u32 = 7;
    assert_eq!(describe(file_descriptor), "rwx");
}
```

Worse: `describe(perms: u32)` keeps the C encoding and throws away the type —
every `u32` is in the domain, so garbage compiles. The snippet shows the
characteristic failure: a file descriptor passed where permissions were meant is
silently read as `rwx`, because the integer's meaning lives in a comment, not in
the signature. The tempting Rust-flavored "fix" — an `enum` with discriminant
constants like `Read = 0b0001` — is what the rule rejects by name: an enum
"allows an API to request exactly one choice from among many", a single
discriminant with nowhere to store a subset, and `Perm::Read | Perm::Write` does
not even compile (no `BitOr` on the enum). Custom discriminants are for
serializing an enum compatibly with some other system — the wrong tool for
combination. The fix is the newtype above: a `u32` wrapped so that only
`Permissions` composes with `Permissions`, `contains` replaces hand-rolled
`& x != 0` arithmetic, and a wrong value is a type error. The `bitflags` crate
generates exactly this shape — a macro over `const NAME: Self = <bit>;` with the
`std::ops` set impls — and this block is hand-rolled to keep the note
dependency-free; the api-guidelines example uses the crate
(`Flags::FLAG_A | Flags::FLAG_C` into `fn f(settings: Flags)`) and ships the
same semantics. Derive the whole trait surface
([derive-common-traits-on-data-types](derive-common-traits-on-data-types.md)): flags are values — `Copy`,
`PartialEq`, `Debug` — and keep the wrapped representation private until you
mean to expose it ([keep-struct-fields-private-unless-data-only](keep-struct-fields-private-unless-data-only.md)).

## Related

- [replace-bool-params-with-named-types](replace-bool-params-with-named-types.md) — the enum side: exactly one choice
  from many; this note is its complement, any subset of many
- [config-struct-over-many-params](config-struct-over-many-params.md) — heterogeneous named knobs go in a struct;
  homogeneous independent toggles go in bits
- [split-function-called-with-literal-bool](split-function-called-with-literal-bool.md) — flags no caller ever varies
  don't need flag machinery; delete the parameters
- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — the general move: wrap the
  integer so unrelated `u32`s stop type-checking
- [overload-operators-only-with-matching-semantics](overload-operators-only-with-matching-semantics.md) — `BitOr` here is honest
  because it really is set union
- [derive-common-traits-on-data-types](derive-common-traits-on-data-types.md) — flag types are prime `Copy` +
  `PartialEq` + `Debug` candidates

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines>

- api-guidelines — src/type-safety.md, C-BITFLAG: "Types for a set of flags are
  `bitflags`, not enums" — enums with discriminants
  (`Color { Red = 0xff0000, .. }`) are for serialization compatibility and
  "request exactly one choice from among many"; when an API's input is "the
  presence or absence of a set of flags", the C bit-per-flag pattern gets a
  typesafe Rust representation via the `bitflags` crate
  (`bitflags! { struct Flags: u32 { const FLAG_A = .. } }`;
  `f(Flags::FLAG_A | Flags::FLAG_C)`; `contains` to test)
