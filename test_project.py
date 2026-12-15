import random, hashlib
from pathlib import Path
from fastapi.testclient import TestClient
from bs4 import BeautifulSoup
from app import app, active
from engine import tokenize, rank, fuse
from answer import validate, respond
from evaluate import samples, score, evidence
from corpus import parse

client = TestClient(app)


def test_rrf():
    assert rank({"b": 1, "a": 1}, 2) == ["a", "b"]
    assert fuse(["x", "y"], ["y"]) == {"x": 1 / 61, "y": 1 / 61 + 1 / 62}
    assert {"uploadfile", "use_cache", "http 422"} <= set(
        tokenize("UploadFile use_cache HTTP 422")
    )


def test_labels():
    e = active()
    seen = set()
    for s, n in [("dev", 40), ("test", 80)]:
        xs = samples(s)
        assert len(xs) == n
        docs = set()
        assert [
            sum(x["type"] == k for x in xs)
            for k in ["term", "semantic", "multi", "unanswerable"]
        ] == [n * 3 // 10, n * 3 // 10, n // 5, n // 5]
        for x in xs:
            assert x["snapshot_id"] == e.docs[0]["snapshot_id"]
            for g in x["evidence_groups"]:
                assert any(evidence(r, [g]) for r in e.rows.values()), x["qid"]
                for span in g["accepted_spans"]:
                    docs.add(span["doc_id"])
                    b = next(
                        b
                        for b in e.blocks[span["doc_id"]]
                        if b["block_id"] == span["block_id"]
                    )
                    assert b["text"][span["start"] : span["end"]] == span["quote"]
        assert not seen & docs
        seen.update(docs)


def test_snapshot():
    e = active()
    for r in random.Random(18).sample(list(e.rows.values()), 10):
        path = Path("raw", r["sha256"] + ".html")
        assert hashlib.sha256(path.read_bytes()).hexdigest() == r["sha256"]
        assert BeautifulSoup(path.read_text(encoding="utf8"), "html.parser").find(
            id=r["anchor"]
        )
        blocks = parse(r)
        text = "\n".join(b["text"] for b in blocks if b["block_id"] in r["block_ids"])
        assert r["text"].strip() in text


def test_metrics():
    d = score(["a", "b", "c"], {"a": [], "b": [1], "c": [1]}, 2)
    assert d["recall"] == d["mrr"] == 0.5 and not d["full"]


def test_validation():
    assert (
        validate({"claims": [{"text": "测试", "refs": [1]}]}, [])["status"] == "refused"
    )
    assert (
        validate({"claims": [{"text": "测试", "refs": [True]}]}, [])["status"]
        == "refused"
    )


def test_api():
    assert client.post("/ask", json={"query": "   "}).status_code == 422
    assert client.get("/traces/notfound").status_code == 404
    xs = samples("dev")
    for mode in "ABC":
        r = client.post("/search", json={"query": xs[0]["query"], "mode": mode}).json()
        assert r["top"] == r["order"][mode][:5]
    q = xs[8]["query"]
    r = client.post("/ask", json={"query": q}).json()
    assert len(r["citations"]) == 2 and r["status"] == "answered"
    assert set(r["order"]["C"]) == set(r["order"]["D"])
    assert client.get("/traces/" + r["trace_id"]).json() == r
    c = r["citations"][0]["chunk_id"]
    assert client.get("/source/" + r["index"] + "/" + c).json()
    assert respond(q, r["items"], [c])["status"] == "partial"
    assert (
        client.post("/ask", json={"query": xs[10]["query"]}).json()["status"]
        == "refused"
    )
    assert sorted(client.get("/runs").json()) == sorted(
        p.parent.name for p in Path("runs").glob("*/result.json")
    )


def test_deepseek_stub(monkeypatch):
    import answer

    class Mock:
        def raise_for_status(self):
            pass

        def json(self):
            return dict(
                model="mock",
                usage={},
                choices=[
                    dict(
                        message=dict(
                            content='{"claims":[{"text":"example","refs":[45]}],"missing":[]}'
                        )
                    )
                ],
            )

    monkeypatch.setenv("DEEPSEEK_API_KEY", "stub")
    monkeypatch.setattr(answer.requests, "post", lambda *a, **kw: Mock())
    assert respond("test", {}, [], "deepseek")["status"] == "refused"
