import time

import httpx
from pydantic import ValidationError

from .. import config
from ..models import Reading
from . import ReaderError, ReadResult
from .ollama import jpeg_base64, strict_schema
from .pages import group_pages
from .prompt import PROMPT

BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiReader:
    def __init__(self, model=None):
        if not config.GEMINI_API_KEY:
            raise SystemExit("READER=gemini needs GEMINI_API_KEY in .env")
        self.model = model or config.GEMINI_MODEL
        self.name = f"cloud: {self.model}"

    def read(self, images, sha256=None):
        answers = [self._read_page(image) for image in images]
        parts = group_pages([a.reading for a in answers])
        return ReadResult(
            parts[0][0], self.name, sum(a.seconds for a in answers),
            sum(a.input_tokens for a in answers), sum(a.output_tokens for a in answers), parts,
        )

    def _read_page(self, page):
        image = {"inline_data": {"mime_type": "image/jpeg", "data": jpeg_base64(page)}}
        body = {
            "contents": [{"parts": [image, {"text": PROMPT}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseJsonSchema": strict_schema(),
            },
        }
        headers = {"x-goog-api-key": config.GEMINI_API_KEY}  # a header, so the key never lands in a logged URL
        started = time.monotonic()
        try:
            for attempt in range(3):
                response = httpx.post(
                    f"{BASE}/models/{self.model}:generateContent", json=body, headers=headers, timeout=120
                )
                if response.status_code not in (429, 503) or attempt == 2:
                    break
                time.sleep(10 * (attempt + 1))
            response.raise_for_status()
            answer = response.json()
            text = "".join(p.get("text", "") for p in answer["candidates"][0]["content"]["parts"])
            reading = Reading.model_validate_json(text)
        except httpx.HTTPStatusError as exc:
            raise ReaderError(f"Gemini answered HTTP {exc.response.status_code}") from exc
        except (httpx.HTTPError, ValidationError, KeyError, IndexError, ValueError) as exc:
            raise ReaderError(f"Gemini gave no usable answer ({type(exc).__name__})") from exc
        usage = answer.get("usageMetadata", {})
        output = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
        return ReadResult(reading, self.name, time.monotonic() - started, usage.get("promptTokenCount", 0), output)
