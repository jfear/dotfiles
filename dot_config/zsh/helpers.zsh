# vim: ft=zsh
# shellcheck shell=zsh
# Common shell helpers — zsh only

# --- Path-like variables ----------------------------------------------------

typeset -U path fpath manpath cdpath

# tie_path <SCALAR> [array] — link a colon-separated var to a unique, exported
# array (default name: lowercase of SCALAR). Safe to run again.
tie_path() {
  local _s=${1:?usage: tie_path <SCALAR> [array]} _a=${2:-${(L)1}}
  (( ${+parameters[$_a]} )) && return 0
  typeset -gTUx $_s $_a
}
tie_path LD_LIBRARY_PATH
tie_path PYTHONPATH

# prepend_path <dir> [array] — default array: path. Skips missing/duplicate dirs.
prepend_path() {
  emulate -L zsh
  local _d=${1:?usage: prepend_path <dir> [array]} _a=${2:-path}
  [[ -d $_d ]] || return 1
  (( ${${(P)_a}[(Ie)$_d]} )) && return 0
  set -A $_a $_d ${(P)_a}
}

# append_path <dir> [array]
append_path() {
  emulate -L zsh
  local _d=${1:?usage: append_path <dir> [array]} _a=${2:-path}
  [[ -d $_d ]] || return 1
  (( ${${(P)_a}[(Ie)$_d]} )) && return 0
  set -A $_a ${(P)_a} $_d
}

# remove_path <dir> [array]
remove_path() {
  emulate -L zsh
  local _d=${1:?usage: remove_path <dir> [array]} _a=${2:-path}
  set -A $_a ${(P)_a:#$_d}
}

# --- Conditional exports ----------------------------------------------------
# export_<type> <var> <path>; does nothing if the path is missing or the wrong type.

export_sock() { [[ -S ${2:?usage: export_sock <var> <path>} ]] && export "${1:?}=$2" }
export_file() { [[ -f ${2:?usage: export_file <var> <path>} ]] && export "${1:?}=$2" }
export_link() { [[ -L ${2:?usage: export_link <var> <path>} ]] && export "${1:?}=$2" }
export_dir()  { [[ -d ${2:?usage: export_dir <var> <path>}  ]] && export "${1:?}=$2" }

# --- Utilities --------------------------------------------------------------

# has <cmd> — external command in $PATH (looks it up in zsh's command table, no fork)
has() { (( $+commands[${1:?}] )) }
# For functions, builtins and aliases too, use:  whence -- "$1" >/dev/null

# addenv <var> <value> — append to a plain colon-separated scalar.
# (For tied vars just do:  pythonpath+=(/some/dir))
addenv() { typeset -g "${1:?}=${(P)1:+${(P)1}:}$2" }

mkcd() { mkdir -p -- "$1" && cd -- "$1" }

# up [n] — go up n directories (default 1)
up() {
  emulate -L zsh
  local p=
  repeat ${1:-1} p+=../
  cd -- ${p:-.}
}

extract() {
  emulate -L zsh
  [[ -f $1 ]] || { print -u2 "extract: '$1' is not a file"; return 1 }
  case ${1:l} in            # :l = lowercase, so FOO.ZIP works too
    *.tar.bz2|*.tbz2) tar xjf $1 ;;
    *.tar.gz|*.tgz)   tar xzf $1 ;;
    *.tar.xz)         tar xJf $1 ;;
    *.tar.zst)        tar --zstd -xf $1 ;;
    *.tar)            tar xf $1 ;;
    *.bz2)            bunzip2 $1 ;;
    *.gz)             gunzip $1 ;;
    *.zip|*.zipx)     unzip $1 ;;
    *.rar)            unrar x $1 ;;
    *.7z)             7z x $1 ;;
    *.z)              uncompress $1 ;;   # .Z after lowercasing
    *) print -u2 "extract: unknown archive type: '$1'"; return 1 ;;
  esac
}

# backup <file> — copy to file.bak.YYYY-MM-DD (date from prompt expansion, no `date` call)
backup() {
  emulate -L zsh
  [[ -e $1 ]] || { print -u2 "backup: no such file: '$1'"; return 1 }
  cp -a -- $1 $1.bak.${(%):-%D{%F}}
}

