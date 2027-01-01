<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/interpreter-in-rust.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Interpreter in Rust — alive as a problem, dead as a scaffold: a recursive enum plus one `eval` match is the idiomatic rendering, while class-per-grammar-rule vanishes and the parse half becomes plain functions *(contested)*

> TL;DR: expressing recurring problems as sentences in a mini-language is a
> living, valuable design move — and its Rust rendering is so plain (recursive
> enum for the grammar, `match` for interpretation, a recursive-descent function
> per grammar rule for parsing) that the Gang of Four's (GoF) Interpreter
> machinery — the Expression class hierarchy, the shared Context — has nothing
> left to contribute.

## The pattern (OOP origin)

### Intent

Given a language, define a representation for its grammar together with an
interpreter that uses the representation to interpret sentences in the
language.[^1]

### Motivation

When a particular kind of problem occurs often enough, and the solutions can be
written as sentences in a simple language — arithmetic constraints, query
filters, template directives — it pays to build the language: define a grammar,
represent each grammar rule as a class, and let trees of those objects *be* the
programs. GoF's rendering is literally class-per-production: terminal and
nonterminal expression subclasses of one abstract expression, each with an
`interpret(context)` method.[^1]

### Structure

```text
                        +----------------------+
                        |  AbstractExpression  |
                        |  + interpret(ctx)    |
                        +----------------------+
                          ^                ^
             +------------+    +-----------+-----------+
     +---------------+     +---------------------+
     | TerminalExpr  |     | NonterminalExpr     |   holds children:
     | interpret:    |     | interpret:          |   [AbstractExpression]
     | leaf rule     |     | recurses to children|
     +---------------+     +---------------------+

   Client: builds the sentence-tree once -->  tree.interpret(context)
```

### Consequences

Grammars map mechanically to code, new "sentences" need no new classes, and the
tree is easy to extend with operations… but GoF admits the pattern breaks down
for complex grammars (the class explosion) and encourages optimizing into loops
and functions — which is where Rust starts.[^1]

## The Rust rendering

The pattern arrives in Rust pre-split into its two honest halves — *parse* (text
to tree) and *interpret* (tree to value) — and neither half runs the pattern's
machinery.

The interpret half renders as data plus one recursive `match`: an abstract
syntax tree (AST) is a recursive enum — one variant per grammar rule, exactly
the leaf/nonterminal distinction, but as tagged data rather than a class
hierarchy — and interpretation is a function matching on it, the `Interpret()`
method reduced to an arm per production.[^5] That is also what the pattern
literature for Rust converges on: define the grammar, parse into an enum-based
AST, evaluate it with pattern matching, return `Result` for invalid input and
runtime failures.[^6]

The parse half collapses the way compilers actually do it: a recursive-descent
function per non-terminal, no expression objects at all until a tree is
genuinely needed. The Community book's Interpreter is exactly that — a
context-free grammar for infix arithmetic, then a small struct wrapping a
character iterator with one method per production translating infix to postfix,
panicking on syntax errors rather than conducting an object orchestra.[^2] And
the flagship proof that this scales past toy examples: `rustc` itself parses
through hand-written recursive-descent `parse_*` functions with small variable
lookahead, not a pattern hierarchy or a generated table machine.[^3] [^4]

A config-file filter language, both halves in one screen:

