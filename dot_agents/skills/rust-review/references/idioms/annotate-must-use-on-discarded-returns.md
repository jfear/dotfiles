<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/annotate-must-use-on-discarded-returns.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Annotate `#[must_use]` on functions whose unused return value is a bug (`#[must_use = "…"]` for context)

> TL;DR: when calling a function and throwing its result away is always a
> mistake, write `#[must_use]` — or `#[must_use = "why"]` to name the mistake in
> the warning — otherwise every careless call site compiles in silence.

## Use when / avoid when

Use when:

- You expose a pure transformation — `normalize(&str) -> String`,
  `apply_discount(u32, u32) -> u32` — where the return value is the entire
  product of the call, and a bare statement call accomplishes nothing.
- Your API mirrors std's annotated shapes: std already ships `Result`, `Option`,
  and `str::to_lowercase` as must-use, so an unannotated domain equivalent is
  the one place the protection is missing.
- The generic warning lacks context: the string in
  `#[must_use = "returns a new String; the input is unchanged"]` is printed
  beside the offending line, in the author's own words.

Avoid when:

- The call does its work through `&mut` arguments or side effects and the return
  value is courtesy — annotating forces `let _ =` ceremony on honest callers
  ([mutate-through-mut-references](mutate-through-mut-references.md) is the opposite contract).
- Your own call sites start sprinkling `let _ =` to silence the lint: discards
  are legitimate there, and the annotation is only training readers to ignore
  it.

## Idiomatic

```rust
// A pure transformation: the return value is the whole product of a call.
#[must_use]
fn normalize(input: &str) -> String {
    input.trim().to_lowercase()
}

// The message form shows up in the warning, in the author's own words.
#[must_use = "returns the discounted price; it does not modify price_cents"]
fn apply_discount(price_cents: u32, percent: u32) -> u32 {
    price_cents - price_cents * percent / 100
}

fn main() {
    let name = normalize("  MiXeD Case  ");
    let price = apply_discount(1000, 10);
    assert_eq!(name, "mixed case");
    assert_eq!(price, 900);
    // A caller who means to throw a value away says so: `let _ =` is the
    // visible, deliberate discard the lint accepts.
    let _ = normalize("  throwaway  ");
    println!("{name} pays {price}");
}
```

## Non-idiomatic

```rust
// No annotation: a discarded return value compiles in total silence.
fn normalize(input: &str) -> String {
    input.trim().to_lowercase()
}

fn main() {
    let raw = String::from("  MiXeD Case  ");
    normalize(&raw);
    assert_eq!(raw, "  MiXeD Case  ");

    // For contrast, the same mistake against std's annotated API does warn
    // (`unused_must_use`): exactly the protection `normalize` lacks.
    raw.trim().to_lowercase();

    println!("nothing warned at the first call; raw is still {raw:?}");
}
```

Worse: `normalize(&raw);` reads like an in-place fix, but the `String` it
returns is dropped on the spot and `raw` keeps its spaces and capitals — and the
compiler says nothing, because `unused_must_use` fires only when the function,
its return type, or the expression carries `#[must_use]`. The std line in the
same block proves the gap: discarding `to_lowercase()` warns "unused return
value of `str::<impl str>::to_lowercase` that must be used", because std
annotates the methods whose return value *is* the operation's result. Add the
annotation to your own API and every careless call site becomes that warning,
with the `= "msg"` form printing the author's explanation underneath it. The
escape hatch stays deliberate: rustc's own suggestion for a caller who means it
is `let _ = ...`, which consumes the value and silences the lint in plain sight.

## Related

- [return-values-not-out-params](return-values-not-out-params.md) — the API shape this protects: when the
  result comes back as a return value rather than an out-parameter,
  `#[must_use]` is what makes a discarded result loud
- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — `Result` is std's flagship
  `#[must_use]` type; the same lint that stops a swallowed error stops a domain
  discard
- [mutate-through-mut-references](mutate-through-mut-references.md) — the opposite contract: mutation through
  `&mut` makes discarding the return value legitimate, so the annotation would
  be noise

## Sources

Upstream: <https://github.com/ralfbiedert/cheats.rs>

- cheats.rs — content/\_index.md, "Tooling Directives" (#tooling-directives),
  `#[quality]` attributes table: `#[must_use = "msg"]` "Makes compiler check
  return value is *processed* by caller" — a compiler-enforced contract on the
  return value, with the message string as the context handed to the caller who
  breaks it
