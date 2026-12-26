# vim: ft=zsh
# shellcheck shell=zsh
# Generic, machine-independent environment. Sourced by ~/.zshenv (every zsh).
# Machine-specific exports (provider config, secrets) go in the UNTRACKED
# ~/.config/zsh/env.local.zsh — never add secrets here.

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

# --- Proton Pass SSH agent socket ---------------------------------------------
# Shared client wiring (also sourced by ~/.bashrc); the agent is supervised by
# the host's systemd user units and reached through the $HOME socket.
# Dotfiles source modules from $HOME (chezmoi-applied); runtime-built source
# paths are inherent to this layout, not defects:
# shuck: disable=C003
[[ -f "${ZDOTDIR:-$HOME}/.config/shell/proton-pass.sh" ]] &&
    source "${ZDOTDIR:-$HOME}/.config/shell/proton-pass.sh"

# --- devel toolbox entry (`dev`) ----------------------------------------------
# POSIX snippet shared with bash (~/.bashrc): defines `dev`, which enters the
# homelab devel toolbox through zellij (or runs one command in it). Defined in
# .zshenv so `zsh -c dev` and scripts get it, not only interactive shells.
[[ -f "${ZDOTDIR:-$HOME}/.config/shell/toolbox.sh" ]] &&
    source "${ZDOTDIR:-$HOME}/.config/shell/toolbox.sh"
