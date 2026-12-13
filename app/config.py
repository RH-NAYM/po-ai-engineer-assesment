import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _env(name, default):
    return os.getenv(name) or default


READER = _env("READER", "auto")
OLLAMA_URL = _env("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = _env("OLLAMA_MODEL", "qwen3-vl:4b-instruct")
# true = start an Ollama of our own with faster settings (app/readers/own_server.py). false = use the one at OLLAMA_URL.
OLLAMA_OWN_SERVER = _env("OLLAMA_OWN_SERVER", "true").lower() == "true" and "localhost:11434" in OLLAMA_URL
# Set while our own server is running. In Docker the Ollama container already has those settings.
OLLAMA_TUNED = _env("OLLAMA_TUNED", "false").lower() == "true"
OLLAMA_TIMEOUT_S = int(_env("OLLAMA_TIMEOUT_S", "300"))
GEMINI_API_KEY = _env("GEMINI_API_KEY", "")
GEMINI_MODEL = _env("GEMINI_MODEL", "gemini-3.8-flash")

# Invoices processed at the same time, 3 at most. A 6 GB graphics card has room for 3 pages next to
# the model.
MAX_RUNNING = max(1, min(3, int(_env("MAX_RUNNING", "3"))))
# false = an invoice waits until a person presses Run. true = every new invoice starts by itself.
AUTO_RUN = _env("AUTO_RUN", "false").lower() == "true"
# Set by run.sh when it has just started the mock API, which begins empty
ACCOUNTING_WAS_RESET = _env("ACCOUNTING_WAS_RESET", "") == "1"

AUTO_REGISTER = _env("AUTO_REGISTER", "true").lower() == "true"
ACCOUNTING_URL = _env("ACCOUNTING_URL", "http://localhost:8080")
ACCOUNTING_API_KEY = _env("ACCOUNTING_API_KEY", "demo-key-1234")
OUR_COMPANY = _env("OUR_COMPANY", "サンプル商事")

DATA_DIR = Path(_env("DATA_DIR", str(ROOT / "data")))
INBOX_DIR = Path(_env("INBOX_DIR", str(ROOT / "invoices")))
RECORDED_DIR = ROOT / "recorded"
WEB_DIR = ROOT / "web" / "dist"
MAX_FILE_MB = 20
MAX_PAGES = 30
