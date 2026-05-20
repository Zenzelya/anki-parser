import json

from fastapi.testclient import TestClient

from pipelines.de_wiktionary import run_lemmas
from utils.jsonl import stream_jsonl


def test_stream_jsonl_gz_reads_all(fixture_path):
    batches = list(stream_jsonl(fixture_path("de-mini.jsonl.gz"), batch_size=2))
    assert len(batches) == 3  # 5 entries split as [2, 2, 1]
    assert sum(len(b) for b in batches) == 5


def test_stream_jsonl_plain_reads_all(fixture_path):
    batches = list(stream_jsonl(fixture_path("de-mini.jsonl"), batch_size=500))
    assert len(batches) == 1
    assert len(batches[0]) == 5


def test_pipeline_run_streams_ndjson(client: TestClient, fixture_path):
    resp = client.post(
        "/pipeline/run",
        json={"step": "lemmas", "file_path": fixture_path("de-mini.jsonl"), "lang_code": "de"},
    )
    assert resp.status_code == 200
    lines = [json.loads(l) for l in resp.text.splitlines() if l]
    assert all("batch" in l and "progress" in l for l in lines)
    assert lines[-1]["progress"]["done"] >= 5
    assert lines[-1]["progress"]["total"] is None


def test_pipeline_run_gz_streams_ndjson(client: TestClient, fixture_path):
    resp = client.post(
        "/pipeline/run",
        json={"step": "lemmas", "file_path": fixture_path("de-mini.jsonl.gz"), "lang_code": "de"},
    )
    assert resp.status_code == 200
    lines = [json.loads(l) for l in resp.text.splitlines() if l]
    assert sum(len(l["batch"]) for l in lines) == 5


def test_whitelist_filters_lemmas(fixture_path):
    result = list(run_lemmas(fixture_path("de-mini.jsonl"), lang_code="de", whitelist={"Haus"}))
    words = [e["word"] for batch, _ in result for e in batch]
    assert words == ["Haus"]


def test_lang_code_filters_other_languages(fixture_path):
    result = list(run_lemmas(fixture_path("de-mini.jsonl"), lang_code="ru", whitelist=None))
    assert result == []


def test_path_traversal_rejected(client: TestClient):
    resp = client.post(
        "/pipeline/run",
        json={"step": "lemmas", "file_path": "../../etc/passwd", "lang_code": "de"},
    )
    assert resp.status_code == 400


def test_invalid_lang_code_rejected(client: TestClient, fixture_path):
    resp = client.post(
        "/pipeline/run",
        json={"step": "lemmas", "file_path": fixture_path("de-mini.jsonl"), "lang_code": "xx"},
    )
    assert resp.status_code == 422


def test_unimplemented_step_returns_400(client: TestClient, fixture_path):
    resp = client.post(
        "/pipeline/run",
        json={"step": "forms", "file_path": fixture_path("de-mini.jsonl"), "lang_code": "de"},
    )
    assert resp.status_code == 400
