from grounded import extract, private
from app import Query
from corpus import read, Path
import pytest


def test_modes():
    assert Query(query="文档").provider == "extract"
    assert Query(query="文档", provider="local").provider == "local"
    assert private("昨天实际收到了多少个请求？")
    assert not private("我们如何配置跨域？")
    assert not private("默认支持哪些方法？")
    assert extract("我们网关当前实际允许哪些来源？", {}, [])["status"] == "refused"


def test_no_citation_without_original():
    assert extract("UploadFile 从头读", {}, [])["status"] == "refused"
    assert extract("同时上传大文件和标题，怎么选参数？", {}, [])["status"] == "refused"


@pytest.mark.parametrize("split,n", [("test", 80), ("fresh", 25)])
def test_evidence_integrity(split, n):
    roots = sorted(Path("runs").glob(split + "-extract-*-v2"))
    if roots:
        root = roots[-1]
        rows = read(root / "result.json")["rows"]
    else:
        from app import active
        from grounded import search
        from evaluate import samples

        rows = []
        for sample in samples(split):
            q = sample["query"]
            r = search(active(), q, "D")
            output = extract(q, r["items"], r["order"]["D"])
            rows.append(dict(order=r["order"], outputs={"D": output}))
    assert len(rows) == n
    for x in rows:
        o = x["outputs"]["D"]
        cites = {c["number"]: c for c in o["citations"]}
        assert len(cites) <= 3
        assert set(o["context"]) <= set(x["order"]["D"][:15])
        for claim in o["claims"]:
            assert claim["refs"] and set(claim["refs"]) <= set(cites)
            if o["method"] == "原文抽取":
                source = cites[claim["refs"][0]]["text"]
                assert all(s in source for s in claim["text"].splitlines())


def test_fresh_labels_not_used_in_previous_labels():
    import json

    def spans(name):
        return {
            s["block_id"]
            for l in Path(name + ".jsonl").read_text(encoding="utf8").splitlines()
            for g in json.loads(l)["evidence_groups"]
            for s in g["accepted_spans"]
        }

    assert not spans("fresh") & (spans("dev") | spans("test"))
