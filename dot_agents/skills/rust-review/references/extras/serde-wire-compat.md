# Match the wire convention once, not per field

> TL;DR: One container-level `#[serde(rename_all = ...)]` aligns every
> field with the API's convention; `#[serde(default)]` keeps payloads
> written before a field existed parseable, paired with
> `skip_serializing_if` so `None` is absent on the wire too;
> `deny_unknown_fields` is the strictness dial — tight catches typos
> loudly, serde's default-loose tolerates them.

## Use when / avoid when

Use when:

- Consuming a camelCase/kebab-case/SCREAMING_SNAKE API: `rename_all`
  once on the container; per-field `#[serde(rename = "type")]` for
  exceptions like Rust keywords.
- Adding fields a struct must still parse without: field-level
  `#[serde(default)]`, or `default = "fn"` when `Default` gives the
  wrong value; pair with `skip_serializing_if = "Option::is_none"` so
  missing in means missing out.
- Deserializing config or strict contracts: `deny_unknown_fields`
  turns a key typo into a hard error naming the bad key.

Avoid when:

- Forward compatibility matters — a tight struct rejects the new keys
  a newer peer sends (and `deny_unknown_fields` cannot coexist with
  `#[serde(flatten)]`); container-level `#[serde(default)]` makes
  every key optional and hides typos in required ones.

## Idiomatic

```rust
use serde::{Deserialize, Serialize};

fn default_retries() -> u32 {
    3
}

// One rename_all covers every field; the per-field rename handles
// the exception ("type" is a keyword, so the names must diverge).
// Payloads written before `retries` existed keep parsing, and a
// missing `note` stays off the output.
#[derive(Debug, Deserialize, Serialize)]
#[serde(rename_all = "camelCase")]
struct Job {
    id: u64,
    #[serde(rename = "type")]
    job_type: String,
    #[serde(default = "default_retries")]
    retries: u32,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    note: Option<String>,
}

// Config contract: an unrecognized key is a typo, so make it loud.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields, rename_all = "kebab-case")]
struct ServerConfig {
    bind_addr: String,
    port: u16,
}

fn main() {
    let job: Job = serde_json::from_str(r#"{"id":1,"type":"build"}"#).unwrap();
    assert_eq!(job.retries, 3);
    let typo = r#"{"bind-addr":"0.0.0.0","prt":8080}"#;
    assert!(serde_json::from_str::<ServerConfig>(typo).is_err());
}
```

## Non-idiomatic

```rust
use serde::Deserialize;

// Per-field renames: noisy, and the next field added forgets one.
// nickname is a plain String, so it breaks every payload that predates
// it ("missing field") — Option fields would survive, non-Option ones
// need #[serde(default)]. And loose plus defaulted means a typo'd key
// parses "successfully" with the intended value silently dropped:
// {"timout_secs": 30} yields the default, not 30.
#[derive(Debug, Deserialize)]
struct Profile {
    #[serde(rename = "firstName")]
    first_name: String,
    #[serde(rename = "lastName")]
    last_name: String,
    nickname: Option<String>,
}
```

Worse: the loose mode that keeps a rolling-deployment API alive is
what lets a misspelled config key run the process on defaults the
operator believes they changed. Tight versus loose is a per-struct
contract decision — loud for human-authored config, tolerant for
machine-authored evolving payloads — not a style preference.

## Sources

- Adapted from leonardomso/rust-skills (MIT), rules `serde-rename-all`,
  `serde-default-compat`, `serde-skip-empty`, `serde-deny-unknown-fields` —
  https://github.com/leonardomso/rust-skills
