#!/usr/bin/env bash
# Invoice intake installer. Looks at this computer, installs only what is missing or too old, then sets the project up.
#
#   ./install.sh                    menu
#   ./install.sh --check            show what is installed, change nothing (exit 1 if something needed is missing)
#   ./install.sh --full --yes       the app and the local AI, no questions
#   ./install.sh --minimal --yes    the app without AI: the 12 samples use saved answers
#   ./install.sh --docker --yes     only Docker, for ./docker-start.sh
#
# Ubuntu and Debian family (also WSL 2 on Windows), Arch family, macOS. Written for bash 3.2, which macOS still ships.
# With --yes every question takes its default: old tools are updated, an existing .env is kept.
# shellcheck disable=SC2317,SC2329  # the check_ and install_ functions are called by name
set -o pipefail
cd "$(dirname "$0")" || exit 1
LOG="$PWD/install.log"

PYTHON_MIN=3.10
OLLAMA_MIN=0.12.7 # the first version that can run qwen3-vl
COMPOSE_MIN=2.24
DEFAULT_MODEL=qwen3-vl:4b-instruct

# -- Output ------------------------------------------------------------------------------------------------------------
if [ -t 1 ]; then
  B=$'\033[1m'; D=$'\033[2m'; R=$'\033[31m'; G=$'\033[32m'; Y=$'\033[33m'; C=$'\033[36m'; N=$'\033[0m'
else
  B=; D=; R=; G=; Y=; C=; N=
fi
ESC=$(printf '\033')
say()   { printf '%s\n' "$*"; printf '%s\n' "$*" | sed "s/${ESC}\[[0-9;]*m//g" >> "$LOG"; }
ok()    { say "  ${G}✓${N} $*"; }
warn()  { say "  ${Y}!${N} $*"; }
err()   { say "  ${R}✗${N} $*"; }
info()  { say "  ${C}•${N} $*"; }
title() { say ""; say "${B}$*${N}"; }
die()   { err "$*"; exit 1; }

# Runs a command, shows it and its output, and writes both to the log.
run() {
  printf '    %s$ %s%s\n' "$D" "$*" "$N"
  printf '$ %s\n' "$*" >> "$LOG"
  "$@" 2>&1 | tee -a "$LOG" | sed 's/^/    /'
}

# -- Options -----------------------------------------------------------------------------------------------------------
YES=0; MODE=""
usage() { sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; }
for arg in "$@"; do
  case "$arg" in
    -y|--yes) YES=1 ;;
    --check|--full|--minimal|--docker) MODE=${arg#--} ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $arg"; usage; exit 2 ;;
  esac
done
if [ "$YES" = 1 ] && [ -z "$MODE" ]; then
  echo "--yes needs one of --full, --minimal, --docker or --check"; exit 2
fi

# choose "Question" DEFAULT "option 1" "option 2" ...   sets CHOICE to the number picked
choose() {
  local question="$1" default="$2" i=1 option answer
  shift 2
  if [ "$YES" = 1 ]; then CHOICE=$default; return; fi
  say ""; say "  ${B}$question${N}"
  for option in "$@"; do
    if [ "$i" = "$default" ]; then option="$option ${D}(default)${N}"; fi
    say "    ${C}$i)${N} $option"
    i=$((i + 1))
  done
  while :; do
    printf '  Select [%s]: ' "$default"
    read -r answer || answer=""
    [ -n "$answer" ] || answer=$default
    case "$answer" in
      *[!0-9]*) ;;
      *) if [ "$answer" -ge 1 ] && [ "$answer" -le $# ]; then
           CHOICE=$answer; echo "answer: $answer" >> "$LOG"; return
         fi ;;
    esac
    echo "  Pick a number from 1 to $#."
  done
}

has() { command -v "$1" > /dev/null 2>&1; }

