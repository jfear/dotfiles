# vim: ft=zsh
# shellcheck shell=zsh
# Generic, machine-independent environment. Sourced by ~/.zshenv (every zsh).
# Machine-specific exports (agent sockets, provider config) go in the
# UNTRACKED ~/.config/zsh/env.local.zsh — never add secrets here.

# --- PATH ------------------------------------
prepend_path "$HOME/.local/bin"
prepend_path "$HOME/bin"
prepend_path "$HOME/.pixi/bin"
prepend_path "$HOME/.cargo/bin"

# --- Editor ----------------------------------
if has nvim; then
    export EDITOR=nvim
else
    export EDITOR=vi
fi
