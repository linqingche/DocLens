"""Single-request, local document search. No persistence or cloud calls."""

from io import BytesIO
import re
from zipfile import ZipFile
from fastapi import HTTPException, Request
from docx import Document
from pypdf import PdfReader
from rank_bm25 import BM25Plus
from engine import tokenize

LIMIT = 8 * 1024 * 1024


def sections(data):
    if data.startswith(b"%PDF-"):
        pdf = PdfReader(BytesIO(data))
        if pdf.is_encrypted or len(pdf.pages) > 100:
            raise ValueError()
        for n, page in enumerate(pdf.pages, 1):
            yield f"第 {n} 页", page.extract_text() or ""
    else:
        with ZipFile(BytesIO(data)) as z:
            if (
                len(z.filelist) > 2000
                or sum(i.file_size for i in z.filelist) > LIMIT * 4
            ):
                raise ValueError()
        doc = Document(BytesIO(data))
        for n, p in enumerate(doc.paragraphs, 1):
            yield f"第 {n} 段", p.text
        for i, table in enumerate(doc.tables, 1):
            for j, row in enumerate(table.rows, 1):
                yield f"表 {i} 第 {j} 行", " | ".join(c.text for c in row.cells)


def lookup(data, question):
    chunks = []
    try:
        for label, text in sections(data):
            text = re.sub(r"\s+", " ", text).strip()
            for start in range(0, len(text), 400):
                chunks.append((label, text[start : start + 480]))
                if len(chunks) > 1500:
                    raise ValueError()
    except Exception:
        raise HTTPException(
            422, "请使用未加密的 PDF（最多 100 页）或 DOCX，过长文档请分段上传。"
        )
    if not chunks:
        raise HTTPException(422, "未提取到文字，扫描件请先做 OCR。")
    terms = (
        set(tokenize(question))
        - set("的了是在和有吗我与及")
        - {"什么", "怎么", "如何", "是否", "哪个", "多少"}
    )
    docs = [tokenize(t) for _, t in chunks]
    matches = [i for i, tokens in enumerate(docs) if terms.intersection(tokens)]
    if not matches:
        return {"hits": []}
    scores = BM25Plus(docs).get_scores(sorted(terms))
    return {
        "hits": [
            dict(location=chunks[i][0], text=chunks[i][1])
            for i in sorted(matches, key=lambda i: -scores[i])[:3]
        ]
    }


async def file_search(request: Request):
    # Keep questions out of access logs and reject cross-origin simple POSTs.
    from urllib.parse import unquote
    from starlette.concurrency import run_in_threadpool

    question = unquote(request.headers.get("x-question", "")).strip()
    if not 1 <= len(question) <= 300:
        raise HTTPException(422, "请输入 1 至 300 字的问题。")
    data = bytearray()
    async for part in request.stream():
        if len(data) + len(part) > LIMIT:
            raise HTTPException(413, "文件不能超过 8 MiB。")
        data.extend(part)
    return await run_in_threadpool(lookup, bytes(data), question)
