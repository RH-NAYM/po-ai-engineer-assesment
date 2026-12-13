#!/usr/bin/env bash
# Starts the whole system in Docker and picks the fastest way this computer offers to run the AI. Mac and Linux.
#   ./docker-start.sh          everything, with the AI
#   ./docker-start.sh cpu      the same, but on the processor, without looking for a graphics card
#   ./docker-start.sh quick    no AI and no 3.3 GB download: the 12 samples use saved readings
# Stop: docker compose down        Delete results and model as well: docker compose down -v
set -euo pipefail
cd "$(dirname "$0")"

case "${1:-}" in ""|cpu|quick) ;; *) echo "Unknown option: $1 (possible: cpu, quick)"; exit 2 ;; esac

runs_on=""
MODEL="${OLLAMA_MODEL:-qwen3-vl:4b-instruct}"
docker info > /dev/null 2>&1 || { echo "Docker is not running. Start Docker Desktop (or the Docker service) and try again."; exit 1; }

card_works_in_docker() {
  docker run --rm --gpus all --entrypoint nvidia-smi "$(docker compose config --images ollama)" > /dev/null 2>&1
}

# Docker Desktop brings its own NVIDIA support, and a Docker from snap or without root is set up differently
can_install_toolkit() {
  local docker
  docker=$(docker info --format '{{.OperatingSystem}} {{.DockerRootDir}} {{.SecurityOptions}}')
  case "$docker" in *"Docker Desktop"*|*/snap/*|*rootless*) return 1 ;; esac
  [ "$(uname)" = Linux ] && command -v systemctl > /dev/null && { command -v apt-get || command -v pacman; } > /dev/null
}

nvidia_in_docker() {
  if ! nvidia-smi > /dev/null 2>&1; then
    if command -v lspci > /dev/null && lspci | grep -qiE '(vga|3d|display).*nvidia'; then
      echo "This computer has an NVIDIA card, but its driver is not working. Install the driver to use the card."
    fi
    return 1
  fi
  echo "NVIDIA card found. Checking whether Docker can use it..."
  docker compose pull --quiet ollama
  card_works_in_docker && return 0

  if ! can_install_toolkit; then
    echo "Docker cannot use the card. This guide explains the setup:"
    echo "https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html"
    return 1
  fi
  echo
  echo "Docker cannot use the card yet. It needs the NVIDIA Container Toolkit, which I can set up now."
  echo "This asks for your password and restarts Docker. Containers that are running stop for a moment and start again."
  if [ ! -t 0 ]; then echo "Nobody is here to answer, so this is skipped. To set it up: docker/nvidia-toolkit.sh"; return 1; fi
  printf 'Set it up? [Y/n] '
  read -r answer || answer=n
  case "$answer" in ""|y|Y|yes|Yes) ;; *) echo "Skipped."; return 1 ;; esac
  if docker/nvidia-toolkit.sh && card_works_in_docker; then return 0; fi
  echo "That did not work. The messages above say why."
  return 1
}

# Docker on a Mac cannot use the Apple graphics chip, but an Ollama installed on the Mac can.
ollama_on_mac() {
  [ "$(uname)" = Darwin ] && curl -fsS --max-time 3 http://localhost:11434/api/tags 2> /dev/null | grep -q "\"$MODEL\""
}

if [ "${1:-}" = quick ]; then
  echo "Quick look: no AI, the samples use saved readings."
  READER=recorded docker compose up --build --detach --wait --no-deps accounting app
elif [ "${1:-}" != cpu ] && ollama_on_mac; then
  runs_on="the Ollama on this Mac"
  echo "Using the Ollama on this Mac, which can use its graphics chip."
  DOCKER_OLLAMA_URL=http://host.docker.internal:11434 DOCKER_OLLAMA_TUNED=false \
    docker compose up --build --detach --wait --no-deps accounting app
else
  files=(-f docker-compose.yml)
  if [ "${1:-}" != cpu ] && nvidia_in_docker; then
    runs_on="the graphics card, $(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"
    echo "Using the graphics card."
    files+=(-f docker-compose.gpu.yml)
  else
    runs_on="the processor, a few minutes per page"
    echo "Using the processor. This works, but one page takes minutes instead of seconds."
    if [ "$(uname)" = Darwin ]; then
      echo "Faster on a Mac: install https://ollama.com, run 'ollama pull $MODEL', then start this again."
    elif command -v ollama > /dev/null; then
      echo "Faster here: ./run.sh uses the Ollama already on this computer."
    fi
  fi
  echo "The first start downloads about 7 GB, so it can take a while."
  docker compose "${files[@]}" up --build --detach accounting model
  docker compose logs --follow --no-log-prefix model || true
  docker compose "${files[@]}" up --detach --wait app
fi

echo
echo "  Open:  http://localhost:${PORT:-8000}"
if [ -n "$runs_on" ]; then echo "  AI:    runs on $runs_on"; fi
echo "  Logs:  docker compose logs -f app"
echo "  Stop:  docker compose down"
