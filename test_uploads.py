from fastapi.testclient import TestClient
from app import app
from uploads import LIMIT

client = TestClient(app)


def test_bad_document():
    assert (
        client.post(
            "/file-search", content=b"bad", headers={"X-Question": "BM25"}
        ).status_code
        == 422
    )


def test_limit():
    assert (
        client.post(
            "/file-search", content=b"x" * (LIMIT + 1), headers={"X-Question": "BM25"}
        ).status_code
        == 413
    )


def test_empty_question():
    assert client.post("/file-search", content=b"bad").status_code == 422
