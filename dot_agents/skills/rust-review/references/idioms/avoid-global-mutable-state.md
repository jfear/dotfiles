<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/avoid-global-mutable-state.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Thread state through arguments instead of GoF Singleton globals

> TL;DR: make the state a value you pass — inject config at construction, hand
> the struct to every function that needs it; a Singleton global is mutable
> state every component depends on invisibly.

## Use when / avoid when

Thread state through arguments when:

- A "singleton" is really just shared context — variables, history, a config —
  and the call tree starts in `main`: create the value there and pass
  `&mut Calculator` (or inject a `CalculatorConfig`) into everything that uses
  it.
- You need two independent runs: tests, multiple users, a calculator per
  session. Injected instances give each run fresh state; globals give each run
  the previous one's leftovers.
- Thread safety matters: a `Mutex` *inside* one owned struct keeps locking an
  implementation detail, while scattered `static Mutex<…>` makes every function
  a stakeholder.

Only then consider a global when:

- The access point truly cannot take an argument — a logging macro or a
  third-party callback with a fixed signature — and even then initialize it
  safely via `OnceLock`/`Mutex` ([lazy-init-globals-with-once-lock](lazy-init-globals-with-once-lock.md)); the
  Singleton reference itself concedes a global is "perceived as unsafe" and that
  the safe implementation is "using NO global variables at all".

## Idiomatic

```rust,run
use std::collections::HashMap;

#[derive(Debug, Clone)]
struct CalcConfig {
    precision: usize,
}

impl Default for CalcConfig {
    fn default() -> Self {
        Self { precision: 2 }
    }
}

impl CalcConfig {
    fn high_precision() -> Self {
        Self { precision: 8 }
    }
}

struct Calculator {
    config: CalcConfig, // injected at construction, never fetched globally
    variables: HashMap<String, f64>,
    history: Vec<String>,
}

impl Calculator {
    fn new(config: CalcConfig) -> Self {
        Self {
            config,
            variables: HashMap::new(),
            history: Vec::new(),
        }
    }

    fn set_variable(&mut self, name: &str, value: f64) {
        self.variables.insert(name.to_string(), value);
    }

    fn evaluate(&mut self, expr: &str) -> Result<f64, String> {
        let mut parts = expr.split_whitespace();
        let left = self.resolve(parts.next().ok_or("empty expression")?)?;
        let op = parts.next().ok_or("missing operator")?;
        let right = self.resolve(parts.next().ok_or("missing right operand")?)?;
        let result = match op {
            "+" => left + right,
            "-" => left - right,
            "*" => left * right,
            "/" => {
                if right == 0.0 {
                    return Err("division by zero".to_string());
                }
                left / right
            }
            other => return Err(format!("unknown operator: {other}")),
        };
        self.history.push(expr.to_string());
        Ok(result)
    }

    fn resolve(&self, token: &str) -> Result<f64, String> {
        token.parse::<f64>().or_else(|_| {
            self.variables
                .get(token)
                .copied()
                .ok_or_else(|| format!("unknown variable: {token}"))
        })
    }

    fn report(&self, value: f64) -> String {
        format!("{value:.*}", self.config.precision)
    }
}

// A "session" receives the calculator; it names no global anywhere.
fn run_session(calc: &mut Calculator) -> String {
    calc.set_variable("x", 10.0);
    let sum = calc.evaluate("x + 5").expect("valid expression");
    calc.report(sum)
}

fn main() {
    let mut first = Calculator::new(CalcConfig::default());
    let mut second = Calculator::new(CalcConfig::high_precision());
    assert_eq!(run_session(&mut first), "15.00");
    // the second instance is untouched by the first session: fresh variables,
    // fresh history — with globals this line inherited session one's state
    assert_eq!(run_session(&mut second), "15.00000000");
    assert_eq!(second.history.len(), 1);
    println!("state threaded per instance, config injected at construction");
}
```

This is the shape the Packt book converges on twice. Its ch4 file presents the
global calculator, then a "BETTER APPROACH: Explicit state management" — a
`Calculator` owning `variables`, `history`, `last_result` as plain fields with
`&mut self` methods. Its ch5 `config.rs` goes on to replace the Singleton
configuration with a `CalculatorConfig` struct: `Default` for the normal case,
named factories (`scientific()`, `engineering()`) for the variants, injected via
`CalculatorPool::new(config)`, and shared by `Arc<CalculatorConfig>` when
several instances need the same one. The Singleton book agrees from the other
side: the safe way is "NO global variables at all and passing everything around
through function arguments. The oldest living variable is an object created at
the start of the `main()`".

