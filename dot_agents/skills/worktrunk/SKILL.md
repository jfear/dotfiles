---
name: worktrunk
description: Manage git worktrees with worktrunk (wt) instead of raw `git worktree`. Use when creating, listing, switching, cleaning up, or merging worktrees or parallel agent branches, or when a task mentions worktrees or wt.
license: MIT
---

# Worktrunk (`wt`) worktree management

Use `wt` for **all** worktree operations — it owns worktree paths, runs project
hooks, and keeps `git worktree` state consistent. Never mix raw
`git worktree add/remove` into a repo managed by `wt`. If `wt` is not on PATH,
fall back to `git worktree` and tell the owner how to install it
(`cargo install worktrunk`).

## Non-interactive rules (agents)

- Always pass an explicit branch — never invoke the interactive picker.
- Add `-y` to skip approval prompts (hooks, project config).
- Your `cd` does not persist between commands: use `wt ... --no-cd` and then
  `cd <worktree path>` inside the same command, or pass `-C <path>` to `wt`.
- Machine-readable output: `wt list --format json` (paths, branches, status).

## Commands

```bash
wt switch --create <branch> -y            # Create branch + worktree (from default branch)
wt switch --create <branch> -b <base> -y  # ...from another base
wt switch <branch> --no-cd                # Locate existing worktree (don't move your shell)
wt list --format json                     # All worktrees: branch, path, status
wt list statusline                        # One-line summary of the current worktree
wt remove <branch> -y                     # Remove worktree; delete branch if merged
wt merge -y                               # Squash, rebase, ff target, push, remove worktree
wt step diff                              # All changes since branching
wt step prune                             # Drop worktrees/branches already merged
wt step for-each -- <cmd>                 # Run a command in every worktree
wt step copy-ignored <src>                # Copy gitignored files (env, node_modules) into a worktree
```

Getting a worktree path for a branch: parse `wt list --format json`; do not
guess the sibling-directory name.

## Guardrails

- `wt merge` commits everything, rebases, **pushes**, and deletes the worktree.
  Only run it when the owner explicitly asks; prefer `wt step` building blocks
  (commit / squash / rebase / push) for partial control, and `--no-remove` to
  keep the worktree.
- Never `wt remove -f` (or `-D`) without owner confirmation — it discards
  uncommitted and unmerged work.
- Existing dirty worktrees are the agent's to preserve: check
  `wt list --format json` status before removing anything.
- Hooks defined in project config (`.config/wt.toml`) run on switch/merge;
  use `--no-hooks` only if a hook is the thing being debugged.

## Config

- User config: `~/.config/worktrunk/config.toml` (managed by chezmoi in
  `~/Projects/dotfiles`; worktree-path template, LLM commit settings).
- Worktrees land in `<repo>/.worktrees/<sanitized-branch>`; a `pre-start` hook
  auto-adds `.worktrees/` to the repo's `.gitignore` in the primary worktree on
  first creation (left uncommitted for the owner to commit; expect it in
  `git status` of the primary worktree).
- Project config: `.config/wt.toml` in the repo (hooks, forge, aliases).
- One-off override: `wt --config-set 'list.full=true' list`.
- Docs: https://worktrunk.dev
