# dotfiles

Personal shell and git config, managed with
[chezmoi](https://www.chezmoi.io) (v2.75.0 on this host). **This repository is
chezmoi's source directory**: the untracked local
`~/.config/chezmoi/chezmoi.toml` sets `sourceDir = "~/Projects/dotfiles"`.

## Usage

- `chezmoi apply` — install/update dotfiles in `$HOME` (`--force` to overwrite
  a target that drifted outside chezmoi)
- `chezmoi add ~/.somefile` — start managing a new file
- `chezmoi status` / `chezmoi diff` — inspect pending changes before applying
- Regular git works in this directory too; `chezmoi update` = pull + apply
- Target naming: `dot_bashrc` → `~/.bashrc`, `dot_config/app/` → `~/.config/app/`;
  templates are `*.tmpl`, rendered with values from the local `chezmoi.toml`

## Layout

- `dot_bashrc` — sources `/etc/bashrc`. Machine-local extras belong in
  untracked `~/.bashrc.d/*.sh`, never committed.
- `dot_zshenv` / `dot_zshrc` — zsh entry points: `.zshenv` handles environment
  (every shell, including non-interactive), `.zshrc` interactive setup only.
  Both source modules from `dot_config/zsh/`.
- `dot_config/zsh/` — zsh modules: `helpers.zsh` (path/export helpers),
  `env.zsh` (generic PATH/EDITOR), `aliases.zsh` (generic aliases),
  `tooling.zsh` (guarded starship/zoxide/fzf init; fzf loads via generated
  `fzf --zsh`, no distro paths). Machine-specific values go in **untracked**
  `~/.config/zsh/env.local.zsh` and `rc.local.zsh` (sourced if present),
  never in these files.
- `dot_gitconfig` — GitHub credentials via `gh auth` helper,
  `init.defaultBranch = main`.
- `dot_config/zellij/config.kdl` — zellij config (full commented default
  file; active settings include the `main` singleton session, catppuccin-mocha
  theme, zsh panes). Validated with `zellij setup --check`.
- `chezmoi.toml.example` — annotated template for the **untracked**
  `~/.config/chezmoi/chezmoi.toml`; placeholders only, never real values.
- `.chezmoiignore` — repo files chezmoi must not manage (`AGENTS.md`, hooks,
  this example file). Every tracked top-level path must either carry a chezmoi
  attribute (`dot_`, `create_`, …) or be listed here — the pre-commit hook
  enforces this.
- `.githooks/pre-commit` — secrets scanner + chezmoi coverage check (below).
- `.secrets-allowlist` — anchored exempt paths for the scanner.
- The earlier ordered-bash-snippet / toolbox layout was removed; see git
  history.

## Pre-commit hook

`.githooks/pre-commit` runs on every commit and:

1. blocks staged content matching secret patterns — sensitive-name `key = value`
   assignments, provider token formats (`ghp_…`, `AKIA…`, `sk-…`, GitHub PATs,
   Slack, Google, GitLab), and private-key blocks; also runs `gitleaks` when
   installed;
2. fails if a tracked top-level path is neither a chezmoi target nor listed in
   `.chezmoiignore` (otherwise chezmoi would create junk in `$HOME`).

Enable once per clone/machine:

```bash
git config core.hooksPath .githooks
```

False positives: add the anchored path with a justification comment to
`.secrets-allowlist` — never blanket-disable the hook.

## Secrets policy (MANDATORY — always check before committing)

This repository is public-safe by intent: **never commit secrets or sensitive
information** (tokens, passwords, API keys, private keys, hostnames/paths that
leak personal info). The pre-commit hook enforces pattern checks, but a hook
can be bypassed — before every `git commit`:

1. Review the exact staged diff: `git diff --cached`.
2. Scan the staged content for secret patterns:

   ```bash
   git diff --cached | grep -inE 'token|password|secret|api[_-]?key|BEGIN [A-Z ]*PRIVATE KEY|ghp_|gho_|ghs_|ghu_|ghr_|xox[baprs]-|AKIA[0-9A-Z]{16}'
   ```

   Any hit must be resolved (removed or moved out of tracked files) before
   committing. A clean grep is not proof of safety — also eyeball the diff.

Secrets never go in tracked files, ever:

- Machine-local or sensitive values live in **untracked** files
  (`~/.bashrc.d/*.sh`, `~/.config/chezmoi/chezmoi.toml`, chezmoi-ignored
  paths).
- Use chezmoi mechanisms for anything sensitive:
  - `chezmoi ignore` / `.chezmoiignore` for files that must never be added.
  - Template variables sourced from the local (untracked) config file, or
    secret-manager integrations — never hardcoded values.
  - `chezmoi status` / `chezmoi diff` to confirm what would land.
- If a secret is ever committed, treat it as compromised: rotate it
  immediately, then purge history (and force-push only after rotation).

## Conventions

- Syntax-check shell files with `bash -n <file>` before committing.
- `~/.bashrc.d/` is for machine-local overrides and is never committed.
- Rendered values in templates come from `[data]` in the untracked local
  config; keep `chezmoi.toml.example` in sync with any new variables.

## TODO

- [x] Migrate the repo to a chezmoi source tree (done — `sourceDir` points
      here; the old default clone was moved to `~/.local/share/chezmoi.bak-*`)
- [x] Untracked local `chezmoi.toml` + tracked `chezmoi.toml.example`
- [x] Pre-commit hook enforcing the secrets policy
- [ ] Re-add toolbox/bash-snippet configs as chezmoi templates if still needed
- [ ] Confirm whether `nu` is still expected in the toolbox image