# ver_ge 3.14.1 3.10   true when the first version is the same or newer
# shellcheck disable=SC2206  # splitting at the dots is the point
ver_ge() {
  local IFS=. i x y
  local -a a b
  a=($1); b=($2)
  for i in 0 1 2; do
    x=${a[$i]:-0}; y=${b[$i]:-0}
    x=${x%%[!0-9]*}; y=${y%%[!0-9]*}
    x=$((10#${x:-0})); y=$((10#${y:-0}))
    [ "$x" -gt "$y" ] && return 0
    [ "$x" -lt "$y" ] && return 1
  done
  return 0
}

# -- This computer -----------------------------------------------------------------------------------------------------
OS=""; PM=""; DISTRO=""; DISTRO_ID=""; WSL=0; ARCH=$(uname -m); GPU=none; GPU_TEXT="none found, the processor will be used"; GPU_TIP=""

detect_os() {
  case "$(uname -s)" in
    Darwin) OS=macos; PM=brew; DISTRO="macOS $(sw_vers -productVersion 2> /dev/null)" ;;
    Linux)
      OS=linux
      grep -qi microsoft /proc/version 2> /dev/null && WSL=1
      [ -r /etc/os-release ] || die "Cannot read /etc/os-release, so this Linux is not supported."
      # shellcheck disable=SC1091
      . /etc/os-release
      DISTRO="${PRETTY_NAME:-$ID}"; DISTRO_ID=$ID
      case " $ID ${ID_LIKE:-} " in
        *" arch "*) PM=pacman ;;
        *" debian "*|*" ubuntu "*) PM=apt ;;
        *) die "$DISTRO is not supported here. If it has Docker, ./docker-start.sh works." ;;
      esac ;;
    MINGW*|MSYS*|CYGWIN*) die "On Windows use docker-start.bat, or run this inside WSL 2." ;;
    *) die "$(uname -s) is not supported. If it has Docker, ./docker-start.sh works." ;;
  esac
}

detect_gpu() {
  local vram cards=""
  if [ "$OS" = macos ]; then
    if [ "$ARCH" = arm64 ]; then GPU=apple; GPU_TEXT="Apple chip, Ollama can use it"; fi
    return
  fi
  if has nvidia-smi && nvidia-smi -L > /dev/null 2>&1; then
    GPU=nvidia
    vram=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1)
    GPU_TEXT="$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1), $vram MB"
    if [ "$vram" -lt 5500 ] 2> /dev/null; then
      GPU_TIP="The model wants about 5.5 GB of graphics memory. With less, part of it runs on the processor and is slower."
    fi
    return
  fi
  has lspci && cards=$(lspci 2> /dev/null | grep -iE 'vga|3d|display')
  case "$cards" in
    *NVIDIA*)
      GPU_TEXT="NVIDIA card without a working driver"
      GPU_TIP="Install the NVIDIA driver to use the card. Without it the processor reads a page in minutes instead of seconds." ;;
    *AMD*|*ATI*) GPU=amd; GPU_TEXT="AMD, Ollama can use some of these cards" ;;
  esac
}

ram_gb() {
  if [ "$OS" = macos ]; then echo $(($(sysctl -n hw.memsize) / 1073741824))
  else awk '/MemTotal/ { printf "%d", $2 / 1048576 + 0.5 }' /proc/meminfo; fi
}
disk_gb() { df -Pk . | awk 'NR == 2 { printf "%d", $4 / 1048576 }'; }

load_brew() {
  local brew
  for brew in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    if [ -x "$brew" ]; then eval "$("$brew" shellenv)"; return; fi
  done
}

need_sudo() {
  [ "$OS" = linux ] && [ -z "${SUDO_OK:-}" ] || return 0
  info "This step needs administrator rights."
  sudo -v || die "sudo did not work, so nothing can be installed."
  SUDO_OK=1
}

APT_UPDATED=0
packages() {
  need_sudo
  case "$PM" in
    apt)
      if [ "$APT_UPDATED" = 0 ]; then run sudo apt-get update || return 1; APT_UPDATED=1; fi
      run sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "$@" ;;
    pacman) run sudo pacman -S --needed --noconfirm "$@" ;;
    brew) run brew install "$@" ;;
  esac
}

# -- Parts -------------------------------------------------------------------------------------------------------------
# Each has check_<part>, which sets ST (ok, missing, outdated) and FOUND, and install_<part>.
PARTS="base python ollama model docker project"