```rust,warn
struct Read {
    name: String,
    depth: u32,
}

// The grammar as data: one enum variant per production. This replaces
// GoF's AbstractExpression hierarchy — the tree is tagged, not subclassed.
enum Spec {
    MinDepth(u32),
    NameHas(String),
    And(Box<Spec>, Box<Spec>),
}

// Interpretation: one recursive match; the Interpret() method, data-shaped.
fn matches(spec: &Spec, read: &Read) -> bool {
    match spec {
        Spec::MinDepth(n) => read.depth >= *n,
        Spec::NameHas(s) => read.name.contains(s),
        Spec::And(left, right) => matches(left, read) && matches(right, read),
    }
}

// The parse half: recursive descent, one function per production —
// spec = clause ("&" clause)*
fn parse(text: &str) -> Result<Spec, String> {
    let mut clauses = text.split('&');
    let mut spec = parse_clause(clauses.next().ok_or("empty spec")?)?;
    for clause in clauses {
        spec = Spec::And(Box::new(spec), Box::new(parse_clause(clause)?));
    }
    Ok(spec)
}

// clause = "depth>=" digits | "name~" text
fn parse_clause(text: &str) -> Result<Spec, String> {
    let text = text.trim();
    if let Some(rest) = text.strip_prefix("depth>=") {
        let depth = rest
            .trim()
            .parse::<u32>()
            .map_err(|_| format!("bad depth bound: {rest}"))?;
        Ok(Spec::MinDepth(depth))
    } else if let Some(rest) = text.strip_prefix("name~") {
        Ok(Spec::NameHas(rest.trim().to_string()))
    } else {
        Err(format!("unknown clause: {text}"))
    }
}

fn main() {
    let spec = parse("depth>=30 & name~phage").expect("valid spec");

    let phage_deep = Read {
        name: "phage-lambda".to_string(),
        depth: 44,
    };
    let phage_shallow = Read {
        name: "phage-lambda".to_string(),
        depth: 12,
    };
    let bacillus_deep = Read {
        name: "bacillus".to_string(),
        depth: 99,
    };

    assert!(matches(&spec, &phage_deep));
    assert!(!matches(&spec, &phage_shallow));
    assert!(!matches(&spec, &bacillus_deep));

    // Errors come back as values; no interpret-time surprises from a
    // half-built tree of expression objects.
    assert!(parse("depth>=deep").is_err());
    assert!(parse("").is_err());
    println!("a mini-language: parse to an enum, interpret by match, no classes");
}
```

Why the rendering takes this shape: an AST is a *closed, finite* choice among
grammatical forms — precisely what a Rust enum tags and `match` dispatches
without a per-node vtable (the runtime dispatch table); and the grammar rules
are not independently extensible units (the premise of subclass-per-rule) but
one authored artifact that compiles together. Rust's discipline then pulls the
two halves apart: parsing is total-ish text processing returning `Result`,
interpretation is a total function on the enum — GoF's `interpret` returning
`Object` never got that guarantee.[^5] [^6] The write-time rule — reach for a
mini-language when ad-hoc branching keeps recurring — is
[express-problems-as-mini-language](../../../rust-review/references/idioms/express-problems-as-mini-language.md).

*(contested)* **Position one — the pattern is alive; the language merely renamed
its parts.** The community treatments keep the name and teach the design move:
recurring problem instances, a grammar, a tree, an evaluator — "the AST is a
recursive enum; evaluation is a recursive function over it," a structure
underpinning every compiler, template engine, query language, and rule
engine.[^5] Filter specs, query predicates, and templating genuinely recur, and
building the mini-language is a real decision with the same payoff GoF
advertised.[^1] On this reading the note above *is* the Interpreter pattern
alive: the pattern intact, the scaffolding traded for the language's own tags
and arms.

**Position two — what survives is the problem, not the pattern.** Every element
GoF contributed — class-per-production, the shared mutable `Context`,
`interpret()` returning an untyped value — is rejected by the Rust renderings
that keep the name: the Community book's "Interpreter" ships zero expression
classes,[^2] and rustc's parser, the canonical large-scale case, is
recursive-descent functions producing enums,[^3] [^4] the opposite of the
pattern's inheritance architecture. What is actually being practiced is ordinary
data-oriented design — parse, then evaluate — and GoF's contribution reduces to
"consider writing a DSL," which the write-time rule
[express-problems-as-mini-language](../../../rust-review/references/idioms/express-problems-as-mini-language.md) states better. Calling the finished
product "the Interpreter pattern" preserves a 1994 vocabulary at the cost of
implying a scaffold nobody builds.

## When it earns its keep

