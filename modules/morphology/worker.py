import logging
from bullmq import Worker, Queue, Job
from config import settings
from . import registry
from .schemas import MorphologyJobPayload

logger = logging.getLogger(__name__)

JOBS_QUEUE = "lemma-analysis-jobs"
RESULTS_QUEUE = "lemma-analysis-results"

_result_queue: Queue | None = None


def _get_result_queue() -> Queue:
    global _result_queue
    if _result_queue is None:
        _result_queue = Queue(RESULTS_QUEUE, {"connection": settings.redis_opts})
    return _result_queue


async def close_result_queue() -> None:
    global _result_queue
    if _result_queue is not None:
        await _result_queue.close()
        _result_queue = None


async def process(job: Job, token: str) -> dict:
    payload = MorphologyJobPayload(**job.data)
    logger.debug("Analyzing %r (lang=%s run=%s)", payload.word, payload.language, payload.run_id)

    analyzer = registry.get(payload.language)
    if analyzer is None:
        result = dict(
            run_id=payload.run_id,
            original_word=payload.word,
            language=payload.language,
            frequency=payload.frequency,
            lemma=None,
            part_of_speech=None,
            forms=None,
            error=f"unsupported_language:{payload.language}",
        )
        await _get_result_queue().add("result", result)
        return {}

    result = analyzer.analyze(payload.run_id, payload.word, payload.frequency)
    await _get_result_queue().add("result", result.model_dump())

    if result.error:
        logger.warning("Analysis failed for %r: %s", payload.word, result.error)
    else:
        logger.debug("Done: %r → lemma=%r pos=%r", payload.word, result.lemma, result.part_of_speech)

    return {}


def create_worker() -> Worker:
    return Worker(
        JOBS_QUEUE,
        process,
        {
            "connection": settings.redis_opts,
            "concurrency": settings.worker_concurrency,
            "autorun": False,
        },
    )
