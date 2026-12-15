"""Create an anonymized review set or aggregate completed independent scores."""

import json
import random
import sys
import hashlib
from pathlib import Path

root = Path("runs/three")
providers = ["extract", "local", "deepseek"]
questions = list(map(json.loads, Path("fresh.jsonl").read_text("utf8").splitlines()))


def read(path):
    return json.loads(Path(path).read_text("utf8"))


def prepare():
    rows = []
    for n, q in enumerate(questions, 1):
        for p in providers:
            r = read(root / f"{p}-{q['qid']}.json")
            assert r["query"] == q["query"] and r["provider"] == p
            rows.append(
                dict(
                    question=q["query"],
                    expected=q["expected_points"],
                    answer=r["answer"],
                    missing=r["missing"],
                    sources={c["number"]: c["text"] for c in r["citations"]},
                    key=[p, n],
                )
            )
    random.SystemRandom().shuffle(rows)
    keys = {}
    for row in rows:
        row["id"] = hashlib.sha256(
            json.dumps(row, sort_keys=True).encode()
        ).hexdigest()[:16]
        keys[row["id"]] = row.pop("key")
    assert len(keys) == 75
    (root / "keys.json").write_text(json.dumps(keys), "utf8")
    tpl = (
        Path("blind_template.html")
        .read_text("utf8")
        .replace("240", "75")
        .replace("audit_scores.py", "review_three.py")
        .replace("human_scores", "three_scores")
    )
    Path("三方案盲评.html").write_text(
        tpl.replace(
            "__DATA__", json.dumps(rows, ensure_ascii=False).replace("<", r"\u003c")
        ),
        "utf8",
    )


def score(path):
    keys = read(root / "keys.json")
    scores = read(path)
    if keys.keys() != scores.keys() or len(scores) != 75:
        raise ValueError("需完整评完本轮 75 条")
    for p in providers:
        correct = refused = claims = supported = 0
        for k, (method, n) in keys.items():
            if method != p:
                continue
            ok, a, b = scores[k]
            if (
                type(ok) is not bool
                or type(a) is not int
                or type(b) is not int
                or not 0 <= b <= a
                or (ok and (a != b or (n <= 20 and not a)))
            ):
                raise ValueError(k)
            if n <= 20:
                correct += ok
            else:
                refused += ok
            claims += a
            supported += b
        print(
            p,
            f"完整正确 {correct}/20，正确拒答 {refused}/5，有据断言 {supported}/{claims}",
        )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        score(sys.argv[1])
    else:
        prepare()
