<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/phase-split-read-write-borrows.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Split methods into read-then-write phases instead of fighting the borrow checker inside one method

> TL;DR: finish all reads as `&self` helpers returning plain values, then commit
> the writes in one thin `&mut self` step — do not mix them inside one big
> mutable method.

## Use when / avoid when

Avoid when:

- A `&mut self` method wants to call `&self` helpers while a mutable borrow
  taken inside the method is still live (a `last_mut()` slot, an iterator, the
  vector you just pushed into) — the compiler answers E0502.
- You catch yourself re-typing a helper's lookup logic "inline on the raw
  fields" just to keep one big mutable method compiling.
- The mutable region of a method spans its whole body, so every future addition
  risks the same fight.

Use instead:

- Expressions and inspections as `&self` methods that return plain values —
  resolved numbers, looked-up entries.
- One thin `&mut self` method: call the read side, hold the results as locals,
  then mutate; the write phase is the only `&mut` step.
- Inside a single body, order reads before writes: end every read into a local
  before taking the mutable borrow.
- When no temporal split helps and helpers keep borrowing the whole struct,
  split the struct itself instead.

## Idiomatic

```rust,run
struct Calculator {
    memory: Vec<f64>,
    current_value: f64,
}

impl Calculator {
    fn new() -> Self {
        Self {
            memory: Vec::new(),
            current_value: 0.0,
        }
    }

    // Read phase: `result<n>` resolves against history using only `&self`.
    fn resolve(&self, term: &str) -> Result<f64, String> {
        if let Some(index) = term.strip_prefix("result") {
            let back: usize = index
                .trim()
                .parse()
                .map_err(|_| format!("Invalid result reference: {term}"))?;
            if back == 0 {
                return Ok(self.current_value);
            }
            let pos = self
                .memory
                .len()
                .checked_sub(back)
                .ok_or_else(|| String::from("Invalid result index"))?;
            return self
                .memory
                .get(pos)
                .copied()
                .ok_or_else(|| String::from("Invalid result index"));
        }
        term.parse::<f64>()
            .map_err(|_| format!("Invalid token: {term}"))
    }

    fn sum(&self, expression: &str) -> Result<f64, String> {
        let parts: Vec<&str> = expression.split_whitespace().collect();
        let [left, op, right] = parts.as_slice() else {
            return Err(String::from("expected `<term> <op> <term>`"));
        };
        let a = self.resolve(left)?;
        let b = self.resolve(right)?;
        match *op {
            "+" => Ok(a + b),
            "-" => Ok(a - b),
            _ => Err(format!("Unknown operator: {op}")),
        }
    }

    // Write phase: the only `&mut self` step, after reads are plain values.
    fn evaluate(&mut self, expression: &str) -> Result<f64, String> {
        let result = self.sum(expression)?;
        self.memory.push(result);
        self.current_value = result;
        Ok(result)
    }
}

fn main() {
    let mut calc = Calculator::new();
    assert_eq!(calc.evaluate("2 + 3").ok(), Some(5.0));
    assert_eq!(calc.evaluate("result0 + 1").ok(), Some(6.0));
    println!("history: {:?}", calc.memory);
}
```

`resolve` and `sum` borrow `&self` and hand back plain `f64`s; `evaluate` is the
whole write phase — one value in, `push` and `current_value` assignment out. No
read helper call sits inside a live mutable borrow, so the borrow checker never
has two claims to arbitrate, and the mutation lives in exactly one visible
place.

## Non-idiomatic

```rust,ignore
// fails: cannot borrow `*self` as immutable because it is also borrowed as mutable
struct Calculator {
    memory: Vec<f64>,
    current_value: f64,
}

impl Calculator {
    fn get_previous_result(&self, back: usize) -> Result<f64, String> {
        if back == 0 {
            return Ok(self.current_value);
        }
        let pos = self
            .memory
            .len()
            .checked_sub(back)
            .ok_or_else(|| String::from("Invalid result index"))?;
        self.memory
            .get(pos)
            .copied()
            .ok_or_else(|| String::from("Invalid result index"))
    }

    // One mutable method: the slot borrow stays live across the read helper.
    fn evaluate(&mut self, expression: &str) -> Result<f64, String> {
        let value: f64 = expression
            .split_whitespace()
            .next()
            .ok_or_else(|| String::from("empty expression"))?
            .parse()
            .map_err(|_| String::from("Invalid token"))?;
        let slot = self
            .memory
            .last_mut()
            .ok_or_else(|| String::from("empty history"))?;
        let prev = self.get_previous_result(0)?;
        *slot += prev + value;
        self.current_value = *slot;
        Ok(*slot)
    }
}

fn main() {
    let mut calc = Calculator {
        memory: vec![1.0],
        current_value: 1.0,
    };
    println!("total: {}", calc.evaluate("4").unwrap());
}
```

Worse — and the shape does not compile: with `slot`, a `&mut` into
`self.memory`, still live, calling `self.get_previous_result` reborrows `*self`
immutably (E0502). The book's own escape from this fight is a hack that *does*
compile and shows the real cost: `BadCalculator::parse_and_evaluate` comments
out the helper call ("we're already mutably borrowed!") and re-implements the
lookup against `let memory = &self.memory; let current = self.current_value;` —
duplicated logic that will drift from the helper, inside a method so tangled the
book's example degenerates to returning a placeholder `42.0`. Splitting by time
(read everything into values, then write) keeps reads shareable and leaves one
obvious mutation site.

## Related

- [split-large-structs-for-independent-borrows](split-large-structs-for-independent-borrows.md) — the spatial fix when the
  method split will not do: separate the data instead of the phases
- [avoid-clone-to-satisfy-borrow-checker](avoid-clone-to-satisfy-borrow-checker.md) — the other shortcut for the same
  conflict, which hides it behind a diverging copy
- [no-self-referential-structs](no-self-referential-structs.md) — the same "restructure, don't fight" instinct
  applied to struct shape

## Sources

Upstream:
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- Design-Patterns-and-Best-Practices-in-Rust —
  ch4/bad-calculator/src/fighting_borrow_checker.rs:
  `BadCalculator::parse_and_evaluate` (`&mut self`) comments out
  `self.get_previous_result(*index)` ("But we can't do this - we're already
  mutably borrowed!") and hand-copies the lookup over `&self.memory` and
  `self.current_value`; the book's `Calculator` instead runs `tokenize` and
  `evaluate_tokens` on `&self` and keeps `evaluate(&mut self)` as tokenize →
  evaluate → `memory.push(result)`, `current_value = result`
