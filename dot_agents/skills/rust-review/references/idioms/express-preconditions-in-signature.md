<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/express-preconditions-in-signature.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Put preconditions into parameter types so the caller proves them once

> TL;DR: if a function's first act is unpacking a parameter, the precondition
> belongs in the signature — take the proven value and make each caller resolve
> absence once, in its own control flow, where it has the context to decide what
> absence means.

## Use when / avoid when

Use when:

- You are about to write a body whose first line unpacks its input —
  `fn f(walrus: Option<Walrus>)` followed immediately by a `match` / early
  return: the type advertises absence while the body refuses it.
- You are defining an internal function in an app or crate-internal module where
  every caller is visible and reviewable: let the type checker perform the check
  once per call site instead of re-running it every call.
- A predicate checks a fact in one function that another function then assumes —
  `is_string_literal(s)` here, `&s[1..s.len() - 1]` there: fold the extraction
  into the checker and return what the type proves
  (`string_literal_contents(s) -> Option<&str>`).

Avoid when:

- You are designing a published API boundary: outside callers cannot be forced
  to prove anything, so the boundary checks and reports at runtime (`Result`,
  `TryFrom`) instead of trusting their types —
  [use-tryfrom-for-fallible-conversions](use-tryfrom-for-fallible-conversions.md) is that boundary's shape.
- The callee genuinely handles absence differently — a fallback, a distinct
  result — then `Option` in the signature is honest information, not a hidden
  precondition.
- The precondition does not fit any parameter type (it spans two arguments, say)
  or the proof costs callers more than the callee's one-line check: a
  documented, checked loose parameter beats proof plumbing.

## Idiomatic

```rust
struct User {
    name: String,
}

fn find_user<'a>(users: &'a [User], name: &str) -> Option<&'a User> {
    users.iter().find(|user| user.name == name)
}

// The signature states what the callee needs, proven: a `User`, not a
// promise that the option will be `Some`.
fn greet(user: &User) -> String {
    format!("hello, {}", user.name)
}

fn main() {
    let users = vec![User {
        name: String::from("ada"),
    }];

    // The caller proves the precondition once, in its own control flow --
    // the call site has the context to decide what "no user" means.
    let Some(user) = find_user(&users, "ada") else {
        println!("no user, skipping the greeting");
        return;
    };
    assert_eq!(greet(user), "hello, ada");
}
```

## Non-idiomatic

```rust
struct User {
    name: String,
}

fn find_user<'a>(users: &'a [User], name: &str) -> Option<&'a User> {
    users.iter().find(|user| user.name == name)
}

fn greet(user: Option<&User>) -> String {
    let user = match user {
        Some(it) => it,
        None => return String::new(),
    };
    format!("hello, {}", user.name)
}

fn main() {
    let users = vec![User {
        name: String::from("ada"),
    }];
    // A missing user silently becomes the empty greeting -- indistinguishable
    // from a user whose name formats to nothing.
    assert_eq!(greet(find_user(&users, "grace")), "");
}
```

Worse, in rust-analyzer's exact BAD shape (`frobnicate(walrus: Option<Walrus>)`
with the `match`/`return` inside): the type says absence is a value the callee
accepts, the body says it is not, and the contradiction is resolved by throwing
away the `None` arm — so the caller never gets to say what absence should *do*.
"This makes control flow explicit at the call site," the rationale runs;
"call-site has more context, it often happens that the precondition falls out
naturally or can be bubbled up higher in the stack."

The same section draws the corollary for facts split across functions: "avoid
splitting precondition check and precondition use across functions." The BAD
pair `is_string_literal(s) -> bool` + `&s[1..s.len() - 1]` in the caller checks
the index boundaries in one function and relies on them in another; the GOOD
pair returns `Option<&str>` from `string_literal_contents` so check and use live
in the same block and the proof rides inside the type. Rationale: "non-local
code properties degrade under change" — a non-local proof breaks silently when
either side is edited, while a type-checked parameter breaks at compile time.
The whole rule presumes in-tree callers (callers in the same codebase), which is
exactly why it is a project convention rather than a library-API rule: a
published crate cannot demand proofs from code it does not review, and validates
at its boundary instead.

## Related

- [push-control-flow-to-caller](push-control-flow-to-caller.md) — the source's special case of this rule: the
  condition itself, not just its type, moves to the call site
- [validate-newtypes-at-construction](validate-newtypes-at-construction.md) — where the type's proof obligation is
  discharged: a validating constructor makes every existing value legal
- [use-tryfrom-for-fallible-conversions](use-tryfrom-for-fallible-conversions.md) — the boundary handoff: raw input
  proves itself into the parameter type through `TryFrom`
- [encode-typestate-in-generic-parameter](encode-typestate-in-generic-parameter.md) — the same rule spoken in a generic
  parameter; its `## Related` points back here
- [replace-bool-params-with-named-types](replace-bool-params-with-named-types.md) — the same principle for flags: what
  the type permits, the code never has to check

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer>

- rust-analyzer — docs/book/src/contributing/style.md, "Function Preconditions":
  GOOD `fn frobnicate(walrus: Walrus)` vs BAD
  `fn frobnicate(walrus: Option<Walrus>)` matching the `None` into a silent
  return; rationale "this makes control flow explicit at the call site.
  Call-site has more context, it often happens that the precondition falls out
  naturally or can be bubbled up higher in the stack"; the corollary "avoid
  splitting precondition check and precondition use across functions" with
  `string_literal_contents(s) -> Option<&str>` GOOD vs
  `is_string_literal(s) -> bool` plus caller-side `&s[1..s.len() - 1]` BAD,
  rationale "non-local code properties degrade under change"
