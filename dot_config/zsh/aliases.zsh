# vim: ft=zsh
# shellcheck shell=zsh
# Generic aliases. Machine-specific aliases go in the untracked
# ~/.config/zsh/rc.local.zsh (sourced last by ~/.zshrc).

# Git shortcuts live in ~/.gitconfig ([alias]), not here — they then work in
# every shell, not just interactive zsh.

# --- zellij (note: bare `z` is taken by zoxide) ------------------------------
alias zj='zellij attach --create main'   # dataripper uses the `dev` wrapper
alias zjl='zellij ls'
alias zlk='zellij kill-session'
