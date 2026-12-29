# Global agent notes

## Directory layout

- `~/Projects` — the owner's own projects (usually git repos) that are actively
  being worked on. `~/Projects/index.json` catalogs them; read it before
  browsing or creating projects, and update it when a project is added or its
  scope or entry points change.
- `~/Sources` — third-party repositories kept as **read-only** reference
  sources. Never edit, commit, or push inside them. Keep subdirectories as
  single-commit shallow clones: create them with
  `~/Sources/shallow-clone <owner/repo|url>` and update them with
  `~/Sources/pull-all`. If cloning a repository would make reading or context
  easier, clone it here and add an entry to `~/Sources/index.json`. Read that
  index before browsing.
- `~/Research` — durable research notes organized by topic
  (`~/Research/<topic>/`), for findings worth keeping longer than a feature
  implementation but that don't belong in a codebase. Check
  `~/Research/index.md` before starting new research; add or update a topic
  entry when research is written.

Use the `maintaining-repo-index` skill when looking up, checking, or updating
either `index.json` catalog.

## Worktrees

Manage git worktrees with [worktrunk](https://worktrunk.dev) (`wt`), not raw
`git worktree` — this is the default for every repo unless the repo's own
instructions say otherwise. Follow the `worktrunk` skill for non-interactive
usage (`-y`, explicit branches, `--no-cd`, `--format json`) and its guardrails
around `wt merge` and force-removal.

## Local models (ivy)

Ivy is a local inference server, the engine queues requests but can only run
**one at a time**, so parallel fan-out gives no speedup — each concurrent
request just waits and forces a context switch.

When the current model is `ivy/*` (check the `PI_MODEL` / model id):

- **Do NOT run subagents in parallel.** No multi-`tasks` subagent fan-out, no
  parallel worker/swarm launches. Run subagents one at a time, sequentially.
- Subagents are still fine (and useful) for context isolation or delegating a
  simple task to a faster agent — just launch them serially.
- Batching independent tool calls (e.g. codemode with `Promise.allSettled`) is
  also pointless for model requests; only parallelize local, non-model work (file
  reads, shell commands).

This applies only to ivy-hosted models; when running on remote/cloud models,
parallel subagents are fine.
