<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/no-raw-pointer-caching.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Never cache raw pointers into growing collections

> TL;DR: a `*const T` / `*mut T` pointing into a `Vec` is invalidated by the
> next `push` that reallocates; store indices and re-resolve at the use site
> instead.

## Use when / avoid when

Avoid when:

- You stash a raw pointer to an element of a `Vec` (or `String`, `VecDeque`,
  anything that grows) to "look it up later": any `push` may reallocate and move
  the whole buffer, and dereferencing a cached pointer afterwards reads freed
  memory — undefined behavior, not merely a wrong value.
- You reach for `unsafe` pointers to appease the borrow checker over "references
  to previous results" (the calculator's `$1`/`$2`): the borrow checker is
  naming a real invalidation hazard, not an inconvenience.
- The code "works" because capacity is not yet reached — the book's demo runs
  clean for exactly ten expressions, then the eleventh push reallocates and
  every cached pointer silently dangles.

Use instead:

- A `usize` index into the collection, resolved with `Vec::get(i)` at the moment
  of use — valid no matter how many times the buffer has moved.
- Re-borrowing from the collection at the use site (`v.last()`,
  `v.iter().rev().nth(1)`), which is what the book's safe fix does.
- An `Rc`/`Arc` when you genuinely need shared views that outlive scopes: the
  value stays in one allocation everyone points at
  ([intern-shared-immutable-state-with-rc](intern-shared-immutable-state-with-rc.md)).

## Idiomatic

```rust,run
struct Expression {
    source: String,
    result: f64,
}

struct Calculator {
    history: Vec<Expression>,
    recent: Option<usize>,
    previous: Option<usize>,
}

impl Calculator {
    fn new() -> Self {
        Self {
            history: Vec::with_capacity(4),
            recent: None,
            previous: None,
        }
    }

    // References to earlier results resolve by index, at the point of use.
    fn slot(&self, which: u8) -> Option<&Expression> {
        match which {
            1 => self.recent,
            2 => self.previous,
            _ => None,
        }
        .and_then(|i| self.history.get(i))
    }

    fn recall(&self, which: u8) -> Result<f64, String> {
        self.slot(which)
            .map(|expr| expr.result)
            .ok_or_else(|| "no such previous expression".to_string())
    }

    fn evaluate(&mut self, expression: &str) -> Result<f64, String> {
        let result = if let Some(reference) = expression.strip_prefix('$') {
            let which = reference
                .parse::<u8>()
                .map_err(|_| "bad reference".to_string())?;
            self.recall(which)?
        } else {
            let mut parts = expression.split_whitespace();
            let left = parts
                .next()
                .ok_or_else(|| "missing operand".to_string())?
                .parse::<f64>()
                .map_err(|_| "invalid operand".to_string())?;
            let op = parts
                .next()
                .ok_or_else(|| "missing operator".to_string())?;
            let right = parts
                .next()
                .ok_or_else(|| "missing operand".to_string())?
                .parse::<f64>()
                .map_err(|_| "invalid operand".to_string())?;
            match op {
                "+" => left + right,
                _ => return Err("unknown operator".to_string()),
            }
        };
        self.history.push(Expression {
            source: expression.to_string(),
            result,
        });
        self.previous = self.recent;
        self.recent = Some(self.history.len() - 1);
        Ok(result)
    }
}

fn main() {
    let mut calc = Calculator::new();
    calc.evaluate("5 + 7").expect("first sum");
    calc.evaluate("1 + 1").expect("second sum");
    assert_eq!(calc.recall(1), Ok(2.0));
    assert_eq!(calc.recall(2), Ok(12.0));

    // Push past the initial capacity: the Vec reallocates and moves.
    for i in 0..10 {
        calc.evaluate(&format!("{i} + {i}")).expect("simple sum");
    }

    // Indices survive reallocation because they name a slot, not an address.
    assert_eq!(calc.recall(1), Ok(18.0));
    assert_eq!(calc.recall(2), Ok(16.0));
    assert_eq!(calc.slot(1).map(|expr| expr.source.as_str()), Some("9 + 9"));
    assert_eq!(calc.evaluate("$2"), Ok(16.0));
    println!("$-references survive reallocation because they are indices");
}
```

