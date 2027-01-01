<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/express-problems-as-mini-language.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Express recurring problem instances as a mini-language when ad-hoc branching recurs

> TL;DR: when the same problem keeps arriving written out as repetitive steps —
> filter specs, formulas, selectors — define a small grammar plus an evaluator
> once, instead of growing a ladder of string-branching cases per shape.

## Use when / avoid when

Use when:

- "A problem occurs very often and requires long and repetitive steps to solve
  it": the patterns book's trigger — the instances are worth naming in their own
  language ("`2 + 4`" rather than a bespoke call per computation).
- You catch yourself adding another `if` to re-handle a new *shape* of the same
  input: with a grammar, a new shape is a grammar rule and one evaluator arm,
  not another pass over the string.
- The language stays tiny on purpose — the book's entire vocabulary is ten
  digits, `+`, `-` and two rules (`exp -> exp + term | exp - term | term`,
  `term -> 0..=9`).

Avoid when:

- The instance is one-off: direct code solves it once and never lies; a language
  pays grammar, parser, and error handling forever after.
- Instances are known at compile time: [collapse-boilerplate-with-macro-rules](collapse-boilerplate-with-macro-rules.md)
  — `macro_rules!` is the compile-time cousin — the book's `norm!(x,1,2)` beats
  "packing `x,1,2` into a `Vec` and calling a function" because expansion
  happens in the compiler.
- The language starts demanding precedence, error recovery, tooling: the
  patterns book itself points at grammar transforms (removing left recursion — a
  rule that starts with itself — and the Dragon Book) — that is parser-generator
  territory, past this note.
- Whatever you build, make it return errors: the book's toy panics on bad syntax
  ("`2-34`" and "`2+5-`" abort the program); product code returns `Result`
  ([propagate-errors-with-question-mark](propagate-errors-with-question-mark.md)).

And keep the book's own warning about the pattern's center of gravity: "this
pattern is about expressing problem instances in a more specific way and
implementing functions/classes/structs that solve these problem instances" — not
about grammar design. The evaluator may compute a value, emit postfix tokens
(operands first, operators after), or drive something else; the decision this
note covers is *whether to have the language at all*.

## Idiomatic

```rust,run
// Grammar (from the book):
//   exp  -> exp + term | exp - term | term
//   term -> a single ASCII digit
// The AST is a closed set: an enum, evaluated by one exhaustive match.
#[derive(Debug)]
enum Expr {
    Num(i64),
    Add(Box<Expr>, Box<Expr>),
    Sub(Box<Expr>, Box<Expr>),
}

impl Expr {
    fn eval(&self) -> i64 {
        match self {
            Expr::Num(n) => *n,
            Expr::Add(left, right) => left.eval() + right.eval(),
            Expr::Sub(left, right) => left.eval() - right.eval(),
        }
    }
}

struct Interpreter<'a> {
    it: std::iter::Peekable<std::str::Chars<'a>>,
}

impl<'a> Interpreter<'a> {
    fn new(source: &'a str) -> Self {
        Self {
            it: source.chars().peekable(),
        }
    }

    fn parse(&mut self) -> Expr {
        let ast = self.exp();
        if self.it.next().is_some() {
            panic!("trailing characters");
        }
        ast
    }

    // One term, then fold operators left-associatively.
    fn exp(&mut self) -> Expr {
        let mut left = self.term();
        loop {
            match self.it.peek().copied() {
                Some('+') => {
                    self.it.next();
                    let right = self.term();
                    left = Expr::Add(Box::new(left), Box::new(right));
                }
                Some('-') => {
                    self.it.next();
                    let right = self.term();
                    left = Expr::Sub(Box::new(left), Box::new(right));
                }
                Some(ch) => panic!("unexpected symbol '{ch}'"),
                None => return left,
            }
        }
    }

    fn term(&mut self) -> Expr {
        match self.it.next() {
            Some(ch) if ch.is_ascii_digit() => Expr::Num(ch as i64 - '0' as i64),
            _ => panic!("unexpected end of string"),
        }
    }
}

fn main() {
    assert_eq!(Interpreter::new("2+4").parse().eval(), 6);
    // Left-associative, like the book's postfix rendering "12-3+4-".
    assert_eq!(Interpreter::new("1-2+3-4").parse().eval(), -2);
    println!("the grammar solves every instance of the shape");
}
```

