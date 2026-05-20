import gzip
import json
from typing import Generator


def stream_jsonl(path: str, batch_size: int = 500) -> Generator[list, None, None]:
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        batch: list = []
        for line in f:
            if line.strip():
                batch.append(json.loads(line))
            if len(batch) >= batch_size:
                yield batch
                batch = []
        if batch:
            yield batch