`recent`/`previous` are `usize` positions, so `evaluate("$2")` re-resolves
through `history.get(i)` every time — reallocation moves the buffer but never
renames a slot. This is the book's `SafeCalculator` shape (it resolves `$1` via
`last()` and `$2` via `iter().rev().nth(1)`; indices are the same idea for slots
that are not the tail). All safe Rust: the borrow checker still rules each
lookup, and there is no `unsafe` block to audit.

## Non-idiomatic

```rust
struct UnsafeCache {
    expressions: Vec<f64>,
}

impl UnsafeCache {
    fn new() -> Self {
        Self {
            expressions: Vec::with_capacity(4),
        }
    }

    fn cache_expression(&mut self, result: f64) -> *const f64 {
        self.expressions.push(result);
        // Take the address of the value we just added.
        self.expressions.last().unwrap() as *const f64
    }
}

struct BadCalculator {
    cache: UnsafeCache,
    recent_expr_ptr: Option<*const f64>,
}

impl BadCalculator {
    fn new() -> Self {
        Self {
            cache: UnsafeCache::new(),
            recent_expr_ptr: None,
        }
    }

    fn evaluate(&mut self, result: f64) {
        let ptr = self.cache.cache_expression(result);
        self.recent_expr_ptr = Some(ptr);
    }

    fn recall(&self) -> Option<f64> {
        let ptr = self.recent_expr_ptr?;
        // UNSAFE: this pointer is invalid if the Vec reallocated since.
        Some(unsafe { *ptr })
    }
}

fn main() {
    let mut calc = BadCalculator::new();
    calc.evaluate(5.0 + 7.0);
    // Fine so far: the Vec has not reallocated, the pointer is still live.
    assert_eq!(calc.recall(), Some(12.0));

    // Grow past the initial capacity: the Vec reallocates, and the cached
    // pointer now names freed memory. Calling recall() from here on would
    // dereference it - undefined behavior, which is why this demo does not.
    for i in 0..10 {
        calc.evaluate(f64::from(i));
    }

    println!("the dangling-pointer call is never made, but the API invites it");
}
```

Worse: the type system no longer tracks *any* invariant. The code compiles,
passes every test written before capacity is exceeded, and then `recall()` reads
freed memory — garbage or a crash, with nothing pointing back at the `push` that
caused it. The book's own demo stops short of the dangling dereference for this
reason. Holding raw pointers "to avoid clones" also freezes an address that the
`Vec` never promised, so even a reviewer cannot check safety locally: the proof
would have to cover every future mutation of the cache.

## Related

- [no-self-referential-structs](no-self-referential-structs.md) — the safe-Rust cousin of the same mistake (a
  stored view into owned data), which the borrow checker at least rejects
- [store-values-borrow-at-use-site](store-values-borrow-at-use-site.md) — the general instinct: take `&` where it
  is needed, never cache it ahead of time
- [intern-shared-immutable-state-with-rc](intern-shared-immutable-state-with-rc.md) — when views must outlive scopes,
  shared ownership keeps one stable allocation

## Sources

Upstream:
<https://github.com/PacktPublishing/Design-Patterns-and-Best-Practices-in-Rust>

- Design-Patterns-and-Best-Practices-in-Rust —
  ch4/bad-calculator/src/unsafe_example.rs: `UnsafeCache::cache_expression`
  returns `*const Expression` from `Vec::last()`; `BadCalculator` caches
  `$1`/`$2` pointers; `demonstrate_unsafe_issue` shows the eleventh expression
  forcing reallocation and invalidating them; `SafeCalculator` resolves
  `$1`/`$2` from the `Vec` at the use site instead
