"""Ollama with settings that suit this work, only while the app is open. The Ollama already on the machine is not touched.

Its normal settings read one page at a time, and keep 430 MB of main memory per page for a reuse that never comes, so the
model has to be unloaded every few pages. Here three pages are read together, nothing is kept, and the model stays loaded.
"""

import logging
import os
import shutil
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

from .. import config

log = logging.getLogger(__name__)


def _models_folder():
    """Where the model is already downloaded: for this user, or by the system service on Linux."""
    name, _, tag = config.OLLAMA_MODEL.partition(":")
    for folder in (os.getenv("OLLAMA_MODELS"), Path.home() / ".ollama/models", "/usr/share/ollama/.ollama/models"):
        if folder and os.access(Path(folder) / "manifests/registry.ollama.ai/library" / name / (tag or "latest"), os.R_OK):
            return str(folder)
    return None


@contextmanager
def running():
    """Points config.OLLAMA_URL at our own server. If it cannot start, the normal one is used, only slower."""
    before, tuned = config.OLLAMA_URL, config.OLLAMA_TUNED
    program, models = shutil.which("ollama"), _models_folder()
    if not (config.OLLAMA_OWN_SERVER and config.READER in ("auto", "ollama") and program and models):
        yield
        return
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        address = f"127.0.0.1:{free.getsockname()[1]}"
    settings = {
        "OLLAMA_HOST": address,
        "OLLAMA_MODELS": models,
        "OLLAMA_NOPRUNE": "1",  # these are somebody else's files: never tidy them up
        "OLLAMA_NUM_PARALLEL": str(config.MAX_RUNNING),
        "OLLAMA_FLASH_ATTENTION": "1",
        "OLLAMA_KV_CACHE_TYPE": "q8_0",  # half the memory per page, so that three fit on a 6 GB card
        "LLAMA_ARG_CACHE_RAM": "0",
    }
    server = subprocess.Popen(
        [program, "serve"], env={**os.environ, **settings}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        if _answers(f"http://{address}", server):
            _release(before)
            config.OLLAMA_URL, config.OLLAMA_TUNED = f"http://{address}", True
        else:
            log.warning("Could not start a model server for this app; using %s", before)
        yield
    finally:
        config.OLLAMA_URL, config.OLLAMA_TUNED = before, tuned
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()


def _answers(url, server):
    for _ in range(50):
        if server.poll() is not None:
            return False
        try:
            tags = httpx.get(f"{url}/api/tags", timeout=2).json()
            return config.OLLAMA_MODEL in {m["name"] for m in tags.get("models", [])}
        except (httpx.HTTPError, ValueError):
            time.sleep(0.2)
    return False


def _release(url):
    """The graphics card cannot hold the same model twice."""
    try:
        httpx.post(f"{url}/api/generate", json={"model": config.OLLAMA_MODEL, "keep_alive": 0}, timeout=10)
    except httpx.HTTPError:
        pass
