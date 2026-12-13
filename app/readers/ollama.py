import base64
import io
import time

import httpx
from pydantic import ValidationError

from .. import config
from ..models import Reading
from . import ReaderError, ReadResult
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

    def read(self, images, sha256=None):
        body = {
            "model": self.model,
            "stream": False,
            "format": strict_schema(),
            "options": {"temperature": 0, "num_ctx": 16384 if len(images) > 1 else 8192, "num_predict": 4096},
            "messages": [{"role": "user", "content": PROMPT, "images": [jpeg_base64(i) for i in images]}],
        }
        started = time.monotonic()
        try:
            response = httpx.post(f"{config.OLLAMA_URL}/api/chat", json=body, timeout=config.OLLAMA_TIMEOUT_S)
            response.raise_for_status()
            answer = response.json()
            reading = Reading.model_validate_json(answer["message"]["content"])
        except (httpx.HTTPError, ValidationError, KeyError, ValueError) as exc:
            raise ReaderError(f"The local model gave no usable answer ({type(exc).__name__})") from exc
        return ReadResult(
            reading,
            self.name,
            time.monotonic() - started,
            answer.get("prompt_eval_count", 0),
            answer.get("eval_count", 0),
        )
