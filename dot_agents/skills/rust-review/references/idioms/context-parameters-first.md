<!-- Vendored from pkm (https://github.com/jfear/pkm): notes/context-parameters-first.md (commit 6dee47b @ 2026-12-31). Regenerate with
     rust-taste/scripts/vendor_corpus.py — edit the vault note upstream, never this copy. -->

# Pass threaded context parameters first; pack several into a `Ctx`

> TL;DR: a parameter that flows unchanged through a tree of calls is context —
> give it the first position in every signature, and when there are several,
> bundle them into a private `struct Ctx` handed to helpers as `&self`.

## Use when / avoid when

Use when:

- The same parameter (a graph, a database handle, an env) is re-passed unchanged
  from helper to helper — it determines the "context" of the operation, so it
  goes "first, not last".
- Two or more such unchanged parameters thread the same call tree: "consider
  packing them into a `struct Ctx` and passing it as `&self`", turning the
  helpers into methods and deleting the repeated arguments.
- The varying parameter is a lambda: the rationale is that "context-first works
  better when non-context parameter is a lambda", which sits last and next to
  the call site's own code.

Avoid when:

- The struct you want is the caller's option set for a single call — that is a
  public `Config`, built by the caller and passed explicitly; rust-analyzer's
  style guide forbids storing it as state ([config-struct-over-many-params](config-struct-over-many-params.md)),
  while `Ctx` is exactly callee-side state of the computation.
- The threaded value changes along the way (an accumulator, a visited set):
  mutable plumbing stays a visible `&mut` parameter — the source's own GOOD
  example keeps `visited` in the argument list while hoisting `graph`.
- You are ordering a published API: argument order there is a stable,
  discoverability-driven contract (subject-first reads best to strangers), and a
  bundled context type would leak implementation structure to users.

## Idiomatic

```rust
use std::collections::HashSet;

type Graph = [Vec<usize>];

// `graph` and `target` flow unchanged through every recursive hop: context.
// Several of them, so they are packed into `Ctx` and shared as `&self`.
struct Ctx<'a> {
    graph: &'a Graph,
    target: usize,
}

impl Ctx<'_> {
    // Mutable state stays a visible argument; the working value comes last.
    fn reaches(&self, visited: &mut HashSet<usize>, node: usize) -> bool {
        if node == self.target {
            return true;
        }
        if !visited.insert(node) {
            return false;
        }
        self.graph[node]
            .iter()
            .any(|&next| self.reaches(visited, next))
    }
}

// Free-function face; the context struct is an implementation detail.
fn reaches(graph: &Graph, start: usize, target: usize) -> bool {
    Ctx { graph, target }.reaches(&mut HashSet::new(), start)
}

fn main() {
    let graph = vec![vec![1], vec![2], vec![0, 3], vec![]];
    assert!(reaches(&graph, 0, 3));
    assert!(!reaches(&graph, 3, 0));
}
```

## Non-idiomatic

```rust
use std::collections::HashSet;

type Graph = [Vec<usize>];

fn reaches(start: usize, target: usize, graph: &Graph) -> bool {
    go(start, target, graph, &mut HashSet::new())
}

// Working value leads, context trails: every hop re-lists the ambient
// parameters in the middle of the signature.
fn go(node: usize, target: usize, graph: &Graph, visited: &mut HashSet<usize>) -> bool {
    if node == target {
        return true;
    }
    if !visited.insert(node) {
        return false;
    }
    graph[node]
        .iter()
        .any(|&next| go(next, target, graph, visited))
}

fn main() {
    let graph = vec![vec![1], vec![2], vec![0, 3], vec![]];
    assert!(reaches(0, 3, &graph));
    assert!(!reaches(3, 0, &graph));
}
```

Worse: nothing in `go(node, target, graph, visited)` marks which arguments are
ambient and which the recursion is chewing on, so each hop shuffles the same
context past the reader — the source's BAD is exactly this, `dfs(v, graph)` and
`go(v, graph, visited)` against GOOD `dfs(graph, v)` / `go(graph, visited, v)`.
The stated rationale is "consistency," plus the lambda point: with context
pinned first, the thing that varies — often a closure — lands last, adjacent to
the code that writes it. And context that trails is expensive to grow: adding a
second ambient parameter rewrites every signature and call in the tree, which is
the churn the `Ctx` packing exists to absorb. The bundling is for the
implementation, not the outward API — the public face here stays a free
function, the shape [prefer-free-functions-over-doer-objects](prefer-free-functions-over-doer-objects.md) endorses, and
that note covers what callers may see; this one covers how helpers receive what
they thread.

## Related

- [prefer-free-functions-over-doer-objects](prefer-free-functions-over-doer-objects.md) — its `Ctx`/`run` is this bundle
  behind a free function; there the rule is what the outward API shows, here it
  is what helpers receive
- [config-struct-over-many-params](config-struct-over-many-params.md) — caller's option set for one call (public
  `Config`, explicit, no `Default`) versus callee-side ambient threading
  (private `Ctx`, `&self`)
- [accept-callbacks-as-generic-fn-traits](accept-callbacks-as-generic-fn-traits.md) — context-first pays off most with a
  trailing lambda parameter
- [inline-single-use-helpers](inline-single-use-helpers.md) — before threading one more parameter through a
  call tree, check whether the helper has a second caller at all

## Sources

Upstream: <https://github.com/rust-lang/rust-analyzer>

- rust-analyzer — docs/book/src/contributing/style.md, "Context Parameters":
  "Some parameters are threaded unchanged through many function calls. They
  determine the 'context' of the operation. Pass such parameters first, not
  last. If there are several context parameters, consider packing them into a
  `struct Ctx` and passing it as `&self`."; GOOD `dfs(graph, v)` with nested
  `go(graph, visited, v)` vs BAD `dfs(v, graph)` with `go(v, graph, visited)`;
  rationale — consistency, and "context-first works better when non-context
  parameter is a lambda"