label() {
  case "$1" in
    base) if [ "$OS" = macos ]; then echo "curl and Homebrew"; else echo "curl"; fi ;;
    python) echo "Python $PYTHON_MIN or newer" ;;
    ollama) echo "Ollama $OLLAMA_MIN or newer, runs the AI" ;;
    model) if [ "$MODEL" = "$DEFAULT_MODEL" ]; then echo "AI model $MODEL, 3.3 GB"; else echo "AI model $MODEL"; fi ;;
    docker) echo "Docker with Compose $COMPOSE_MIN or newer" ;;
    project) echo "Project (.venv and .env)" ;;
  esac
}

check_base() {
  ST=ok; FOUND="found"
  has curl || { ST=missing; FOUND="not installed"; }
  if [ "$OS" = macos ] && ! has brew; then ST=missing; FOUND="Homebrew not installed"; fi
}
install_base() {
  if [ "$OS" = macos ]; then
    [ "$YES" = 1 ] && export NONINTERACTIVE=1
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || return 1
    load_brew
  else
    packages curl ca-certificates
  fi
}

PYTHON=${PYTHON:-python3}
check_python() {
  if ! has "$PYTHON"; then ST=missing; FOUND="not installed"; return; fi
  FOUND=$("$PYTHON" -c 'import platform; print(platform.python_version())' 2> /dev/null)
  if ! ver_ge "$FOUND" "$PYTHON_MIN"; then ST=outdated
  # Debian and Ubuntu keep the part that makes a .venv in a package of its own
  elif ! "$PYTHON" -c 'import ensurepip, venv' 2> /dev/null; then ST=missing; FOUND="$FOUND, but python3-venv is missing"
  else ST=ok; fi
}
install_python() {
  case "$PM" in
    apt) packages python3 python3-venv ;;
    pacman) packages python ;;
    brew) packages python ;;
  esac || return 1
  hash -r; check_python
  [ "$ST" = ok ] && return 0
  err "$DISTRO only offers Python $FOUND. Point to a newer one with PYTHON=/path/to/python3 ./install.sh, or use Docker."
  return 1
}

check_ollama() {
  if ! has ollama; then ST=missing; FOUND="not installed"; return; fi
  FOUND=$(ollama --version 2> /dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)
  if ver_ge "${FOUND:-0}" "$OLLAMA_MIN"; then ST=ok; else ST=outdated; fi
}
install_ollama() {
  case "$PM" in
    apt) need_sudo; run sh -c 'curl -fsSL https://ollama.com/install.sh | sh' ;;
    pacman)
      case "$GPU" in nvidia) packages ollama-cuda ;; amd) packages ollama-rocm ;; *) packages ollama ;; esac || return 1
      has systemctl && run sudo systemctl enable --now ollama ;;
    brew) packages ollama && run brew services start ollama ;;
  esac
}

