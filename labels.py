from corpus import read, Path, json

d = read("blocks.json")
manifest = {x["doc_id"]: x for x in read("manifest.json")}
src = read("questions.json")


def resolve(ref):
    k, i = ref.split(":")
    b = d[k][int(i)]
    t = b["text"]
    m = manifest[k]
    return dict(
        doc_id=k,
        block_id=b["block_id"],
        start=0,
        end=len(t),
        quote=t,
        url=m["url"] + "#" + b["anchor"],
        heading=b["heading_path"],
    )


def bind(x, refs):
    groups = []
    for i, r in enumerate(refs.split()):
        spans = list(map(resolve, r.split("/")))
        groups.append(dict(point=i + 1, accepted_spans=spans))
    assert len(groups) == (len(x["expected_points"]) if x["answerable"] else 0)
    x.update(
        evidence_groups=groups,
        snapshot_id=next(iter(manifest.values()))["snapshot_id"],
        label_status="verified"
        if x["qid"] in ["DEV-%02d" % j for j in range(1, 13)]
        else "mapped",
    )
    return x


dev = [
    bind(json.loads(l), r)
    for l, r in zip(
        Path("DocLens_dev_seed.jsonl").read_text(encoding="utf-8-sig").splitlines(),
        src["seed"],
        strict=True,
    )
]


def make(split, rows, types):
    for line, kind in zip(src[split], types, strict=True):
        ok = kind != "unanswerable"
        if ok:
            refs, q, *points = line.split("|")
        else:
            refs, q, points = (
                "",
                line,
                ["需要该组织的配置、业务记录或监控数据，教程无法给出具体值。"],
            )
        qid = f"{split.upper()}-{len(rows) + 1:02}"
        rows.append(
            bind(
                dict(
                    qid=qid,
                    split=split,
                    query=q,
                    type=kind,
                    group_id=refs.split()[0] if ok else qid,
                    answerable=ok,
                    expected_points=points,
                ),
                refs,
            )
        )
    Path(split + ".jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf8"
    )
    return {
        s["doc_id"]
        for x in rows
        for g in x["evidence_groups"]
        for s in g["accepted_spans"]
    }


a = make(
    "dev", dev, ["term"] * 8 + ["semantic"] * 8 + ["multi"] * 6 + ["unanswerable"] * 6
)
b = make(
    "test",
    [],
    ["term"] * 24 + ["semantic"] * 24 + ["multi"] * 16 + ["unanswerable"] * 16,
)
assert not a & b
