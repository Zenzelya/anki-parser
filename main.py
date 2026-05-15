import asyncio
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from config import settings
from modules.wiktionary.worker import create_worker
from modules.morphology.worker import create_worker as create_morphology_worker, close_result_queue
from modules.wiktionary.producer import close as close_producer
from modules.wiktionary import scraper, parser, validator
from modules.wiktionary.schemas import ParseJobPayload
from modules.morphology import registry as morphology_registry

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Init morphology analyzers (loads dwdsmor automata)
    morphology_registry.init()

    # Startup: launch BullMQ workers in background
    parse_worker = create_worker()
    morphology_worker = create_morphology_worker()

    parse_task = asyncio.ensure_future(parse_worker.run())
    morphology_task = asyncio.ensure_future(morphology_worker.run())

    logger.info("Workers started: parse-jobs, lemma-analysis-jobs (concurrency=%d)", settings.worker_concurrency)

    yield

    logger.info("Shutting down workers...")
    await parse_worker.close()
    await morphology_worker.close()
    parse_task.cancel()
    morphology_task.cancel()
    await close_producer()
    await close_result_queue()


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
