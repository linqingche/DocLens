from pathlib import Path
from bs4 import BeautifulSoup
import re, json, hashlib, ast, collections


def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()[:16]


def dump(path, x):
    Path(path).write_text(json.dumps(x, ensure_ascii=False, indent=1), encoding="utf8")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def parse(meta):
    data = Path("raw", meta["sha256"] + ".html").read_bytes()
    assert hashlib.sha256(data).hexdigest() == meta["sha256"]
    root = BeautifulSoup(data.decode(), "html.parser").article
    for el in root.select(".headerlink,script,style,nav,footer,.md-source-file"):
        el.decompose()
    for el in root.select("details"):
        if el.summary and re.search(
            "编程智能体|翻译|其他版本|其它版本|Other versions|其他变体",
            el.summary.get_text(),
            re.I,
        ):
            el.decompose()
    for tabs in root.select(".tabbed-set"):
        for i, b in enumerate(tabs.select(":scope > .tabbed-content > .tabbed-block")):
            label = tabs.select_one(".tabbed-labels label")
            if i or (label and "non-annotated" in label.text.lower()):
                b.decompose()
            elif label:
                b["data-version"] = label.text
    heads = []
    blocks = []
    counts = collections.Counter()
    for el in root.select("h1,h2,h3,h4,h5,h6,p,li,pre,table,dt,dd,blockquote"):
        if el.find_parent(["table", "pre"]):
            continue
        if el.name in ["li", "dd", "blockquote"] and el.find(["p", "pre"]):
            continue
        code = el.name == "pre"
        if code:
            t = el.get_text().strip()
        elif el.name == "table":
            t = "\n".join(
                " | ".join(c.get_text(" ", strip=True) for c in row.select("th,td"))
                for row in el.select("tr")
            )
        else:
            t = " ".join(
                "".join(
                    s
                    for s in el.strings
                    if s.find_parent(["p", "li", "dd", "blockquote"]) == el
                    or el.name.startswith("h")
                    or el.name == "dt"
                ).split()
            )
        if not t or t in (
            "Tip",
            "提示",
            "警告",
            "注意",
            "Warning",
            "Info",
            "信息",
            "注解",
        ):
            continue
        if el.name.startswith("h"):
            level = int(el.name[1])
            heads = [h for h in heads if h[0] < level] + [(level, t, el.get("id", ""))]
            continue
        if not heads:
            continue
        anchor = heads[-1][2]
        key = meta["doc_id"] + ":" + anchor + ":" + digest(t)[:10]
        counts[key] += 1
        tab = el.find_parent(attrs={"data-version": True})
        blocks.append(
            dict(
                block_id=key + ":" + str(counts[key]),
                heading_path=" › ".join(h[1] for h in heads),
                anchor=anchor,
                text=t,
                kind="code"
                if code
                else "table"
                if el.name == "table"
                else "note"
                if el.find_parent(class_="admonition")
                else "text",
                version=(tab["data-version"] if tab else "官方默认示例")
                if code
                else None,
            )
        )
    return blocks


def prepare():
    docs = []
    allblocks = {}
    for f in sorted(Path("raw").glob("*.json")):
        m = read(f)
        b = parse(m)
        if not b:
            print("empty", f)
            continue
        docs.append(m)
        allblocks[m["doc_id"]] = b
    snapshot = digest(str([(m["doc_id"], m["sha256"]) for m in docs]))
    for m in docs:
        m["snapshot_id"] = snapshot
    dump("manifest.json", docs)
    dump("blocks.json", allblocks)
    print(snapshot, len(docs), sum(map(len, allblocks.values())))


def split(b, limit, size):
    t = b["text"]
    if size(t) <= limit:
        yield t
        return
    if b["kind"] == "code":
        try:
            ends = [n.end_lineno for n in ast.parse(t).body]
            lines = t.splitlines(True)
            parts = [
                "".join(lines[a:z]) for a, z in zip([0] + ends, ends + [len(lines)])
            ]
        except SyntaxError:
            parts = t.splitlines(True)
    else:
        parts = re.split("(?<=[。！？；，])", t)
    buf = ""
    for p in parts:
        if buf and size(buf + p) > limit:
            yield buf
            buf = ""
        buf += p
    if buf:
        yield buf


def chunk(meta, blocks, size, limit):
    import itertools

    for (heading, anchor), section in itertools.groupby(
        blocks, key=lambda b: (b["heading_path"], b["anchor"])
    ):
        buf = []

        def emit():
            txt = "\n".join(x for b, x in buf)
            ids = list(dict.fromkeys(b["block_id"] for b, x in buf))
            return dict(
                **meta,
                anchor=anchor,
                heading_path=heading,
                block_ids=ids,
                versions=list(set(b["version"] for b, x in buf if b["version"])),
                text=txt,
                chunk_id=digest(str(ids) + txt),
                tokens=size(heading + "\n" + txt),
            )

        cap = limit - size(heading) - 3
        for b in section:
            for x in split(b, cap, size):
                if not x.strip():
                    continue
                if buf and size("\n".join([s for _, s in buf] + [x])) > cap:
                    yield emit()
                    prev = buf[-1]
                    buf = []
                    if size(prev[1]) <= 40 and size(prev[1] + x) < cap:
                        buf = [prev]
                buf.append((b, x))
        if buf:
            yield emit()


if __name__ == "__main__":
    prepare()
