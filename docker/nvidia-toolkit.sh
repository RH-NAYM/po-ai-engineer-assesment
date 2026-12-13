#!/usr/bin/env bash
# Lets Docker on Linux use an NVIDIA card: installs the NVIDIA Container Toolkit, tells Docker about it and restarts
# Docker. docker-start.sh runs this after asking. It needs a working NVIDIA driver and administrator rights.
# Follows https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html
set -euo pipefail

sudo=""
if [ "$(id -u)" != 0 ]; then sudo=sudo; fi

if ! command -v nvidia-ctk > /dev/null; then
  if command -v apt-get > /dev/null; then
    source=https://nvidia.github.io/libnvidia-container
    key=/etc/apt/keyrings/nvidia-container-toolkit.asc
    $sudo install -d -m 0755 /etc/apt/keyrings
    curl -fsSL "$source/gpgkey" | $sudo tee "$key" > /dev/null
    $sudo chmod a+r "$key"
    echo "deb [signed-by=$key] $source/stable/deb/$(dpkg --print-architecture) /" |
      $sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list > /dev/null
    $sudo apt-get update
    $sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y nvidia-container-toolkit
  elif command -v pacman > /dev/null; then
    $sudo pacman -S --needed --noconfirm nvidia-container-toolkit
  else
    echo "This works on Ubuntu, Debian and Arch. For other systems see the guide:"
    echo "https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html"
    exit 1
  fi
fi

$sudo nvidia-ctk runtime configure --runtime=docker

running=$(docker ps -q) # a restart stops these, so they are started again
$sudo systemctl restart docker
# shellcheck disable=SC2086 # one word per container
if [ -n "$running" ]; then docker start $running > /dev/null || echo "Some containers did not start again. See: docker ps -a"; fi
