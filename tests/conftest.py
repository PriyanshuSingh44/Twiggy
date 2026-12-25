import os
import tempfile

folder = tempfile.TemporaryDirectory()
os.environ["TWIGGY_SESSION_DB"] = folder.name + "/web_sessions.db"
os.environ.update(DATABASE_URL="sqlite:///" + folder.name + "/test.db", SIM_TIME="1797836400")
import pytest
from fastapi.testclient import TestClient

from backend.app import db, seed
from backend.app.main import app


@pytest.fixture(scope="session")
def client():
    db.meta.create_all(db.engine)
    seed.seed()
    with TestClient(app) as c:
        yield c
    db.engine.dispose()
