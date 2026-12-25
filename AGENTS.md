# dotfiles

Personal shell and git config, laid out with `dot_`-prefixed files that map to
home paths (`.bashrc`, `.config/...`, `.gitconfig`).

## Layout and load order

- `dot_bashrc` sources `/etc/bashrc`, then every `~/.config/bash/*.sh` in
  numeric order, then untracked local overrides in `~/.bashrc.d/*.sh`.
- `dot_config/bash/` snippets:
  - `00-helpers.sh` — `prepend_path`/`append_path`, `export_*` guards, small
    utilities (`has`, `addenv`, `mkcd`, `extract`, `backup`).
  - `01-env.sh` — PATH (`~/.local/bin`, `~/bin`, `~/.pixi/bin`, `~/.cargo/bin`),
    Proton Pass SSH agent socket, libvirt URI.
  - `02-aliases.sh` — `EDITOR=nvim` if present, else `vi`.
  - `50-toolbox.sh` — toolbox-only: loads `toolboxes/_common.sh` and
    `toolboxes/$TOOLBOX_NAME.sh`, runs `setup()` once per container lifetime
    (guarded by `/.first_run`).
  - `60-tooling.sh` — `gh` completion and `starship` init.
  - `99-toolbox-nu.sh` — inside toolbox, auto-exec nushell unless `TB_NO_NU`.
- `dot_config/bash/toolboxes/`: `_common.sh` helpers (`install_dependencies`,
  `enable_copr`, `expose` via `flatpak-spawn --host`) and one `<toolbox>.sh` per
  toolbox.
- `dot_gitconfig` — github/gist credential helper uses `gh auth`.

## Conventions

- Keep numeric snippet ordering meaningful; syntax-check edits with
  `bash -n <file>` and test inside a toolbox for container-only snippets.
- Per-toolbox packages belong in `setup()` in `toolboxes/<name>.sh` or the
  toolbox image, not in shared snippets.
- `~/.bashrc.d/` is for machine-local overrides and is never committed.

## TODO

- [ ] Document the deployment mechanism for `dot_` files to `$HOME`.
- [ ] Confirm whether `nu` is still expected in the toolbox image.
