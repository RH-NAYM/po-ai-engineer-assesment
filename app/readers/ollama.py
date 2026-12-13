import base64
import io
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import httpx
from pydantic import ValidationError

from .. import config
from ..models import Reading, ReadLine, ReadTax
from . import ReaderError, ReadResult
from .pages import group_pages
from .prompt import PROMPT

log = logging.getLogger("invoice-intake")


def jpeg_base64(image):
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=92)
    return base64.b64encode(buffer.getvalue()).decode()


def _where(share):
    """`share` is how much of the model sits in graphics memory, from 0 to 1."""
    if share >= 0.99:
        return "the graphics card"
    return f"the graphics card ({share:.0%}) and the processor" if share > 0.01 else "the processor (a few minutes per page)"


def strict_schema():
    """Every field is required text of at least one character; an empty cell is written "-".
    Offering null instead made the local model drop printed quantities."""
    schema = Reading.model_json_schema()
    for node in [schema, *schema["$defs"].values()]:
        node["required"] = list(node["properties"])
        for name, prop in node["properties"].items():
            if prop.get("type") != "array":
                node["properties"][name] = {"type": "string", "minLength": 1}
    return schema


# A row of the table as one text, "description:...|quantity:...". As an object the model writes brackets, quotes and
# line breaks for every cell, and writing is what takes the time. Without the names it loses track of which cell is which
# when the page has no such column. No space after the colon: with one, the model misread the first character (梱 as 極).
ROWS = {"lines": list(ReadLine.model_fields), "taxes": list(ReadTax.model_fields)}
ROW_PROMPT = "\n\nWrite every entry of lines and taxes as one text, with every cell named:\n" + "\n".join(
    f"- {name}: " + "|".join(f"{cell}:..." for cell in cells) for name, cells in ROWS.items()
) + "\nWrite columns as one text with | between the headings."


def row_schema():
    schema = strict_schema()
    del schema["$defs"]
    for name, cells in ROWS.items():
        pattern = "^" + r"\|".join(cell + r':[^"\\|]+' for cell in cells) + "$"
        schema["properties"][name] = {"type": "array", "items": {"type": "string", "pattern": pattern}}
    schema["properties"]["columns"] = {"type": "string", "minLength": 1}
    return schema


def parse_answer(text):
    answer = json.loads(text)
    answer["columns"] = [heading.strip() for heading in answer["columns"].split("|")]
    for name in ROWS:
        answer[name] = [
            {key.strip(): value.strip() for key, value in (cell.split(":", 1) for cell in row.split("|"))}
            for row in answer[name]
        ]
    return Reading.model_validate(answer)


class ModelMemory:
    """Only for an Ollama with its normal settings. It keeps about 430 MB of main memory per page for reuse, up to 8 GB. Every page is different, so
    it is never reused, and a 16 GB laptop runs out. Unloading the model gives it back for a few seconds' reload."""

    PAGES_PER_LOAD = 3

    def __init__(self):
        self._state = threading.Condition()
        self._active = self._used = 0

    @contextmanager
    def use(self, unload):
        if config.OLLAMA_TUNED:  # keeps nothing
            yield
            return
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


TUNED_CONTEXT = 5120  # three of these just fit a 6 GB card; a little more and part of the model runs on the processor
KEEP_LOADED = "30m"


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

    def warm_up(self):
        """Loads the model, which takes 6 seconds or more, before the first invoice needs it."""
        if not config.OLLAMA_TUNED:
            return
        body = {"model": self.model, "keep_alive": KEEP_LOADED, "options": {"num_ctx": TUNED_CONTEXT}}
        try:
            httpx.post(f"{config.OLLAMA_URL}/api/generate", json=body, timeout=config.OLLAMA_TIMEOUT_S)
            loaded = httpx.get(f"{config.OLLAMA_URL}/api/ps", timeout=10).json().get("models") or []
        except (httpx.HTTPError, ValueError):
            return  # the first invoice loads it, or reports the problem
        for model in loaded:
            if model.get("name") == self.model and model.get("size"):
                log.info("The AI model is loaded and runs on %s", _where(model.get("size_vram", 0) / model["size"]))

    def read(self, images, sha256=None):
        started = time.monotonic()
        with ThreadPoolExecutor(config.MAX_RUNNING if config.OLLAMA_TUNED else 1) as pages:
            answers = list(pages.map(self._read_page, images))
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
        # The page and the instructions take about 3,000 tokens, a row about 40. The second try is for a page with more
        # than about 40 rows. It does not fit a 6 GB card next to the model, so it is slow but complete.
        normal, large = ((TUNED_CONTEXT, 2000), (10240, 7000)) if config.OLLAMA_TUNED else ((8192, 4096), (16384, 12000))
        try:
            with _memory.use(self._unload):
                return self._ask(image, *normal)
        except AnswerCutOff:
            with _memory.use(self._unload):
                return self._ask(image, *large)

    def _ask(self, image, context, longest):
        body = {
            "model": self.model,
            "stream": False,
            "keep_alive": KEEP_LOADED if config.OLLAMA_TUNED else "1m",
            "format": row_schema(),
            "options": {"temperature": 0, "num_ctx": context, "num_predict": longest},
            "messages": [{"role": "user", "content": PROMPT + ROW_PROMPT, "images": [jpeg_base64(image)]}],
        }
        try:
            response = httpx.post(f"{config.OLLAMA_URL}/api/chat", json=body, timeout=config.OLLAMA_TIMEOUT_S)
            response.raise_for_status()
            answer = response.json()
            if answer.get("done_reason") == "length":
                raise AnswerCutOff("The page has more rows than the local model can write down")
            reading = parse_answer(answer["message"]["content"])
        except (httpx.HTTPError, ValidationError, KeyError, ValueError) as exc:
            raise ReaderError(f"The local model gave no usable answer ({type(exc).__name__})") from exc
        return reading, answer.get("prompt_eval_count", 0), answer.get("eval_count", 0)
