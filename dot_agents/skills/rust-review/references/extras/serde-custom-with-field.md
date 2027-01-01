# Bridge foreign field types with a `serde(with)` module

> TL;DR: When a field's natural Rust type (`Duration`, raw bytes, a
> third-party type you cannot annotate) does not match the wire shape,
> `#[serde(with = "module")]` points serde at a `serialize`/`deserialize`
> pair — the model keeps the right type, the wire keeps its shape.
> `serialize_with` / `deserialize_with` cover one-directional deviations.

## Use when / avoid when

Use when:

- A type serde represents wrongly for your API must appear in a
  struct: `Duration` as integer seconds, bytes as base64, ids as
  strings.
- The type's definition is untouchable — std or a third-party crate —
  but its per-field wire form is yours to choose.
- A crate already ships ready-made `with` modules (time, uuid):
  reference theirs rather than hand-rolling.

Avoid when:

- The representation is wanted for *every* use of the type: a newtype
  with its own `Serialize`/`Deserialize` impl beats repeating
  `#[serde(with = ...)]` at each field.
- The whole struct's shape differs from the domain type: use a raw
  DTO plus `From`, not one `with` module per field.

## Idiomatic

```rust
use serde::{Deserialize, Deserializer, Serialize, Serializer};
use std::time::Duration;

// The bridge for a type you do not own. Serde fixes the signatures:
// serialize receives &T, deserialize returns T.
mod duration_secs {
    use super::*;

    pub fn serialize<S>(timeout: &Duration, serializer: S) -> Result<S::Ok, S::Error>
    where
        S: Serializer,
    {
        serializer.serialize_u64(timeout.as_secs())
    }

    pub fn deserialize<'de, D>(deserializer: D) -> Result<Duration, D::Error>
    where
        D: Deserializer<'de>,
    {
        let secs = u64::deserialize(deserializer)?;
        Ok(Duration::from_secs(secs))
    }
}

#[derive(Debug, Deserialize, Serialize)]
struct Task {
    name: String,
    // Wire: "timeout": 30. Model: a real Duration, no manual
    // conversion at any call site.
    #[serde(with = "duration_secs", rename = "timeout")]
    timeout: Duration,
}

// One-sided: only the outbound direction deviates.
#[derive(Debug, Deserialize, Serialize)]
struct Report {
    title: String,
    #[serde(serialize_with = "duration_secs::serialize")]
    elapsed: Duration,
}

fn main() {
    let task = Task {
        name: "nightly".to_string(),
        timeout: Duration::from_secs(30),
    };
    let json = serde_json::to_string(&task).unwrap();
    assert_eq!(json, r#"{"name":"nightly","timeout":30}"#);
    let back: Task = serde_json::from_str(&json).unwrap();
    assert_eq!(back.timeout, Duration::from_secs(30));
}
```

## Non-idiomatic

```rust
use serde::{Deserialize, Serialize};
use std::time::Duration;

// The wire shape leaked into the model: every call site converts by
// hand, and "seconds or milliseconds?" is per-struct folklore.
#[derive(Debug, Deserialize, Serialize)]
struct Task {
    name: String,
    timeout_secs: u64,
}

fn main() {
    let task: Task = serde_json::from_str(r#"{"name":"x","timeout_secs":30}"#).unwrap();
    let timeout = Duration::from_secs(task.timeout_secs); // again, and again
    assert_eq!(timeout.as_secs(), 30);
}
```

Worse: hand-converted primitives push unit bugs into the domain —
millis written into a seconds field is a 1000× timeout that type
checking cannot see. The `with` module encodes the unit once, next to
the field, and reviewers check it once.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `serde-custom-with` — https://github.com/leonardomso/rust-skills
