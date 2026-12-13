import base64
import io
import threading
import time
from contextlib import contextmanager

import httpx
from pydantic import ValidationError

from .. import config
from ..models import Reading
from . import ReaderError, ReadResult
from .pages import group_pages
from .prompt import PROMPT


def jpeg_base64(image):
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=92)
    return base64.b64encode(buffer.getvalue()).decode()


def strict_schema():
    """Every field is required text of at least one character; an empty cell is written "-".
    Offering null instead made the local model drop printed quantities (see SUBMISSION.md section 5)."""
    schema = Reading.model_json_schema()
    for node in [schema, *schema["$defs"].values()]:
        node["required"] = list(node["properties"])
        for name, prop in node["properties"].items():
            if prop.get("type") != "array":
                node["properties"][name] = {"type": "string", "minLength": 1}
    return schema


class ModelMemory:
    """Ollama keeps about 430 MB of main memory per page for reuse, up to 8 GB. Every page is different, so
    it is never reused, and a 16 GB laptop runs out. Unloading the model gives it back for a few seconds' reload."""

    PAGES_PER_LOAD = 3

    def __init__(self):
        self._state = threading.Condition()
        self._active = self._used = 0

    @contextmanager
    def use(self, unload):
        with self._state:
            while self._used >= self.PAGES_PER_LOAD:
                if self._active == 0:
                    unload()
                    self._used = 0
                else:
                    self._state.wait()
            self._used += 1
            self._active += 1
        try:
            yield
        finally:
            with self._state:
                self._active -= 1
                self._state.notify_all()


_memory = ModelMemory()


class AnswerCutOff(ReaderError):
    pass


class OllamaReader:
    def __init__(self, model=None):
        self.model = model or config.OLLAMA_MODEL
        self.name = f"local: {self.model}"

    def available(self):
        try:
            tags = httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=3).json()
        except (httpx.HTTPError, ValueError):
            return False
        return self.model in {m["name"] for m in tags.get("models", [])}

    def _unload(self):
        try:
            httpx.post(f"{config.OLLAMA_URL}/api/generate", json={"model": self.model, "keep_alive": 0}, timeout=30)
        except httpx.HTTPError:
            pass  # the next read reports it if Ollama is really gone

    def read(self, images, sha256=None):
        started = time.monotonic()
        answers = [self._read_page(image) for image in images]
        parts = group_pages([reading for reading, _, _ in answers])
        return ReadResult(
            parts[0][0],
            self.name,
            time.monotonic() - started,
            sum(tokens for _, tokens, _ in answers),
            sum(tokens for _, _, tokens in answers),
            parts,
        )

    def _read_page(self, image):
        try:
            with _memory.use(self._unload):
                return self._ask(image, context=8192, longest=4096)
        except AnswerCutOff:
            # About 40 rows fit above. 16384 does not fit a 6 GB card next to the model, so it is slow but complete.
            with _memory.use(self._unload):
                return self._ask(image, context=16384, longest=12000)

    def _ask(self, image, context, longest):
        body = {
            "model": self.model,
            "stream": False,
            "keep_alive": "1m",
            "format": strict_schema(),
            "options": {"temperature": 0, "num_ctx": context, "num_predict": longest},
            "messages": [{"role": "user", "content": PROMPT, "images": [jpeg_base64(image)]}],
        }
        try:
            response = httpx.post(f"{config.OLLAMA_URL}/api/chat", json=body, timeout=config.OLLAMA_TIMEOUT_S)
            response.raise_for_status()
            answer = response.json()
            if answer.get("done_reason") == "length":
                raise AnswerCutOff("The page has more rows than the local model can write down")
            reading = Reading.model_validate_json(answer["message"]["content"])
        except (httpx.HTTPError, ValidationError, KeyError, ValueError) as exc:
            raise ReaderError(f"The local model gave no usable answer ({type(exc).__name__})") from exc
        return reading, answer.get("prompt_eval_count", 0), answer.get("eval_count", 0)
