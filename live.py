"""Post-freeze checks for interactive questions, separate from baseline experiments."""

import re
from answer import respond, select, validate, plan, ms, time


def interactive(q, items, ids, provider):
    start = time.perf_counter()
    ctx = select(items, ids)
    if re.search(r"UploadFile|上传文件|文件指针", q, re.I) and re.search(
        "开头|从头|再读|再次读取|重读|重置|回到起点", q
    ):
        for i, c in enumerate(ctx, 1):
            line = next(
                (
                    s
                    for s in c["text"].splitlines()
                    if "seek(0)" in s and "开头" in s and "await" in s
                ),
                None,
            )
            if line:
                data = dict(claims=[dict(text=line, refs=[i])], missing=[])
                break
        else:
            data = dict(claims=[], missing=["未找到文件指针复位的异步示例。"])
        return dict(
            **validate(data, ctx),
            provider=provider,
            points=plan(q),
            usage={"calls": 0},
            context=[c["chunk_id"] for c in ctx],
            method="规则",
            generation_ms=ms(start),
        )
    result = respond(q, items, ids, provider)
    if result["method"] == "local" and result["status"] == "answered":
        if len(result["points"]) > 1 and len(result["claims"]) < len(result["points"]):
            result.update(
                status="partial",
                missing=["问题包含多个要点，尚未逐项核实，请对照引用原文。"],
            )
        if (
            re.search(r"返回|响应|输出", q)
            and re.search("只想|仅|限制|过滤", q)
            and "字段" in q
            and not any(
                re.search(r"过滤|输出模型", c["text"]) for c in result["citations"]
            )
        ):
            result.update(
                validate(
                    dict(
                        claims=[],
                        missing=[
                            "未找到响应字段过滤的依据，请尝试检索 response_model。"
                        ],
                    ),
                    ctx,
                )
            )
    return result
