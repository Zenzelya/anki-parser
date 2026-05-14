import asyncio
import logging
from bullmq import Worker, Job
from config import settings
from modules.wiktionary import scraper, parser, validator
from modules.wiktionary.scraper import ScraperError
from modules.wiktionary.parser import ParseError
from modules.wiktionary.schemas import ParseJobPayload, ParseResult
from producer import send_result

logger = logging.getLogger(__name__)

JOB_QUEUE = "parse:jobs"


async def process(job: Job, token: str) -> dict:
    """
    Main BullMQ job processor.

    Network/infrastructure errors → raise → BullMQ retries.
    Parse/validation errors → return result with validation_errors populated.
    """
    payload = ParseJobPayload(**job.data)
    logger.info(
        "Processing job %s: lemma=%s lang=%s homonym_index=%d",
        job.id, payload.lemma, payload.language, payload.homonym_index,
    )

    # 1. Fetch HTML (skip if already cached)
    if payload.raw_html:
        html = payload.raw_html
        url = f"https://{payload.language}.wiktionary.org/wiki/{payload.lemma}"
        logger.debug("Job %s: using cached HTML (%d bytes)", job.id, len(html))
    else:
        try:
            html, url = await scraper.fetch_page(payload.lemma, payload.language)
            logger.debug("Job %s: fetched %d bytes from %s", job.id, len(html), url)
        except ScraperError as exc:
            if exc.error_type == "NOT_FOUND":
                # Page doesn't exist → soft failure, don't retry
                result = ParseResult(
                    word_id=payload.word_id,
                    raw_html="",
                    static=_make_empty_static(payload),
                    dynamic={},
                    validation_errors=[f"NOT_FOUND: {exc}"],
                )
                await send_result(result.model_dump())
                return {}
            # Network errors → raise → BullMQ retries
            raise

    # 2. Parse HTML
    try:
        static, dynamic = parser.parse(
            html=html,
            lemma=payload.lemma,
            language=payload.language,
            translation_langs=payload.translation_langs,
            homonym_index=payload.homonym_index,
            url=url,
        )
    except ParseError as exc:
        logger.warning("Job %s: parse error: %s", job.id, exc)
        result = ParseResult(
            word_id=payload.word_id,
            raw_html=html,
            static=_make_empty_static(payload),
            dynamic={},
            validation_errors=[f"PARSE_ERROR: {exc}"],
        )
        await send_result(result.model_dump())
        return {}

    # 3. Validate
    errors = validator.validate(static, dynamic)

    # 4. Send result (with or without validation errors)
    result = ParseResult(
        word_id=payload.word_id,
        raw_html=html,
        static=static,
        dynamic=dynamic,
        validation_errors=errors,
    )

    await send_result(result.model_dump())

    if errors:
        logger.warning("Job %s: validation errors: %s", job.id, errors)
    else:
        logger.info("Job %s: completed successfully for %s", job.id, payload.lemma)

    return {}


def _make_empty_static(payload: ParseJobPayload):
    from modules.wiktionary.schemas import WordStatic
    return WordStatic(
        lemma=payload.lemma,
        language=payload.language,
        part_of_speech="no data",
    )


def create_worker() -> Worker:
    return Worker(
        JOB_QUEUE,
        process,
        {
            "connection": settings.redis_opts,
            "concurrency": settings.worker_concurrency,
            "autorun": False,
        },
    )
