from grounded import extract, search
from engine import Engine, torch, device, build
from corpus import dump, Path, digest
from answer import respond, REMOTE, LOCAL, PROMPT
import json, time, random, statistics, hashlib
import numpy as np


def samples(split):
    return [
        json.loads(l)
        for l in Path(split + ".jsonl").read_text(encoding="utf8").splitlines()
    ]


def evidence(item, groups):
    return [
        g["point"]
        for g in groups
        if any(
            s["block_id"] in item["block_ids"] and s["quote"] in item["text"]
            for s in g["accepted_spans"]
        )
    ]


def score(ids, hits, n):
    ranks = [i for i, c in enumerate(ids, 1) if hits[c]]
    groups = sorted({g for c in ids[:5] for g in hits[c]})
    return dict(
        hit=bool(groups),
        groups=groups,
        recall=len(groups) / n if n else None,
        mrr=1 / ranks[0] if ranks and ranks[0] <= 10 else 0,
        full=len(groups) == n if n else None,
    )


def latency(xs):
    return (
        {
            k: round(float(np.percentile(xs, p)), 2)
            for k, p in [("p50", 50), ("p95", 95)]
        }
        if xs
        else {}
    )


def summary(rows, mode):
    ok = [r for r in rows if r["answerable"]]
    scores = [r["metrics"][mode] for r in ok]
    avg = lambda k: round(statistics.mean(s[k] for s in scores), 4)
    out = dict(
        count=len(ok),
        hits=sum(s["hit"] for s in scores),
        hit=avg("hit"),
        recall=avg("recall"),
        mrr=avg("mrr"),
        multi=sum(r["metrics"][mode]["full"] for r in ok if r["type"] == "multi"),
        retrieval=latency([r["timing"]["C" if mode == "D" else mode] for r in rows]),
        by_type={
            kind: round(
                statistics.mean(
                    r["metrics"][mode]["recall"] for r in ok if r["type"] == kind
                ),
                4,
            )
            for kind in ["term", "semantic", "multi"]
        },
    )
    if mode == "D":
        out["rerank"] = latency([r["timing"]["rerank"] for r in rows])
    pairs = [(r, r["outputs"][mode]) for r in rows if mode in r["outputs"]]
    if pairs:
        out.update(
            calls=sum(o["usage"]["calls"] for r, o in pairs),
            tokens=sum(
                o["usage"].get("prompt_tokens", 0)
                + o["usage"].get("completion_tokens", 0)
                for r, o in pairs
            ),
            timeouts=sum(o["status"] == "timeout" for r, o in pairs),
            errors=sum(o["status"] == "error" for r, o in pairs),
            refused_ood=sum(
                o["status"] == "refused" and not r["answerable"] for r, o in pairs
            ),
            false_refusal=sum(
                o["status"] == "refused" and r["answerable"] for r, o in pairs
            ),
            e2e=latency([o["e2e"] for r, o in pairs]),
        )
    return out


def run(e, split, generate="", provider="local", depth=20, tag="", strict=True):
    qs = samples(split)
    assert all(q["snapshot_id"] == e.docs[0]["snapshot_id"] for q in qs)
    name = (
        split
        + "-"
        + ("extract-" if provider == "extract" else "")
        + time.strftime("%Y%m%d-%H%M%S")
        + tag
    )
    root = Path("runs", name)
    root.mkdir(parents=True)
    config = dict(
        index=e.version,
        split=split,
        depth=depth,
        generate=generate,
        provider=provider,
        strict=strict,
        model="BAAI/bge-reranker-base"
        if provider == "extract"
        else REMOTE
        if provider == "deepseek"
        else LOCAL,
        device=torch.cuda.get_device_name() if device == "cuda" else "cpu",
        prompt=None if provider == "extract" else PROMPT,
        files={
            p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
            for p in [
                "engine.py",
                "answer.py",
                "grounded.py",
                "evaluate.py",
                split + ".jsonl",
            ]
        },
    )
    dump(root / "config.json", config)
    warm = e.search("如何声明路径参数？")
    if generate and provider == "extract":
        extract(warm["query"], warm["items"], warm["order"]["D"])
    if generate and provider == "local":
        response = respond(warm["query"], warm["items"], warm["top"], provider)
        print("warmup", response["answer"], response["missing"])
        if response["status"] == "error" and "raw" not in response:
            raise RuntimeError(response)
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    rows = []
    blind = []
    keys = {}
    for x in qs:
        f = root / (x["qid"] + ".json")
        r = (
            search(e, x["query"], depth=depth)
            if provider == "extract"
            else e.search(x["query"], depth=depth)
        )
        hits = {c: evidence(row, x["evidence_groups"]) for c, row in r["items"].items()}
        metrics = {
            k: score(ids, hits, len(x["evidence_groups"]))
            for k, ids in r["order"].items()
        }
        outputs = {}
        for k in generate:
            o = (
                extract(x["query"], r["items"], r["order"][k])
                if provider == "extract"
                else respond(x["query"], r["items"], r["order"][k], provider, strict)
            )
            o["e2e"] = round(o["generation_ms"] + r["timing"][k], 2)
            o["covered"] = sorted({g for c in o["context"] for g in hits[c]})
            outputs[k] = o
            code = digest(name + x["qid"] + k)
            keys[code] = [x["qid"], k]
            blind.append(
                dict(
                    id=code,
                    question=x["query"],
                    expected=x["expected_points"],
                    answer=o["answer"],
                    missing=o["missing"],
                    sources={str(c["number"]): c["text"] for c in o["citations"]},
                    correct=None,
                    supported=None,
                    assertions=None,
                )
            )
        row = dict(
            **x,
            retrieval_query=r.get("retrieval_query", x["query"]),
            metrics=metrics,
            timing=r["timing"],
            outputs=outputs,
            hits=hits,
            order=r["order"],
        )
        dump(f, dict(**row, items=r["items"]))
        rows.append(row)
        if len(rows) % 10 == 0:
            print(name, len(rows), flush=True)
    random.Random(77).shuffle(blind)
    dump(root / "blind.json", blind)
    dump(root / "keys.json", keys)
    stats = {k: summary(rows, k) for k in "ABCD"}
    result = dict(
        name=name,
        config=config,
        stats=stats,
        peak_mb=round(torch.cuda.max_memory_allocated() / 2**20)
        if device == "cuda"
        else 0,
        rows=rows,
    )
    dump(root / "result.json", result)
    print(
        [
            (k, s["hits"], s["recall"], s["multi"], s.get("errors"))
            for k, s in stats.items()
        ]
    )


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("split", choices=["dev", "test", "fresh", "tune"])
    p.add_argument("--generate", default="", choices=["", "D", "CD", "BD", "ABCD"])
    p.add_argument("--no-policy", action="store_true")
    p.add_argument(
        "--provider", choices=["local", "deepseek", "extract"], default="local"
    )
    a = p.parse_args()
    if a.split == "tune":
        e = Engine(build(340, False))
        run(e, "dev", tag="-base")
        run(e, "dev", depth=10, tag="-10")
        run(Engine(build(280, False)), "dev", tag="-280")
    else:
        run(Engine(), a.split, a.generate, a.provider, strict=not a.no_policy)
