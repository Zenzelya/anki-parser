import asyncio
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from config import settings
from worker import create_worker
from producer import close as close_producer
from modules.wiktionary import scraper, parser, validator
from modules.wiktionary.schemas import ParseJobPayload

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: launch BullMQ worker in background
    worker = create_worker()
    worker_task = asyncio.ensure_future(worker.run())
    logger.info("BullMQ worker started (queue=parse:jobs, concurrency=%d)", settings.worker_concurrency)

    yield

    # Shutdown: close worker and queue
    logger.info("Shutting down BullMQ worker...")
    await worker.close()
    worker_task.cancel()
    await close_producer()


app = FastAPI(
    title="Anki Parser Service",
    description="Wiktionary scraper + parser. Processes BullMQ jobs.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "parser"}


@app.get("/parse")
async def parse_debug(
    lemma: str,
    language: str = "de",
    translation_langs: str = "ru,en,de",
    homonym_index: int = 0,
):
    """
    Debug endpoint: parse a word directly without BullMQ.
    Returns full parsed result synchronously.
    """
    langs = [l.strip() for l in translation_langs.split(",") if l.strip()]

    try:
        html, url = await scraper.fetch_page(lemma, language)
    except scraper.ScraperError as exc:
        raise HTTPException(status_code=404 if exc.error_type == "NOT_FOUND" else 502, detail=str(exc))

    try:
        static, dynamic = parser.parse(
            html=html,
            lemma=lemma,
            language=language,
            translation_langs=langs,
            homonym_index=homonym_index,
            url=url,
        )
    except parser.ParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    errors = validator.validate(static, dynamic)

    return JSONResponse({
        "static": static.model_dump(),
        "dynamic": dynamic.model_dump(exclude_none=True),
        "validation_errors": errors,
        "url": url,
    })


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.http_port,
        reload=False,
        log_level="info",
    )
