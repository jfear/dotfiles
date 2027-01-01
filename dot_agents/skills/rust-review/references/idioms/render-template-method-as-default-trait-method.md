<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/render-template-method-as-default-trait-method.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Render Template Method as a default trait method calling required methods; accept that Rust has no super-call

> TL;DR: the algorithm skeleton is a default method that calls required and
> defaulted steps; an `impl` overrides a step wholesale — Rust cannot name the
> default an override replaced, and that constraint must be designed for, not
> worked around with inheritance machinery.

## Use when / avoid when

Use when:

- You are porting a Gang of Four (GoF) template-method sketch and reach for an
  abstract base class: the Rust rendering is one trait whose template is a
  default method — design-patterns-rust defines the pattern as "a default
  implementation of a trait method that defines a skeleton of an algorithm, and
  other methods can be redefined in concrete types".
- The step *order* is fixed but some steps vary per type: Design Patterns and
  Best Practices in Rust (DPBP) ch7's `ExpressionEvaluator::evaluate` default
  chains tokenize → validate → parse → evaluate, leaving `parse` and
  `evaluate_parsed` as the required steps each evaluator implements.
- Some steps are optional extensions: give them a default body (empty, or a
  sensible string) and let impls override only the ones they care about.

Avoid when:

- The caller should swap the *whole* algorithm, not fill slots in a fixed one —
  that is strategy ([render-strategy-as-trait-or-closure](render-strategy-as-trait-or-closure.md)).
- You need true `super` semantics, where an override reuses the base step and
  extends it. Rust has no super-call: inside an override, `self.step(..)` and
  `Trait::step(self)` both re-enter *the override itself* (infinite recursion,
  and no compile error). Either accept wholesale replacement — DPBP ch7's
  override re-implements the base checks inline, its own comment says "Do the
  basic validation inline to avoid recursive calls" — or adopt ch8's counter
  move below.
- The shared "base" would be a struct holding state to inherit — behavior
  sharing goes in traits ([share-behavior-via-traits-not-struct-hierarchies](share-behavior-via-traits-not-struct-hierarchies.md)).

The contested part is exactly what to do about the missing super-call. The
dominant position is replacement: overrides *are* the step now, and shared logic
stays in the steps the impl does not override. DPBP ch8 gives the
counter-position its machinery: split each reusable step into a `base_*` default
(`base_validate_tokens` holds the logic) plus a thin overridable hook whose
default forwards to it (`validate_tokens` calls
`self.base_validate_tokens(tokens)`); an override then extends by calling the
base method first — "Instead of calling self, call the trait's default
implementation directly". That buys super-like reuse for the price of doubling
the step surface, and is worth it when overrides commonly *extend*; when they
commonly *replace*, the extra hook is ceremony. Both books keep the same trait
shape either way — the dispute is naming discipline, not a class system.

## Idiomatic

```rust,run
// The skeleton lives in the default body of `render`; concrete types fill
// only the required steps and, when they care, the `footer` hook.
trait Report {
    fn render(&self) -> String {
        let mut out = self.header();
        out.push('\n');
        out.push_str(&self.body());
        out.push('\n');
        out.push_str(&self.footer());
        out
    }

    fn header(&self) -> String {
        format!("report by {}", self.author())
    }

    fn footer(&self) -> String {
        String::new()
    }

    fn author(&self) -> String;
    fn body(&self) -> String;
}

struct Incident;

impl Report for Incident {
    fn author(&self) -> String {
        "ops".to_string()
    }

    fn body(&self) -> String {
        "disk full".to_string()
    }

    fn footer(&self) -> String {
        "-- end of incident --".to_string()
    }
}

struct Audit;

impl Report for Audit {
    fn author(&self) -> String {
        "compliance".to_string()
    }

    fn body(&self) -> String {
        "checks passed".to_string()
    }
}

fn client(report: &dyn Report) -> String {
    report.render()
}

fn main() {
    assert_eq!(
        Incident.render(),
        "report by ops\ndisk full\n-- end of incident --"
    );
    assert_eq!(client(&Audit), "report by compliance\nchecks passed\n");
    println!("one skeleton, two fills");
}
```

`render` is the algorithm: order fixed in one place, steps dispatched through
`self`, so each impl changes the steps without touching the skeleton —
design-patterns-rust's claim in executable form. `footer` is the hook: `Audit`
never mentions it and gets the empty default, `Incident` overrides it. Note what
neither impl can do: call the *replaced* default of any step from inside an
override — dispatch has only one slot per method.

