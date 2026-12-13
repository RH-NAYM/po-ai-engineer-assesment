#!/usr/bin/env bash
# Checks the Docker files and the start scripts. Needs only Docker.
set -euo pipefail
cd "$(dirname "$0")/.."
docker run --rm -i hadolint/hadolint:v2.14.0 < Dockerfile
docker run --rm -v "$PWD":/w:ro -w /w koalaman/shellcheck:v0.10.0 install.sh run.sh reset.sh docker-start.sh docker/nvidia-toolkit.sh scripts/*.sh
docker compose config --quiet
docker compose -f docker-compose.yml -f docker-compose.gpu.yml config --quiet
echo "OK"
