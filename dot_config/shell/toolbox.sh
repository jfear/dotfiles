# shellcheck shell=sh
# `dev` — the homelab devel toolbox, entered through zellij. POSIX; sourced by
# BOTH zsh (~/.config/zsh/env.zsh, via ~/.zshenv so scripts see it too) and
# bash (~/.bashrc), because the FCOS host (dataripper) logs into bash while the
# toolbox itself runs zsh.
#
# Same command on every machine: on the laptop it attaches to the local
# homelab-devel toolbox, on dataripper to the one shipped by
# `just push-image dataripper`. zellij keeps the session (and every pane's
# job) alive across ssh disconnects, which is the point of logging in that
# way — but only for a user with systemd lingering enabled
# (loginctl enable-linger <user>). The toolbox runs rootless under
# user@<uid>.service, and without lingering the last login session closing
# stops that manager and SIGTERMs the container (exit 143).
#
#   dev                      attach to (or create) the fixed `dev` session
#   dev just check           run one command in the toolbox instead
#   dev zellij list-sessions talk to zellij directly
#
# Body runs in a subshell, so the scratch names below never leak into the
# calling shell. No `exec`: leaving zellij returns to the shell you typed in.
#
# Knobs (environment): DEV_TOOLBOX container, DEV_IMAGE image used when the
# container is missing, DEV_SESSION zellij session name.
#
# On dataripper this function shadows the byte-for-byte equivalent
# /usr/local/bin/dev that Ignition deploys from the homelab repo; that copy is
# the pre-dotfiles recovery path (a fresh reprovision has no chezmoi yet).
# Creating the toolbox here is likewise a convenience — `just bootstrap-remote
# dataripper` from the laptop does it properly (toolbox + per-user state).
dev() (
    _container="${DEV_TOOLBOX:-homelab-devel}"
    _image="${DEV_IMAGE:-localhost/homelab-devel:latest}"
    _session="${DEV_SESSION:-dev}"

    if ! command -v toolbox >/dev/null 2>&1; then
        printf 'dev: toolbox is not installed on this host\n' >&2
        return 1
    fi
    if ! command -v podman >/dev/null 2>&1; then
        printf 'dev: no podman here — you are probably already inside a toolbox\n' >&2
        return 1
    fi
    if ! podman container exists "$_container" 2>/dev/null; then
        if podman image exists "$_image" 2>/dev/null; then
            printf 'dev: creating toolbox %s from %s\n' "$_container" "$_image"
            toolbox create -i "$_image" "$_container" || return 1
        else
            printf 'dev: no %s toolbox and no %s image\n' "$_container" "$_image" >&2
            printf 'dev: from the laptop — just push-image <host>, then DETACH=1 just bootstrap-remote <host>\n' >&2
            return 1
        fi
    fi

    if [ "$#" -gt 0 ]; then
        toolbox run -c "$_container" "$@"
    else
        toolbox run -c "$_container" zellij attach --create "$_session"
    fi
)
