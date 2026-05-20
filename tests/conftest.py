import pytest
from pathlib import Path
from fastapi.testclient import TestClient
import main


@pytest.fixture(autouse=True)
def allow_fixture_dir(monkeypatch):
    fixtures = str(Path(__file__).parent / "fixtures")
    monkeypatch.setattr(main, "_ALLOWED_DATA_DIRS", ["/data", "/app/data", fixtures])


@pytest.fixture
def client() -> TestClient:
    return TestClient(main.app)


@pytest.fixture
def fixture_path():
    base = Path(__file__).parent / "fixtures"
    return lambda name: str(base / name)
