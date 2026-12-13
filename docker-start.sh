#!/usr/bin/env bash
# Starts the whole system in Docker and picks the fastest way this computer offers to run the AI. Mac and Linux.
#   ./docker-start.sh          everything, with the AI
#   ./docker-start.sh quick    no AI and no 3.3 GB download: the 12 samples use saved readings
# Stop: docker compose down        Delete results and model as well: docker compose down -v
set -euo pipefail
cd "$(dirname "$0")"

MODEL="${OLLAMA_MODEL:-qwen3-vl:4b-instruct}"
docker info > /dev/null 2>&1 || { echo "Docker is not running. Start Docker Desktop (or the Docker service) and try again."; exit 1; }

nvidia_in_docker() {
  command -v nvidia-smi > /dev/null && nvidia-smi > /dev/null 2>&1 || return 1
  echo "NVIDIA card found. Checking whether Docker can use it..."
  docker compose pull --quiet ollama
  docker run --rm --gpus all --entrypoint nvidia-smi "$(docker compose config --images ollama)" > /dev/null 2>&1 && return 0
  echo "Docker cannot use the card: the NVIDIA Container Toolkit is missing"
  echo "(https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)."
  return 1
}

# Docker on a Mac cannot use the Apple graphics chip, but an Ollama installed on the Mac can.
ollama_on_mac() {
  [ "$(uname)" = Darwin ] && curl -fsS --max-time 3 http://localhost:11434/api/tags 2> /dev/null | grep -q "\"$MODEL\""
}

if [ "${1:-}" = quick ]; then
  echo "Quick look: no AI, the samples use saved readings."
  READER=recorded docker compose up --build --detach --wait --no-deps accounting app
elif ollama_on_mac; then
  echo "Using the Ollama on this Mac, which can use its graphics chip."
  DOCKER_OLLAMA_URL=http://host.docker.internal:11434 DOCKER_OLLAMA_TUNED=false \
    docker compose up --build --detach --wait --no-deps accounting app
else
  files=(-f docker-compose.yml)
  if nvidia_in_docker; then
    echo "Using the graphics card."
    files+=(-f docker-compose.gpu.yml)
  else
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
echo "  Logs:  docker compose logs -f app"
echo "  Stop:  docker compose down"
