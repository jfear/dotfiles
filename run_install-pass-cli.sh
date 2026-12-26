#!/bin/sh
# chezmoi run script: install the pinned Proton Pass CLI release binary into
# ~/.local/bin (idempotent; skips when the pinned version is already there).
#
# Proton publishes a versions manifest with per-platform sha256 hashes at
# https://proton.me/download/pass-cli/versions.json (docs:
# https://protonpass.github.io/pass-cli/get-started/installation/). The URL
# below follows the manifest's scheme for the pinned version; the download is
# verified against the pinned hash (taken from the manifest), so a
# moved/tampered artifact fails the install instead of executing. To update
# the pin, edit the version AND both matching hashes from the manifest. Keep
# in sync with the same pin in ~/Projects/homelab
# shared/toolbox/devel/bootstrap.sh (the toolbox bootstrap path). Do NOT use
# `pass-cli update` (it would drift from this pin).
#
# ~/.local/bin lives in $HOME, which FCOS toolboxes share with the host, so
# one install covers host and toolboxes. On dataripper (Fedora CoreOS) this
# is the binary that proton-pass-login.service and
# proton-pass-ssh-agent.service execute.
#
# Login state is separate: ~/.config/proton-pass/pat.env stays untracked
# (secret, bootstrapped once per machine) and the systemd units read it via
# EnvironmentFile. Nothing here writes or prints the PAT.
set -eu

PASS_CLI_VERSION="2.8.2"
case "$(uname -m)" in
    x86_64)
        pass_cli_arch="x86_64"
        pass_cli_sha256="c23dd5acb5acbc66a6a19741c2e3f36080e949c2e753e23ecf4ced95b8cbe555"
        ;;
    aarch64)
        pass_cli_arch="aarch64"
        pass_cli_sha256="ea1b91740b65e153b5bda44b1b30fab7a8a98af8be24c290cb2fcd688918e1b1"
        ;;
    *)
        pass_cli_arch=""
        ;;
esac

pass_cli="$HOME/.local/bin/pass-cli"
pass_cli_installed=""
if [ -x "$pass_cli" ]; then
    pass_cli_installed="$("$pass_cli" --version 2>/dev/null | head -n1 | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -n1 || true)"
fi

if [ "$pass_cli_installed" = "$PASS_CLI_VERSION" ]; then
    exit 0
elif [ -z "$pass_cli_arch" ]; then
    echo "warning: pass-cli $PASS_CLI_VERSION — unsupported arch $(uname -m); install manually" >&2
elif ! command -v curl >/dev/null 2>&1; then
    echo "warning: pass-cli $PASS_CLI_VERSION not installed and curl is unavailable; install manually" >&2
else
    echo "installing: pass-cli $PASS_CLI_VERSION (linux-$pass_cli_arch)"
    mkdir -p "$HOME/.local/bin"
    curl -fsSL -o /tmp/pass-cli \
        "https://proton.me/download/pass-cli/${PASS_CLI_VERSION}/pass-cli-linux-${pass_cli_arch}"
    echo "${pass_cli_sha256}  /tmp/pass-cli" | sha256sum -c -
    install -m 0755 /tmp/pass-cli "$pass_cli"
    rm -f /tmp/pass-cli
fi
