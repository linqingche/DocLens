from pathlib import Path
from uploads import file_search
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from typing import Literal
from engine import Engine, device, ms
from live import interactive
from grounded import extract, search as grounded_search
from corpus import read, dump
from functools import lru_cache
from threading import Lock
import time, uuid, os, re

app = FastAPI(title="DocLens", version="1.0")
app.post("/file-search")(file_search)
lock = Lock()


@lru_cache(1)
def load(version):
    return Engine(version)


def active():
    return load(read("indexes/active.json"))


class Query(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=300)
    mode: Literal["A", "B", "C", "D"] = "D"
    provider: Literal["extract", "local", "deepseek"] = "extract"


@app.get("/info")
def info():
    e = active()
    return dict(
        device=device,
        index=e.version,
        docs=len(e.docs),
        chunks=len(e.rows),
        snapshot=e.docs[0]["snapshot_id"],
        deepseek=bool(os.getenv("DEEPSEEK_API_KEY")),
    )


def process(x, answer):
    with lock:
        if answer and x.provider == "deepseek" and not os.getenv("DEEPSEEK_API_KEY"):
            raise HTTPException(503, "未配置 DEEPSEEK_API_KEY")
        start = time.perf_counter()
        result = (
            grounded_search(active(), x.query, x.mode)
            if x.provider == "extract"
            else active().search(x.query, x.mode)
        )
        if answer:
            result.update(
                extract(x.query, result["items"], result["order"][x.mode])
                if x.provider == "extract"
                else interactive(x.query, result["items"], result["top"], x.provider)
            )
        result.update(
            trace_id=uuid.uuid4().hex,
            total_ms=ms(start),
            created=time.strftime("%Y-%m-%d %H:%M:%S"),
        )
        Path("traces").mkdir(exist_ok=True)
        dump(Path("traces", result["trace_id"] + ".json"), result)
        return result


@app.post("/ask")
def ask(x: Query):
    return process(x, True)


@app.post("/search")
def search(x: Query):
    return process(x, False)


def existing(p):
    if not p.is_file():
        raise HTTPException(404, "记录不存在")
    return read(p)


@app.get("/traces/{tid}")
def trace(tid: str):
    if not re.fullmatch("[a-f0-9]{32}", tid):
        raise HTTPException(404)
    return existing(Path("traces", tid + ".json"))


@app.get("/source/{version}/{cid}")
def source(version: str, cid: str):
    if (
        not re.fullmatch("[a-f0-9]{16}", version)
        or not Path("indexes", version, "chunks.db").exists()
    ):
        raise HTTPException(404)
    e = load(version)
    r = e.rows.get(cid)
    if not r:
        raise HTTPException(404)
    return [b for b in e.blocks[r["doc_id"]] if b["block_id"] in r["block_ids"]]


@app.get("/runs")
def runs():
    return [
        p.parent.name
        for p in sorted(
            Path("runs").glob("*/result.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
    ]


@app.get("/runs/{name}")
def report(name: str):
    if name not in runs():
        raise HTTPException(404)
    root = Path("runs", name)
    obj = existing(root / "result.json")
    evaluation = root / "comparison.json"
    if evaluation.exists():
        obj["comparison"] = read(evaluation)
    return obj


@app.get("/runs/{name}/{qid}")
def case(name: str, qid: str):
    if name not in runs() or not re.fullmatch("(DEV|TEST|FRESH)-[0-9]{2}", qid):
        raise HTTPException(404)
    return existing(Path("runs", name, qid + ".json"))


if Path("web/dist").exists():
    app.mount("/", StaticFiles(directory="web/dist", html=True))