## Non-idiomatic

```rust
use std::collections::BTreeMap;
use std::sync::Mutex;

// Any code can reach these; the ch4 bad calculator does the same with
// lazy_static (a HashMap cannot sit in a plain static, which is its own clue).
static VARIABLES: Mutex<BTreeMap<String, f64>> = Mutex::new(BTreeMap::new());
static HISTORY: Mutex<Vec<String>> = Mutex::new(Vec::new());

fn set_variable(name: &str, value: f64) {
    VARIABLES.lock().unwrap().insert(name.to_string(), value);
}

fn resolve(token: &str) -> Result<f64, String> {
    if let Ok(n) = token.parse::<f64>() {
        return Ok(n);
    }
    VARIABLES
        .lock()
        .unwrap()
        .get(token)
        .copied()
        .ok_or_else(|| format!("unknown variable: {token}"))
}

fn evaluate(expr: &str) -> Result<f64, String> {
    let mut parts = expr.split_whitespace();
    let left = resolve(parts.next().ok_or("empty expression")?)?;
    let op = parts.next().ok_or("missing operator")?;
    let right = resolve(parts.next().ok_or("missing right operand")?)?;
    let result = match op {
        "+" => left + right,
        "*" => left * right,
        other => return Err(format!("unknown operator: {other}")),
    };
    HISTORY.lock().unwrap().push(expr.to_string());
    Ok(result)
}

fn main() {
    set_variable("x", 10.0);
    assert_eq!(evaluate("x + 5").unwrap(), 15.0);
    // A supposedly independent second run only works because the first ran:
    // `x` and the history entry leak across the imaginary session boundary.
    assert_eq!(evaluate("x * 2").unwrap(), 20.0);
    assert_eq!(HISTORY.lock().unwrap().len(), 2);
    println!("globals outlive the scope that set them");
}
```

Worse, and the Packt book's own comment names the four costs: "Hard to test" —
two tests cannot have clean state, as the second `evaluate` above depends on the
first run's `set_variable`; "Thread safety concerns" — every function is now a
critical section, and lock order between `VARIABLES` and `HISTORY` is a
convention nobody enforces; "Difficult to reason about program behavior" —
signatures lie, `evaluate("x * 2")` takes no state but reads and writes plenty;
"Tight coupling between components" — any module can reach any field, so the
invariant lives nowhere. The GoF (Gang of Four design-patterns book) framing is
what smuggles this in: the Singleton book defines the pattern as "a global
mutable object" and immediately notes it "can be perceived as unsafe" — Rust's
answer to that perception is to refuse the global, not to lock it.

## Related

- [lazy-init-globals-with-once-lock](lazy-init-globals-with-once-lock.md) — the other half: when a static genuinely
  cannot be threaded, initialize it safely instead of `static mut`
- [prefer-mut-plumbing-over-rc-refcell](prefer-mut-plumbing-over-rc-refcell.md) — the same discipline at value level:
  explicit `&mut` beats ambient shared state
- [wrap-shared-mutability-at-boundary](wrap-shared-mutability-at-boundary.md) — if the state must be shared and
  mutable, one newtype owns the lock instead of every function
- [intern-shared-immutable-state-with-rc](intern-shared-immutable-state-with-rc.md) — immutable config shared by many
  instances: `Arc` the value, no global needed

## Sources

Upstream: <https://github.com/RefactoringGuru/design-patterns-rust>,
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- design-patterns-rust — creational/singleton/how-to-create/README.md: Singleton
  "in terms of Rust … is a `static mut` item" requiring `unsafe`, so "the
  pattern can be perceived as unsafe"; the `local.rs` section: "A safe way to
  implement Singleton in Rust is using NO global variables at all and passing
  everything around through function arguments"; the `log` crate as the
  real-world global it makes necessary
- Design-Patterns-and-Best-Practices-in-Rust —
  ch4/bad-calculator/src/global_state.rs: `lazy_static!` mutexes for
  `VARIABLES`, `HISTORY`, `LAST_RESULT` with free functions, then "BETTER
  APPROACH: Explicit state management" — an owned `Calculator`; the comment
  lists the costs: hard to test, thread safety, hard to reason, tight coupling
- Design-Patterns-and-Best-Practices-in-Rust —
  ch5/correct-calculator/src/config.rs: "Configuration (alternative to
  Singleton)" — `CalculatorConfig` with `Default` and
  `scientific()`/`engineering()` factories, `CalculatorPool` sharing an
  `Arc<CalculatorConfig>`; a `static CONFIG: OnceLock<…>` kept only as the
  labeled last resort for "If we need a global configuration"
