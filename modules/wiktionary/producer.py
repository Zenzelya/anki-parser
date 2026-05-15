from bullmq import Queue
from config import settings

RESULT_QUEUE = "parse-results"

_queue: Queue | None = None


def get_result_queue() -> Queue:
    global _queue
    if _queue is None:
        _queue = Queue(RESULT_QUEUE, {"connection": settings.redis_opts})
    return _queue


async def send_result(result: dict) -> None:
    queue = get_result_queue()
    await queue.add("result", result)


async def close() -> None:
    global _queue
    if _queue is not None:
        await _queue.close()
        _queue = None