Adding `*` later is one enum variant, one loop arm, one `eval` arm — every
existing instance keeps solving identically, and the compiler's exhaustive
`match` flags the new variant everywhere it matters
([match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md)). The tree is closed, so an enum beats
`Box<dyn _>` trees ([render-composite-as-trait-object-tree](render-composite-as-trait-object-tree.md)), and the `Box`es
only tie the recursion ([box-recursive-types](box-recursive-types.md)). The book's own translator
emits postfix tokens instead of building this AST (the parsed expression tree);
that choice belongs to the solver, not to the decision this note is about.

## Non-idiomatic

```rust
// No language, just branching: one case per shape the code has met so far.
fn solve(spec: &str) -> i64 {
    if let Some((left, right)) = spec.split_once('-') {
        return left.parse().unwrap_or(0) - right.parse().unwrap_or(0);
    }
    if let Some((left, right)) = spec.split_once('+') {
        return left.parse().unwrap_or(0) + right.parse().unwrap_or(0);
    }
    spec.parse().unwrap_or(0)
}

fn main() {
    // The shapes the ladder knows:
    assert_eq!(solve("2+4"), 6);
    assert_eq!(solve("9-3"), 6);
    // The shape it does not: "2+3-4" splits at '-', then "2+3" is not a
    // number, so the operand silently defaults to 0. True answer: 1.
    assert_eq!(solve("2+3-4"), -4);
    println!("mixed operators evaluate to nonsense, without a compile error");
}
```

Worse: the ladder is *silent* about what it cannot do. Each arm assumes the rest
of the string is already a number, so the first mixed-operator instance computes
`0 - 4` and shrugs — and the fix people reach for is another `if`, then another,
until the branch order itself encodes precedence nobody wrote down. The same
growth in the language version is a grammar rule plus an evaluator arm, checked
by `match` exhaustiveness. `unwrap_or(0)` is doing damage control the parse step
should have refused outright; a grammar tells you exactly where an instance is
ill-formed instead of defaulting it into a wrong answer.

## Related

- [match-exhaustively-on-internal-enums](match-exhaustively-on-internal-enums.md) — the evaluator half: AST variants
  and the compiler-checked arms that keep them honest
- [render-composite-as-trait-object-tree](render-composite-as-trait-object-tree.md) — the open-tree cousin; a language's
  AST is closed, so the enum wins
- [box-recursive-types](box-recursive-types.md) — the mechanical requirement of a recursive AST
- [propagate-errors-with-question-mark](propagate-errors-with-question-mark.md) — what the parser should do where the
  toy panics
- [collapse-boilerplate-with-macro-rules](collapse-boilerplate-with-macro-rules.md) — `macro_rules!` compile-time
  mini-languages for instances known before runtime

## Sources

Upstream: <https://github.com/rust-unofficial/patterns>

- patterns — src/patterns/behavioural/interpreter.md: the trigger ("a problem
  occurs very often and requires long and repetitive steps"), the
  language/grammar/interpreter decomposition, the CFG over digits and `+`/`-`,
  the recursive-descent translator asserting `2+3` → `23+` and `1-2+3-4` →
  `12-3+4-` while panicking on syntactically wrong input (`2-34`, `2+5-`), and
  the Discussion's correction that the pattern is "about expressing problem
  instances in a more specific way" with solvers for them — including the
  `macro_rules!` `norm!` example whose point is that `norm!(x,1,2)` beats
  packing values into a `Vec`.
