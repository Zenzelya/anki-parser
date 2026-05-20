from typing import Generator

from utils.jsonl import stream_jsonl


def run_lemmas(
    file_path: str,
    lang_code: str,
    whitelist: set[str] | None,
    batch_size: int = 500,
) -> Generator[tuple[list, int], None, None]:
    done = 0
    for raw_batch in stream_jsonl(file_path, batch_size):
        out = [
            e
            for e in raw_batch
            if e.get("lang_code") == lang_code
            and (whitelist is None or e["word"] in whitelist)
        ]
        done += len(raw_batch)
        if out:
            yield out, done


def run_forms(*_args, **_kwargs):
    raise NotImplementedError("forms: implemented in TASK-3")


def run_links(*_args, **_kwargs):
    raise NotImplementedError("links: implemented in TASK-6")


def run_pdf_seed(*_args, **_kwargs):
    raise NotImplementedError("pdf-seed: implemented in TASK-5")


def run_freq(*_args, **_kwargs):
    raise NotImplementedError("freq: implemented in TASK-7")
