# shellcheck shell=sh
# Proton Pass SSH agent — client-side wiring. POSIX; sourced by BOTH:
#   - zsh:  ~/.config/zsh/env.zsh (via ~/.zshenv, so scripts too)
#   - bash: ~/.bashrc
#
# The agent itself is supervised on the host by the systemd user units
# (proton-pass-login.service -> proton-pass-ssh-agent.service); this block
# only points shells at the agent socket. The socket lives under $HOME, so
# toolboxes/containers sharing the home directory use the same agent and
# export it here without touching systemd.
#
# Behavior:
#   - socket present  -> export SSH_AUTH_SOCK (pure test, no fork on the
#     happy path)
#   - socket missing and the unit exists -> export anyway and kick the unit
#     non-blocking; the next shell (or a retried ssh) finds a live agent.
#     `systemctl --user` fails fast where no user manager runs (toolbox).

_pp_sock="${HOME}/.ssh/proton-pass-agent.sock"
if [ -S "$_pp_sock" ]; then
    SSH_AUTH_SOCK="$_pp_sock"
    export SSH_AUTH_SOCK
elif command -v systemctl >/dev/null 2>&1 &&
    systemctl --user is-enabled --quiet proton-pass-ssh-agent 2>/dev/null; then
    SSH_AUTH_SOCK="$_pp_sock"
    export SSH_AUTH_SOCK
    systemctl --user --no-block start proton-pass-ssh-agent 2>/dev/null || :
fi
unset _pp_sock
