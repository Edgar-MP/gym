import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./test.db"
os.environ["AUTO_CREATE_TABLES"] = "true"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["UPLOAD_DIR"] = "test_uploads"

from app.db.base import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    upload_dir = Path(os.environ["UPLOAD_DIR"])
    if upload_dir.exists():
        for child in upload_dir.iterdir():
            child.unlink()
        upload_dir.rmdir()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