ollama_up() { curl -fsS --max-time 2 http://localhost:11434/api/version > /dev/null 2>&1; }
STARTED=""
start_ollama() {
  ollama_up && return 0
  has ollama || return 1
  info "Starting Ollama for the download"
  ollama serve >> "$LOG" 2>&1 &
  STARTED=$!
  local i
  for i in $(seq 1 40); do ollama_up && return 0; sleep 0.5; done
  return 1
}
check_model() {
  if ! has ollama; then ST=missing; FOUND="needs Ollama"
  elif ! ollama_up; then ST=missing; FOUND="cannot tell, Ollama is not running"
  elif ollama show "$MODEL" > /dev/null 2>&1; then ST=ok; FOUND="downloaded"
  else ST=missing; FOUND="not downloaded"; fi
}
install_model() {
  start_ollama || { err "Ollama does not start."; return 1; }
  ollama show "$MODEL" > /dev/null 2>&1 || ollama pull "$MODEL" # not through run, to keep its progress bar
}

check_docker() {
  if ! has docker; then ST=missing; FOUND="not installed"; return; fi
  FOUND=$(docker compose version --short 2> /dev/null | tr -d v)
  if ver_ge "${FOUND:-0}" "$COMPOSE_MIN"; then ST=ok; else ST=outdated; fi
  FOUND="Compose ${FOUND:-missing}"
  docker info > /dev/null 2>&1 || FOUND="$FOUND, but Docker is not running or you may not use it yet"
}
install_docker() {
  if [ "$WSL" = 1 ] && ! has docker; then
    warn "In WSL, install Docker Desktop on Windows and switch on its WSL integration (Settings, Resources)."
    return 1
  fi
  case "$PM" in
    apt)
      need_sudo
      case "$DISTRO_ID" in
        ubuntu|debian) run sh -c 'curl -fsSL https://get.docker.com | sh' ;;
        *) packages docker.io docker-compose-v2 docker-buildx ;;
      esac || return 1 ;;
    pacman) packages docker docker-compose docker-buildx || return 1 ;;
    brew) run brew install --cask docker || return 1; warn "Open Docker once from Applications to finish."; return 0 ;;
  esac
  has systemctl && run sudo systemctl enable --now docker
  if ! id -nG | grep -qw docker; then run sudo usermod -aG docker "$(id -un)"; RELOGIN=1; fi
}

check_project() {
  local missing=""
  [ -f .env ] || missing=" .env"
  if ! .venv/bin/python -c 'import fastapi, pymupdf, rapidocr' 2> /dev/null || [ ! -f .venv/.ready ] \
      || [ requirements.txt -nt .venv/.ready ]; then missing="$missing Python-packages"; fi
  if [ -z "$missing" ]; then ST=ok; FOUND="ready"; else ST=missing; FOUND="missing:$missing"; fi
}
install_project() {
  if [ ! -f .env ]; then run cp .env.example .env || return 1
  elif ! cmp -s .env .env.example; then
    choose "There is already an .env with your settings." 1 "Keep it" "Replace it, and save the old one as .env.bak"
    if [ "$CHOICE" = 2 ]; then run cp .env .env.bak && run cp .env.example .env || return 1; fi
  fi
  if [ -d .venv ] && ! .venv/bin/python -c '' 2> /dev/null; then
    warn ".venv does not work (was the folder moved?). Making it again."; rm -rf .venv
  fi
  [ -d .venv ] || run "$PYTHON" -m venv .venv || return 1
  run .venv/bin/python -m pip install --disable-pip-version-check --progress-bar off -r requirements.txt || return 1
  touch .venv/.ready
}

# -- What to do --------------------------------------------------------------------------------------------------------
needed() { # the parts a way of running it needs
  case "$1" in
    full) echo "base python ollama model project" ;;
    minimal) echo "base python project" ;;
    docker) echo "base docker" ;;
  esac
}

report() {
  local part i=1 word missing=0
  title "What is installed"
  for part in $PARTS; do
    "check_$part"
    case "$ST" in ok) word="${G}ok${N}      " ;; outdated) word="${Y}too old${N} " ;; *) word="${R}missing${N} " ;; esac
    printf -v line '  %d) %-46s %s %s' "$i" "$(label "$part")" "$word" "${D}$FOUND${N}"
    say "$line"
    case " $(needed minimal) " in *" $part "*) [ "$ST" = ok ] || missing=1 ;; esac
    i=$((i + 1))
  done
  return $missing
}

RESULTS=""; FAILED=0; RELOGIN=0
do_part() {
  local part="$1" name
  name=$(label "$part")
  "check_$part"
  if [ "$ST" = ok ]; then
    ok "$name: $FOUND, nothing to do"; RESULTS="$RESULTS  ${D}already there${N}  $name
"; return
  fi
  if [ "$ST" = outdated ]; then
    choose "$name: found $FOUND, which is too old." 1 "Update it" "Leave it"
    if [ "$CHOICE" = 2 ]; then warn "Left $name as it is"; RESULTS="$RESULTS  ${Y}left as it is${N}  $name
"; return; fi
  fi
  title "$name"
  if "install_$part" && hash -r && "check_$part" && [ "$ST" = ok ]; then
    ok "Done: $FOUND"; RESULTS="$RESULTS  ${G}installed${N}      $name
"
  else
    err "Did not work: $FOUND. Details are in install.log"; FAILED=1; RESULTS="$RESULTS  ${R}failed${N}         $name
"
  fi
}

