# Choose the serde enum representation deliberately, not by default

> TL;DR: Serde's default, external tagging, sends `Circle` as
> `{"Circle":{"radius":5.0}}`. A discriminator-field API wants internal
> tagging (`tag = "type"`); tuple variants want adjacent tagging;
> untagged is a last resort — it tries variants in declaration order
> and can silently pick the wrong one.

## Use when / avoid when

Use when:

- Any serde enum crosses an HTTP API, event bus, or config consumed
  outside Rust: pick the tagging that matches the schema, then pin it
  with a round-trip assertion on the exact JSON.
- The schema has a discriminator and every variant is struct-like:
  `#[serde(tag = "type")]`, plus `rename_all` so variant names match
  the API's convention.
- Internal tagging is impossible (tuple or newtype variants) or the
  marker must stay out of the payload: `#[serde(tag = "t", content = "c")]`.

Avoid when:

- The enum never leaves the crate — the external default round-trips
  exactly and costs nothing.
- You are reaching for `#[serde(untagged)]` to get flat JSON: it is
  reliable only for small, structurally distinct sets, declared
  most-specific first.

## Idiomatic

```rust
use serde::{Deserialize, Serialize};

// Internally tagged: {"type":"circle","radius":5.0} — the REST
// discriminator shape; every variant must serialize as a map, so no
// tuple variants here.
#[derive(Debug, Deserialize, Serialize)]
#[serde(tag = "type", rename_all = "camelCase")]
enum ShapeTagged {
    Circle { radius: f64 },
    Rect { width: f64, height: f64 },
}

// Adjacently tagged: {"t":"circle","c":{"radius":5.0}} — the only
// tagged form that carries a tuple variant.
#[derive(Debug, Deserialize, Serialize)]
#[serde(tag = "t", content = "c", rename_all = "camelCase")]
enum Event {
    Ping,
    Count(u32),
}

// Untagged: {"radius":5.0} — most specific first, so the number 5
// lands in Integer, not Float(5.0).
#[derive(Debug, Deserialize, Serialize)]
#[serde(untagged)]
enum Scalar {
    Integer(i64),
    Float(f64),
    Text(String),
}
```

## Non-idiomatic

```rust
use serde::{Deserialize, Serialize};

// The API expects {"kind":"circle","radius":5.0}; the default
// external tagging sends {"Circle":{"radius":5.0}} and the error
// never mentions "kind".
#[derive(Debug, Deserialize, Serialize)]
enum Shape {
    Circle { radius: f64 },
}

// Untagged with the loose variant first: the JSON number 5 matches
// f64, Integer becomes unreachable, and whole numbers come back as
// Float(5.0). Total failures report only "did not match any variant".
#[derive(Debug, Deserialize, Serialize)]
#[serde(untagged)]
enum Scalar {
    Float(f64),
    Integer(i64),
}
```

Worse: untagged silently picks the first structurally matching
variant — swapping two declarations changes wire meaning with no
compile error — and its failure text says nothing about what was
expected. Internal tagging fails loudly instead: a non-map variant is
rejected at compile time.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rule `serde-enum-representation` — https://github.com/leonardomso/rust-skills
- serde docs on enum representations — https://serde.rs/enum-representations.html
