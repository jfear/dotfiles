# vim: ft=zsh
# shellcheck shell=zsh
# Interactive tool shell-integration. Sourced from ~/.zshrc; every block is
# guarded so a missing tool never breaks the shell.

# --- Prompt ----------------------------------
has starship && eval "$(starship init zsh)"

# --- Directory jumping: z <partial-name> -----
has zoxide && eval "$(zoxide init zsh)"

# --- fzf: Ctrl-R history, Ctrl-T files, Alt-C cd, fuzzy completion ---------
# fzf >= 0.48 generates its own zsh integration, so we depend on no
# distro-specific file locations (Fedora and Debian/Ubuntu install these
# files to different paths; Ubuntu 24.04's fzf is too old and lacks --zsh).
if has fzf; then
    if _fzf_shell="$(fzf --zsh 2>/dev/null)" && [[ -n $_fzf_shell ]]; then
        eval "$_fzf_shell"
    else
        print -u2 "zsh: fzf $(fzf --version 2>/dev/null | awk '{print $1}') lacks --zsh (need >= 0.48) — fuzzy keys/completions disabled; install a newer fzf"
    fi
    unset _fzf_shell
fi
