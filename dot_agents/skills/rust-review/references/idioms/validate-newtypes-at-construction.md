<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/validate-newtypes-at-construction.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Validate newtypes at construction so invariants hold thereafter

> TL;DR: a newtype (a single-field wrapper) checks every invariant once in its
> constructor, which returns `Result`; every value of the type that exists
> afterwards is already valid.

## Use when / avoid when

Use when:

- Raw input (user string, config file, network message) first becomes a domain
  value — that boundary is where checking is cheapest and errors are most
  explainable ("parse, don't validate").
- An invariant is hard to express in the type itself: non-empty topic names,
  ports outside the reserved range, length limits — the constructor rejects what
  the field type cannot.
- An existing wrapper already encodes the invariant — std's `NonZeroUsize` /
  `NonZeroU64`, or an `Ascii`-style newtype — use it instead of re-checking; the
  API guideline's order of preference is static enforcement first, dynamic
  validation at the boundary second.

Avoid when:

- The type genuinely admits every value of its inner representation (a
  `MessageId(u64)` wrapper exists only to distinguish meaning, not to restrict
  values) — an infallible `new` is honest; `Result` there is noise.
- The check would need information only available later (a registry, a live
  socket) — then the value isn't a newtype invariant yet; validate in the
  operation that owns that context.

## Idiomatic

```rust,run
#[derive(Debug)]
struct TopicName(String);

impl TopicName {
    fn new(raw: &str) -> Result<Self, String> {
        if raw.is_empty() {
            return Err("topic name cannot be empty".to_string());
        }
        if raw.len() > 16 {
            return Err(format!("topic name too long: {} (max 16)", raw.len()));
        }
        if !raw
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'))
        {
            return Err(format!("topic name {raw:?} contains invalid characters"));
        }
        Ok(Self(raw.to_string()))
    }

    fn as_str(&self) -> &str {
        &self.0
    }
}

fn publish(topic: &TopicName, bytes: usize) -> String {
    // No validation here: any &TopicName that exists already satisfies
    // non-empty, bounded, and charset rules.
    format!("publishing {bytes} bytes to {}", topic.as_str())
}

fn main() {
    let topic = TopicName::new("orders.paid").unwrap();
    assert_eq!(publish(&topic, 64), "publishing 64 bytes to orders.paid");
    assert!(TopicName::new("").is_err());
    assert!(TopicName::new("orders paid").is_err());
    let too_long = "a".repeat(17);
    assert!(TopicName::new(&too_long).is_err());
    println!("bad names rejected at construction: {:?}", TopicName::new("orders paid").err());
}
```

The constructor is the only way in — the tuple field stays private — so the
checks run exactly once per value and every downstream function can treat
`&TopicName` as a *proved* non-empty bounded token. This is the book's `samsa`
`TopicId::new` shape (empty / length / charset checks returning `Result<Self>`
plus an infallible `as_str` reader), and the API guideline's C-VALIDATE advice
to push costs to the boundary instead of checking everywhere. Where a type can
carry the rule statically — `samsa`'s `buffer_size: NonZeroUsize` — the type
does the validating and only the boundary conversion returns an error.

## Non-idiomatic

```rust,run
#[derive(Debug)]
struct TopicName(String);

impl TopicName {
    fn new(raw: &str) -> Self {
        Self(raw.to_string())
    }

    fn is_valid(&self) -> bool {
        !self.0.is_empty()
            && self.0.len() <= 16
            && self
                .0
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'))
    }
}

fn publish(topic: &TopicName, bytes: usize) -> Result<String, String> {
    if !topic.is_valid() {
        return Err("invalid topic name".to_string());
    }
    Ok(format!("publishing {bytes} bytes to {}", topic.0))
}

fn queue(topic: &TopicName) -> usize {
    // Forgot the check: this path happily accepts ""
    topic.0.len()
}

fn main() {
    let bad = TopicName::new("orders paid");
    assert!(publish(&bad, 64).is_err());
    assert_eq!(queue(&bad), 11);
    let empty = TopicName::new("");
    assert_eq!(queue(&empty), 0);
    println!("invalid values float freely until some path happens to check");
}
```

Worse: `new` is infallible, so an invalid `TopicName` is constructible and every
consumer must re-validate before use — and `queue` above shows what happens when
one of them forgets. Validation duplicated per call site drifts (different
limits, different charsets), errors surface far from the bad input with nothing
left to say about *why* it was bad, and the "parse, don't validate" inversion
means the program manipulates shapes it can't trust.

## Related

- [use-newtype-to-distinguish-same-shaped-values](use-newtype-to-distinguish-same-shaped-values.md) — the prior decision: wrap
  in a newtype so meanings can't mix; this note decides how the wrapper's values
  are admitted
- [domain-error-enum-per-crate](domain-error-enum-per-crate.md) — constructor failures should carry the
  crate's error type (the source's `SamsaError::topic(..)`), not `String`
- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — how callers of the fallible
  constructor thread the rejection upward

## Sources

Upstream: <https://github.com/rust-lang/api-guidelines> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- api-guidelines — src/dependability.md §C-VALIDATE: functions validate their
  arguments; static enforcement preferred (`Ascii` wrapper over raw `u8`, costs
  pushed to the boundary where a `u8` first becomes `Ascii`, cross-ref
  C-NEWTYPE), dynamic enforcement as the fallback with its listed downsides
- Design-Patterns-and-Best-Practices-in-Rust — ch10/samsa/src/types.rs:
  `TopicId::new`/`ConsumerId::new` returning `Result<Self>` with empty/length/
  charset checks, infallible `as_str`, contrasted with infallible
  `MessageId::new(u64)` which needs no checks; its unit tests pin exactly which
  inputs are rejected
- Design-Patterns-and-Best-Practices-in-Rust — ch12/samsa/src/config.rs: "Parse,
  don't validate principle" in the module docs; parsing into `NonZeroUsize` for
  `buffer_size`, `ConfigBuilder::port` rejecting the reserved range with
  `Result<Self>`, and `SamsaConfig::parse_config` running `validate()` before
  returning `Ok`