pick_parts() {
  local answer n i part bad
  report
  say ""; say "  Type the numbers you want, for example ${B}2 3 4 6${N}."
  while :; do
    printf '  Parts: '
    read -r answer || exit 0
    SELECTED=""; bad=0
    for n in $(printf '%s' "$answer" | tr ',' ' '); do
      case "$n" in [1-6]) ;; *) bad=1 ;; esac
    done
    if [ "$bad" = 0 ] && [ -n "$answer" ]; then break; fi
    echo "  Use numbers from 1 to 6."
  done
  i=1
  for part in $PARTS; do # in this order, because the model needs Ollama and the project needs Python
    case " $(printf '%s' "$answer" | tr ',' ' ') " in *" $i "*) SELECTED="$SELECTED $part" ;; esac
    i=$((i + 1))
  done
}

trap '[ -n "$STARTED" ] && kill "$STARTED" 2> /dev/null' EXIT
trap 'echo; err "Stopped. What happened so far is in install.log"; exit 130' INT

[ "$(id -u)" != 0 ] || die "Run this as your normal user. It asks for administrator rights only where it needs them."
printf '\n=== %s ===\n' "$(date)" >> "$LOG"
MODEL=$(sed -n 's/^OLLAMA_MODEL=//p' .env 2> /dev/null | tail -1)
MODEL=${MODEL:-$DEFAULT_MODEL}

title "Invoice intake installer"
detect_os
[ "$OS" = macos ] && load_brew
detect_gpu
info "Computer:  $DISTRO ($ARCH)$([ "$WSL" = 1 ] && echo ', WSL'), $(ram_gb) GB memory, $(disk_gb) GB free disk"
info "Graphics:  $GPU_TEXT"
[ -n "$GPU_TIP" ] && warn "$GPU_TIP"

if [ -z "$MODE" ]; then
  choose "What do you want to do?" 1 \
    "Full: the app and the local AI (downloads about 5 GB if nothing is there yet)" \
    "Minimal: the app without AI, the 12 samples use saved answers" \
    "Docker: install Docker only, then start with ./docker-start.sh" \
    "Custom: pick the parts by number" \
    "Check: show what is installed, change nothing" \
    "Exit"
  case "$CHOICE" in 1) MODE=full ;; 2) MODE=minimal ;; 3) MODE=docker ;; 4) MODE=custom ;; 5) MODE=check ;; *) exit 0 ;; esac
fi

if [ "$MODE" = check ]; then
  if report; then say ""; ok "Ready. Start it with ./run.sh"; exit 0; fi
  say ""; err "Something the app needs is missing. ./install.sh installs it."; exit 1
fi
if [ "$MODE" = custom ]; then pick_parts; else SELECTED=$(needed "$MODE"); fi
if [ "$MODE" = full ] && [ "$(disk_gb)" -lt 10 ]; then warn "Less than 10 GB of disk space is free. The AI needs about 8."; fi

title "Checking and installing"
for part in $SELECTED; do do_part "$part"; done

title "Result"
say "${RESULTS%
}"
[ "$RELOGIN" = 1 ] && warn "Log out and in again before you use Docker. Until then it needs sudo."
[ "$FAILED" = 1 ] && { say ""; err "Not everything worked. Fix the points above and run ./install.sh again."; exit 1; }

say ""
if [ "$MODE" = docker ]; then info "Start it:  ./docker-start.sh   (or ./docker-start.sh quick, without AI)"; exit 0; fi
info "Start it:  ./run.sh      then open http://localhost:8000"
if [ "$YES" = 0 ] && [ -f .venv/.ready ]; then
  choose "Start it now?" 1 "Yes" "No"
  if [ "$CHOICE" = 1 ]; then
    [ -n "$STARTED" ] && kill "$STARTED" 2> /dev/null
    exec ./run.sh
  fi
fi
exit 0
