<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/match-exhaustively-on-internal-enums.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Match internal enums exhaustively, never with a `_` arm

> TL;DR: inside your own crate, give every `match` one arm per variant — the
> absent wildcard turns a future variant into a compile error, not a runtime
> bug.

## Use when / avoid when

Use when:

- The enum is defined in the crate (or module) that matches on it, so adding a
  variant and fixing every handler is one change, not a cross-team hunt.
- Each variant needs real handler work — state machines, protocol or AST
  dispatch — so "what must the new case do?" is a question the next maintainer
  must be forced to answer.
- A new variant must trip every handler at once: every `match` that has not
  considered it should surface at compile time, not in production — a domain
  error enum is the canonical case.

Avoid when:

- The enum crosses a semver boundary: public types get `#[non_exhaustive]` and
  downstream users are *required* to write a wildcard arm — there, silent
  fallback is the compatibility contract, not sloppiness.
- Whole groups of variants genuinely share one behavior — write them as an
  or-pattern arm (`Message::Ping | Message::Quit => …`) so totality stays
  visible instead of hiding behind `_`.

## Idiomatic

```rust,run
enum Message {
    Ping,
    Text(String),
    Quit,
}

fn respond(msg: &Message) -> String {
    match msg {
        Message::Ping => String::from("pong"),
        Message::Text(body) => format!("ack {body}"),
        Message::Quit => String::from("goodbye"),
    }
}

fn main() {
    let inbox = [
        Message::Ping,
        Message::Text("ship it".to_string()),
        Message::Quit,
    ];
    for msg in &inbox {
        println!("{}", respond(msg));
    }
    assert_eq!(respond(&Message::Ping), "pong");
    assert_eq!(respond(&Message::Text("hi".into())), "ack hi");
}
```

Every variant is named, so the `match` is a checklist. The source demonstrates
the same discipline on a struct: its `Ord::cmp` destructures `self` field by
field — writing `unused: _` for the fields it ignores rather than closing over
them with `..` — so adding a field to the struct breaks the build until the
author has considered it. Enum arms do the same job at the point of dispatch.

## Non-idiomatic

```rust,run
enum Message {
    Ping,
    Text(String),
    Quit,
}

fn respond(msg: &Message) -> String {
    match msg {
        Message::Text(body) => format!("ack {body}"),
        _ => String::from("unknown"),
    }
}

fn main() {
    assert_eq!(respond(&Message::Quit), "unknown");
    println!("a future variant routes here in silence");
}
```

Worse: `_` reads as "everything else was considered and behaves the same", but
nothing verifies that claim. Add `Message::Bye(String)` next quarter and
compilation stays green — the variant falls into `"unknown"` and the miss
surfaces in production. Without the wildcard the same edit produces E0004
(`pattern ... not covered`) at every incomplete handler: the compiler does the
code review of every future change — the "useful compiler errors" that "draw the
attention of the next maintainer", as the source puts it.

## Related

- [match-over-if-let-else](match-over-if-let-else.md) — picks the control shape first; this rule governs
  how the arms of that `match` must cover the type
- [keep-sum-types-within-one-domain](keep-sum-types-within-one-domain.md) — keeps the tripwire usable: one-domain
  enums keep the arm list meaningfully small
- [domain-error-enum-per-crate](domain-error-enum-per-crate.md) — the same tripwire on the error path: a new
  error variant should break every handler
- [mark-public-types-non-exhaustive](mark-public-types-non-exhaustive.md) — the deliberate opposite across an API
  boundary, where wildcard arms are mandatory

## Sources

Upstream: <https://github.com/canonical/rust-best-practices>

- rust-best-practices — src/pattern-matching-discipline.md ("Exhaustively match
  to draw attention"): pattern-match internal interfaces to force useful
  compiler errors for unconsidered parts and "draw the attention of the next
  maintainer"; the do-this example names every struct field (`unused: _`)
  instead of a `..` catch-all
