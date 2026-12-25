# dotfiles

Personal shell and git configuration, managed with
[chezmoi](https://www.chezmoi.io). Files in this repo use chezmoi's target
naming (`dot_bashrc` → `~/.bashrc`, `dot_config/app/` → `~/.config/app/`).

Managed files: `~/.bashrc`, `~/.zshenv`, `~/.zshrc`, `~/.gitconfig`,
`~/.config/zellij/config.kdl`, `~/.config/zsh/{helpers,env,aliases,tooling}.zsh`.

## Deployment

### New machine

1. Install chezmoi (Fedora: `sudo dnf install chezmoi`, or see the
   [install script](https://www.chezmoi.io/install/)).
2. Clone this repo and point chezmoi at it:

   ```bash
   mkdir -p ~/Projects
   git clone https://github.com/jfear/dotfiles.git ~/Projects/dotfiles
   mkdir -p ~/.config/chezmoi
   printf 'sourceDir = "~/Projects/dotfiles"\n' > ~/.config/chezmoi/chezmoi.toml
   ```

3. Install the dotfiles:

   ```bash
   chezmoi apply
   ```

4. Enable the pre-commit secrets hook (once per clone — see
   [Secrets](#secrets)):

   ```bash
   cd ~/Projects/dotfiles && git config core.hooksPath .githooks
   ```

### Existing machine (day-to-day)

| Task | Command |
|---|---|
| See what would change | `chezmoi status` / `chezmoi diff` |
| Apply changes from this repo to `$HOME` | `chezmoi apply` |
| Pull latest and apply | `chezmoi update` |
| Re-add a file after editing it in `$HOME` directly | `chezmoi add ~/.file` (then review + commit) |

`chezmoi apply --force` overwrites a target file that drifted outside chezmoi.

## Adding a file to the repo

1. Create/edit the file in your home directory, then track it:

   ```bash
   chezmoi add ~/.config/app/config.toml
   ```

   This copies it into this repo with chezmoi naming (e.g.
   `dot_config/app/config.toml`). Use `chezmoi add --force` if it already
   exists in the source.

2. Verify what landed and how it would apply:

   ```bash
   git status
   chezmoi diff
   ```

3. **Check for secrets** (see below), then commit and push:

   ```bash
   git add -A && git diff --cached   # eyeball the diff
   git commit -m "feat: add app config"
   git push
   ```

Other machines pick it up with `chezmoi update`.

## Machine-local and per-machine config

Values that differ per machine belong in **templates**, not hardcoded:

- Rename a file to `*.tmpl`; chezmoi renders it with variables from
  `[data]` in `~/.config/chezmoi/chezmoi.toml` (untracked). Copy
  `chezmoi.toml.example` there as a starting point and keep it in sync.
- Shell extras that should never be committed go in `~/.bashrc.d/*.sh`
  (sourced by `~/.bashrc`, not managed by chezmoi).

### zsh layout

- `~/.zshenv` → `helpers.zsh`, `env.zsh`, `env.local.zsh` — runs for **every**
  zsh (scripts, `toolbox run`, ssh commands), so PATH/exports live there, not
  in `.zshrc`.
- `~/.zshrc` → history/options/bindkeys/completion, then `aliases.zsh`,
  `tooling.zsh` (starship, zoxide, fzf via generated `fzf --zsh`), interactive
  only.
- **Untracked local seams** (created by hand per machine, never committed —
  like `~/.bashrc.d`): `~/.config/zsh/env.local.zsh` for machine-specific
  exports (SSH agent sockets, provider config) and `~/.config/zsh/rc.local.zsh`
  for interactive aliases/functions. Tracked files stay generic so the same
  config works on Fedora toolbox and plain Ubuntu/WSL2.

## Secrets

This repo is public. **Never commit tokens, passwords, API keys, or private
keys.** A pre-commit hook (`.githooks/pre-commit`) blocks staged secrets and
unignored non-config files, and reviews should still eyeball `git diff
--cached`. Details and enforcement policy: [AGENTS.md](AGENTS.md).

Files listed in `.chezmoiignore` (AGENTS.md, README.md, hooks, example config)
live in the repo but are never applied to `$HOME`.
