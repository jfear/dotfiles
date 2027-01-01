# Validate on deserialize with `#[serde(try_from = "Raw")]`

> TL;DR: A derived `Deserialize` constructs the type whatever the
> payload says, so post-parse validation is a step every caller can
> forget. `#[serde(try_from = "String")]` routes deserialization
> through `TryFrom::try_from`, turning bad input into a serde error
> before the value exists; add `into = "String"` and `Clone` for the
> outbound direction.

## Use when / avoid when

Use when:

- A newtype wraps validated data (addresses, ports, slugs, quantities)
  that arrives as JSON, TOML, or form input: the same `TryFrom` serves
  the wire, CLI parsing, and tests — the invariant is written once.
- The invalid value must never exist, not even briefly: `try_from`
  runs before the first instance is constructed.

Avoid when:

- The raw type is the domain type — free text needs no gate.
- Validation spans several fields or external state: `try_from` sees
  only one raw value; use a raw DTO plus a typed validator instead.
- Only one direction is special: `try_from` alone works, but
  `into = "..."` drags in a `Clone` bound.

## Idiomatic

```rust
use serde::{Deserialize, Serialize};

// Deserialize: serde reads a String, then calls try_from; an Err
// becomes a deserialization error. Serialize: into = "String" calls
// From<Email> — which is why the type carries Clone.
#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(try_from = "String", into = "String")]
pub struct Email(String);

impl TryFrom<String> for Email {
    type Error = String;

    fn try_from(raw: String) -> Result<Self, Self::Error> {
        if raw.contains('@') && !raw.starts_with('@') {
            Ok(Self(raw))
        } else {
            Err(format!("invalid email address: {raw}"))
        }
    }
}

impl From<Email> for String {
    fn from(email: Email) -> String {
        email.0
    }
}

fn main() {
    let good: Email = serde_json::from_str("\"ada@example.com\"").unwrap();
    assert_eq!(serde_json::to_string(&good).unwrap(), "\"ada@example.com\"");
    assert!(serde_json::from_str::<Email>("\"no-at-sign\"").is_err());
}
```

## Non-idiomatic

```rust
use serde::{Deserialize, Serialize};

// Any payload constructs Signup; validating after the fact is a
// step every caller must remember, and forgetting it is silent.
#[derive(Debug, Deserialize, Serialize)]
pub struct Signup {
    pub email: String,
}

fn main() {
    let signup: Signup = serde_json::from_str(r#"{"email":"not-an-email"}"#).unwrap();
    assert_eq!(signup.email, "not-an-email"); // already in the program
}
```

Worse: validate-after-parse scatters the rules — one caller forgets
the check, another re-implements it with different edge cases, and
the invalid value flows through the program meanwhile. `try_from`
states the invariant once and makes the checked state the only
state. The wire boundary is just another constructor: see
[../idioms/validate-newtypes-at-construction.md](../idioms/validate-newtypes-at-construction.md)
and
[../idioms/use-tryfrom-for-fallible-conversions.md](../idioms/use-tryfrom-for-fallible-conversions.md).

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `serde-try-from-validate` — https://github.com/leonardomso/rust-skills
