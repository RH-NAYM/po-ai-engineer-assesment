import json

from .. import config
from ..models import Reading
from . import ReaderError, ReadResult


def path_for(sha256):
    return config.RECORDED_DIR / f"{sha256[:16]}.json"


class RecordedReader:
    """Replays real, unedited answers saved from a model, so the project runs on a machine without one.
    It only knows the sample invoices. Checks, registration and review run live as usual."""

    name = "saved answers from the local model (no AI running)"

    def read(self, images, sha256=None):
        path = path_for(sha256)
        if not path.exists():
            raise ReaderError("No AI model is available, and there is no recorded reading for this file")
        saved = json.loads(path.read_text(encoding="utf-8"))
        return ReadResult(
            Reading.model_validate(saved["reading"]),
            f"recorded ({saved['reader']})",
            saved["seconds"],
            saved["input_tokens"],
            saved["output_tokens"],
        )
