import logging
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config, logbook
from .accounting import AccountingError, Unreachable
from .models import Invoice
from .pipeline import NotAllowed, Pipeline
from .readers import own_server
from .readers.ollama import OllamaReader

logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
ACTOR = "reviewer"  # no login yet: see SUBMISSION.md section 3


class Approval(BaseModel):
    confirmed: list[str] = []


class Rejection(BaseModel):
    reason: str


def send_again_at_start(pipeline, wait_s=30):
    """After a power cut both programs start together, so accounting may need a moment. If it stays away, the app opens
    anyway and the screen offers to send the records again."""
    for _ in range(wait_s):
        try:
            return pipeline.send_again("system")
        except Unreachable:
            time.sleep(1)


def create_app(pipeline=None):
    @asynccontextmanager
    async def lifespan(app):
        if pipeline is not None:
            app.state.pipeline = pipeline
            yield
            return
        with own_server.running():
            app.state.pipeline = Pipeline()
            if config.ACCOUNTING_WAS_RESET:
                send_again_at_start(app.state.pipeline)
            app.state.pipeline.receive_folder(config.INBOX_DIR)
            app.state.pipeline.start_workers()
            logbook.log.info("Ready. Invoices are read by %s", app.state.pipeline.reader.name)
            logbook.totals(app.state.pipeline.store.all())
            if isinstance(app.state.pipeline.reader, OllamaReader):
                threading.Thread(target=app.state.pipeline.reader.warm_up, daemon=True).start()
            yield

    app = FastAPI(title="Invoice intake", lifespan=lifespan)

    def pipe() -> Pipeline:
        return app.state.pipeline

    def detail(doc_id):
        doc = pipe().store.get(doc_id)
        if doc is None:
            raise HTTPException(404, "No such invoice")
        doc.pop("page_text")
        return {**doc, "events": pipe().store.events(doc_id)}

    def act(action, doc_id, *args):
        try:
            action(doc_id, *args, ACTOR)
        except KeyError:
            raise HTTPException(404, "No such invoice")
        except NotAllowed as exc:
            raise HTTPException(409, {"en": exc.english, "ja": exc.japanese})
        return detail(doc_id)

    @app.get("/api/invoices")
    def list_invoices():
        keys = ("id", "filename", "status", "route", "accounting_id", "findings", "reader", "pages", "created",
                "started", "rerun")
        rows = []
        for doc in pipe().store.all():
            invoice = doc["invoice"] or Invoice()
            rows.append(
                {k: doc[k] for k in keys}
                | {"took": doc["took"] if doc["took"] is not None else doc["seconds"] or None}
                # Running again replaces the reading, so the screen asks first when a person has typed into it
                | {"edited": doc["status"] == "review" and invoice != (doc["original"] or Invoice())}
                | {k: getattr(invoice, k) for k in ("supplier_name", "invoice_number", "issue_date", "due_date", "total")}
            )
        return rows

    @app.get("/api/status")
    def status():
        try:
            partners, missing, up = pipe().accounting.partners(), pipe().missing_in_accounting(), True
        except AccountingError:
            partners, missing, up = [], [], False
        return {
            "reader": pipe().reader.name,
            "auto_register": config.AUTO_REGISTER,
            "max_running": config.MAX_RUNNING,
            "accounting_up": up,
            "missing_in_accounting": missing,
            "partners": [{"code": p["partner_code"], "name": p["name"]} for p in partners],
        }

    @app.post("/api/send-again")
    def send_again():
        try:
            pipe().send_again(ACTOR)
        except AccountingError as exc:
            raise HTTPException(503, {"en": exc.message, "ja": exc.message_ja})
        return status()

    @app.get("/api/invoices/{doc_id}")
    def get_invoice(doc_id: int):
        pipe().preview(doc_id)
        return detail(doc_id)

    @app.get("/api/invoices/{doc_id}/thumbnail")
    def get_thumbnail(doc_id: int):
        return get_page(doc_id, "thumb")

    @app.get("/api/invoices/{doc_id}/pages/{number}")
    def get_page(doc_id: int, number: int):
        path = pipe().images / f"{doc_id}-{number}.jpg"
        if not path.exists():
            raise HTTPException(404, "No such page")
        # Running an invoice can turn a sideways page, so the browser must ask whether its copy is still right
        return FileResponse(path, headers={"Cache-Control": "no-cache"})

    @app.put("/api/invoices/{doc_id}")
    def correct(doc_id: int, invoice: Invoice):
        return act(pipe().correct, doc_id, invoice)

    @app.post("/api/invoices/{doc_id}/run")
    def run(doc_id: int):
        return act(pipe().run, doc_id)

    @app.post("/api/invoices/{doc_id}/recheck")
    def recheck(doc_id: int):
        return act(pipe().recheck, doc_id)

    @app.post("/api/invoices/{doc_id}/approve")
    def approve(doc_id: int, approval: Approval):
        return act(pipe().approve, doc_id, approval.confirmed)

    @app.post("/api/invoices/{doc_id}/reject")
    def reject(doc_id: int, rejection: Rejection):
        if not rejection.reason.strip():
            raise HTTPException(422, {"en": "Please give a reason.", "ja": "理由を入力してください。"})
        return act(pipe().reject, doc_id, rejection.reason.strip())

    @app.post("/api/upload")
    def upload(file: UploadFile):
        data = file.file.read(config.MAX_FILE_MB * 1024 * 1024 + 1)
        if len(data) > config.MAX_FILE_MB * 1024 * 1024:
            raise HTTPException(413, {
                "en": f"The file is larger than {config.MAX_FILE_MB} MB.",
                "ja": f"ファイルが{config.MAX_FILE_MB}MBを超えています。",
            })
        doc, is_new = pipe().receive(file.filename or "upload", data, ACTOR)
        return {"id": doc["id"], "new": is_new}

    if config.WEB_DIR.exists():
        app.mount("/", StaticFiles(directory=config.WEB_DIR, html=True), name="web")
    return app


app = create_app()