- The same problem arrives repeatedly written out as repetitive steps — filter
  specs, permission expressions, alert rules — so a sentence in a tiny grammar
  beats another round of nested `if`.[^1]
- Non-programmers author the rules: a config-file or query language with a parse
  step gives validation errors as values and a testable contract (this note's
  `Spec`).
- The tree itself has value beyond one pass: pretty-printing, optimization, or
  transformation become further `match`es over the same enum.[^5] [^6]

## When the language ate it

- The Expression class hierarchy: one enum, variants per production; the
  terminal/nonterminal split is payload, not subclass.[^5]
- The pattern's bundling of parse and interpret: separate them — recursive
  descent (rustc's own route) or dedicated parser tooling for the text half, a
  pure function for the value half.[^3] [^4]
- GoF's escape hatch for complex grammars ("optimize into loops and function
  calls"):[^1] in Rust that *is* the default rendering, so the pattern's center
  of mass — the object structure — never has to exist.
- One-off branching that only *looks* like a language: if the grammar has one
  sentence, write the `if`.

## Related

- [express-problems-as-mini-language](../../../rust-review/references/idioms/express-problems-as-mini-language.md) — the write-time rule: build the
  mini-language when ad-hoc branching recurs

- [visitor-in-rust](visitor-in-rust.md) — operations over the tree you built: arms, not visitors

- [command-in-rust](command-in-rust.md) — sentences as *actions* instead of predicates; the
  deferred-execution half swapped in

- [template-method-in-rust](template-method-in-rust.md) — fixed structure, varying parts: the same trade
  in inheritance shape

- [state-in-rust](state-in-rust.md) — parsers live at this machine too: the token stream is a
  finite-state machine (FSM) before it is a tree

- [skip-gof-patterns-rust-features-cover](../../../rust-review/references/idioms/skip-gof-patterns-rust-features-cover.md) — the scaffold (expression classes,
  shared context) is language-covered; what remains is the decision to write the
  mini-language

## References

[^1]: Gamma, Helm, Johnson, Vlissides. *Design Patterns: Elements of Reusable
    Object-Oriented Software*. Addison-Wesley, 1994. ISBN 0-201-63361-2.
    (Intent, recurring-problem motivation, class-per-grammar-rule structure,
    complex-grammar breakdown and the optimize-into-functions advice.)

[^2]: rust-unofficial. *Patterns* (Community Patterns Idea Book) —
    *Interpreter*: problem-as-simple-language framing, the infix-to-postfix
    context-free grammar, and the solution as a recursive-descent parser with
    one method per production over a character iterator:
    <https://github.com/rust-unofficial/patterns/blob/main/src/patterns/behavioural/interpreter.md>
    — attributed paraphrase (MPL-2.0).

[^3]: The Rust Compiler Development Guide — Lexing and parsing: parsing lives in
    `rustc_parse`, entered through the `parse_*` functions:
    <https://rustc-dev-guide.rust-lang.org/the-parser.html>.

[^4]: users.rust-lang.org, "What type of parser does the Rust compiler use?" —
    the answer describing it as a hand-written recursive-descent parser with
    small, variable lookahead, pointing at the `rustc_parse/src/parser` sources:
    <https://users.rust-lang.org/t/what-type-of-parser-does-the-rust-compiler-use/71430>.

[^5]: Montana State University PL design course material — Tree-Walking
    Interpreters: the AST as a recursive enum and evaluation as a recursive
    function matching on it, contrasted with modeling each grammar rule as a
    class:
    <https://dmlab.cs.montana.edu/users/murphy/books/pl-design/eval/tree-walking.html>.

[^6]: Software Patterns Lexicon — Interpreter Pattern with Expression Trees in
    Rust: the idiomatic recipe as grammar, enum-based AST, evaluation by pattern
    matching, and `Result`-based error handling; exhaustive matching and
    ownership as the reasons enums beat the OO class hierarchy:
    <https://softwarepatternslexicon.com/rust/behavioral-design-patterns-in-rust/interpreter-pattern-using-expression-trees>.
