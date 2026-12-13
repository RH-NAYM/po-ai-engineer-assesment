"""The AI readers. Each takes page images and returns a Reading; nothing else in the app knows which one ran."""

from dataclasses import dataclass, field

from .. import config
from ..models import Reading


class ReaderError(Exception):
    pass


@dataclass
class ReadResult:
    reading: Reading
    reader: str
    seconds: float
    input_tokens: int = 0
    output_tokens: int = 0
    # Usually one. (reading, page indexes) for every invoice found in the file
    parts: list[tuple[Reading, list[int]]] = field(default_factory=list)


def choose_reader(name=None):
    from .gemini import GeminiReader
    from .ollama import OllamaReader
    from .recorded import RecordedReader

    name = name or config.READER
    if name == "auto":
        local = OllamaReader()
        return local if local.available() else RecordedReader()
    readers = {"ollama": OllamaReader, "gemini": GeminiReader, "recorded": RecordedReader}
    if name not in readers:
        raise SystemExit(f"READER must be auto, {', '.join(readers)}; got {name!r}")
    return readers[name]()