## Non-idiomatic

```rust
// The no-super-call tax, paid the way DPBP ch7 pays it: the override copies
// every base check and appends its own rule.
trait Importer {
    fn import(&self, raw: &str) -> Result<Vec<String>, String> {
        self.check(raw)?;
        self.convert(raw)
    }

    fn check(&self, raw: &str) -> Result<(), String> {
        if raw.is_empty() {
            return Err("empty input".to_string());
        }
        if !raw.is_ascii() {
            return Err("non-ascii input".to_string());
        }
        Ok(())
    }

    fn convert(&self, raw: &str) -> Result<Vec<String>, String>;
}

struct Tsv;

impl Importer for Tsv {
    fn check(&self, raw: &str) -> Result<(), String> {
        // Base checks retyped, because calling the default it replaced is not
        // expressible: `self.check(raw)` here would recurse forever, and so
        // would `Importer::check(self)` — both name this override.
        if raw.is_empty() {
            return Err("empty input".to_string());
        }
        if !raw.is_ascii() {
            return Err("non-ascii input".to_string());
        }
        if !raw.contains('\t') {
            return Err("expected tab-separated input".to_string());
        }
        Ok(())
    }

    fn convert(&self, raw: &str) -> Result<Vec<String>, String> {
        Ok(raw.split('\t').map(String::from).collect())
    }
}

fn main() {
    assert_eq!(
        Tsv.import("a\tb").unwrap(),
        vec![String::from("a"), String::from("b")]
    );
    assert_eq!(Tsv.import("").unwrap_err(), "empty input");
    println!("one new rule cost three copied lines");
}
```

Worse — and legal, which is what makes it dangerous: the copied checks behave
correctly today, so nothing flags them. When the trait's default `check` later
gains a rule (a length cap, a header requirement), `Tsv` silently keeps running
the old version; the copy is now the bug. This is exactly where ch7's evaluator
stands, re-typing the paren-balance loop in its shunting-yard override. The ch8
revision turns replacement into extension with a naming discipline:
`base_validate_tokens` carries the reusable default, `validate_tokens` is a thin
hook whose default forwards to it, and the override begins
`self.base_validate_tokens(tokens)?` before adding its operand-count checks.
Adopt the split when overrides extend often; when they replace, keep the single
step and accept that overriding means rewriting — and keep the skeleton's shared
logic in steps *nobody overrides* rather than in copies.

## Related

- [share-behavior-via-traits-not-struct-hierarchies](share-behavior-via-traits-not-struct-hierarchies.md) — the default method is
  the trait answer to base-class reuse; this note is its sharpest edge
- [render-strategy-as-trait-or-closure](render-strategy-as-trait-or-closure.md) — the neighbor pattern: strategy swaps
  the whole algorithm, template method fixes the skeleton and varies steps
- [prefer-static-dispatch-trait-objects-when-open](prefer-static-dispatch-trait-objects-when-open.md) — DPBP ships
  `Box<dyn ExpressionEvaluator>` at its factory; generic clients skip vtable
  dispatch (the runtime method lookup a `dyn` trait object performs)
- [keep-public-traits-object-safe](keep-public-traits-object-safe.md) — required for the `Box<dyn Trait>` form of
  the evaluator factory
- [seal-traits-for-controlled-extension](seal-traits-for-controlled-extension.md) — sealing closes the implementor set,
  so it fits only when callers should not fill the steps

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust> ,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- design-patterns-rust — behavioral/template-method/README.md: the pattern as "a
  default implementation of a trait method that defines a skeleton of an
  algorithm, and other methods can be redefined in concrete types".
- Design-Patterns-and-Best-Practices-in-Rust —
  ch7/correct-calculator/src/template.rs: `ExpressionEvaluator` — `evaluate`
  default chaining `tokenize`/`validate_tokens` (defaulted) into
  `parse`/`evaluate_parsed` (required); `ShuntingYardEvaluator` overrides
  `validate_tokens` by re-implementing the base checks inline, commenting "Do
  the basic validation inline to avoid recursive calls".
- Design-Patterns-and-Best-Practices-in-Rust —
  ch8/correct-calculator/src/template.rs: the same trait reworked —
  `base_validate_tokens` holds the reusable default, `validate_tokens` defaults
  to calling it, and the shunting-yard override extends via
  `self.base_validate_tokens(tokens)?` with the comment "Instead of calling
  self, call the trait's default implementation directly".
