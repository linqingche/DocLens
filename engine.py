import re, time, sqlite3, functools, uuid
from pathlib import Path
from corpus import digest, read, dump, chunk, json
import numpy as np
import torch, jieba
from transformers import AutoTokenizer, AutoModel, AutoModelForSequenceClassification
from rank_bm25 import BM25Okapi

device = "cuda" if torch.cuda.is_available() else "cpu"
torch.set_num_threads(4)
EMB = "models/bge-small-zh-v1.5"
RER = "models/bge-reranker-base"
prefix = "为这个句子生成表示以用于检索相关文章："


def tokenize(s):
    s = s.lower()
    return [t for t in jieba.lcut(s) if re.search("[a-z0-9一-龥]", t)] + re.findall(
        r"http\s*\d{3}|\b[a-z]\w*_\w*", s, re.ASCII
    )


def content(row):
    return row["heading_path"] + "\n" + row["text"]


def ms(t):
    return round((time.perf_counter() - t) * 1000, 2)


@functools.cache
def tokenizer(path):
    return AutoTokenizer.from_pretrained(path, local_files_only=True)


@functools.cache
def model(path):
    cls = AutoModel if path == EMB else AutoModelForSequenceClassification
    net = cls.from_pretrained(path, local_files_only=True, use_safetensors=True).eval()
    if device == "cuda":
        net.half()
    return net.to(device)


@torch.inference_mode()
def predict(docs, q=None):
    path = RER if q else EMB
    tok = tokenizer(path)
    net = model(path)
    values = []
    batch = 4 if q else 16
    for i in range(0, len(docs), batch):
        seq = docs[i : i + batch]
        inp = (
            tok(
                [q] * len(seq),
                seq,
                padding=True,
                max_length=512,
                truncation=True,
                return_tensors="pt",
            )
            if q
            else tok(
                seq, padding=True, max_length=512, truncation=True, return_tensors="pt"
            )
        )
        out = net(**inp.to(device))
        values.append(
            (
                out.logits.flatten().float()
                if q
                else torch.nn.functional.normalize(out.last_hidden_state[:, 0].float())
            )
            .cpu()
            .numpy()
        )
    return np.concatenate(values)


def build(limit=340, activate=True):
    docs = read("manifest.json")
    blocks = read("blocks.json")

    @functools.lru_cache(16384)
    def size(t):
        return len(tokenizer(EMB).encode(t, add_special_tokens=False, verbose=False))

    rows = []
    qa = {}
    for m in docs:
        b = blocks[m["doc_id"]]
        part = list(chunk(m, b, size, limit))
        rows += part
        qa[m["doc_id"]] = dict(
            blocks=len(b),
            chunks=len(part),
            missing=sum(not x["heading_path"] for x in b),
            duplicates=len(b) - len(set(x["text"] for x in b)),
            oversize=sum(x["tokens"] > limit for x in part),
            external=[x["block_id"] for x in b if "{*" in x["text"]],
        )
    version = digest(
        docs[0]["snapshot_id"] + str(limit) + str([r["chunk_id"] for r in rows])
    )
    base = Path("indexes")
    base.mkdir(exist_ok=True)
    dest = base / version
    temp = base / uuid.uuid4().hex
    temp.mkdir()
    import hashlib

    fingerprint = hashlib.file_digest(
        open(EMB + "/model.safetensors", "rb"), "sha256"
    ).hexdigest()
    cache = base / fingerprint
    cache.mkdir(exist_ok=True)
    paths = [cache / (digest(content(r)) + ".npy") for r in rows]
    todo = [i for i, p in enumerate(paths) if not p.exists()]
    if todo:
        for i, v in zip(todo, predict([content(rows[i]) for i in todo])):
            np.save(paths[i], v)
    np.save(temp / "vectors.npy", np.stack([np.load(p) for p in paths]))
    db = sqlite3.connect(temp / "chunks.db")
    db.execute(
        "create table chunks(idx integer primary key,chunk_id text unique,doc_id text,snapshot_id text,body text,terms text)"
    )
    db.executemany(
        "insert into chunks values(?,?,?,?,?,?)",
        [
            (
                i,
                r["chunk_id"],
                r["doc_id"],
                r["snapshot_id"],
                json.dumps(r, ensure_ascii=False),
                json.dumps(tokenize(content(r)), ensure_ascii=False),
            )
            for i, r in enumerate(rows)
        ],
    )
    db.commit()
    db.close()
    dump(temp / "qa.json", qa)
    dump(temp / "manifest.json", docs)
    dump(temp / "blocks.json", blocks)
    print(
        version,
        len(rows),
        "new vectors",
        len(todo),
        "oversize",
        sum(v["oversize"] for v in qa.values()),
    )
    if not dest.exists():
        temp.rename(dest)
    else:
        for p in temp.iterdir():
            p.unlink()
        temp.rmdir()
    if activate:
        dump(base / "next.json", version)
        (base / "next.json").replace(base / "active.json")
    return version


def rank(scores, k):
    return sorted(scores, key=lambda cid: (-scores[cid], cid))[:k]


def fuse(*lists):
    scores = {}
    for items in lists:
        for i, c in enumerate(items, 1):
            scores[c] = scores.get(c, 0) + 1 / (60 + i)
    return scores


class Engine:
    def __init__(self, version=None):
        self.version = version or read("indexes/active.json")
        p = Path("indexes", self.version)
        db = sqlite3.connect(p / "chunks.db")
        self.rows = {}
        terms = []
        for i, c, b, t in db.execute(
            "select idx,chunk_id,body,terms from chunks order by idx"
        ):
            assert i == len(terms)
            self.rows[c] = json.loads(b)
            terms.append(json.loads(t))
        db.close()
        self.docs = read(p / "manifest.json")
        self.blocks = read(p / "blocks.json")
        self.bm = BM25Okapi(terms)
        self.matrix = np.load(p / "vectors.npy")
        assert len(self.rows) == len(self.matrix) and np.allclose(
            np.linalg.norm(self.matrix, axis=1), 1, atol=0.001
        )

    def search(self, q, mode="D", depth=20):
        t = time.perf_counter()
        timing = {}
        scores = {}
        order = {}
        if mode != "B":
            scores["A"] = dict(
                zip(self.rows, map(float, self.bm.get_scores(tokenize(q))))
            )
            order["A"] = rank(scores["A"], 30)
            timing["A"] = ms(t)
        if mode != "A":
            start = time.perf_counter()
            scores["B"] = dict(
                zip(self.rows, map(float, self.matrix @ predict([prefix + q])[0]))
            )
            order["B"] = rank(scores["B"], 30)
            timing["B"] = ms(start)
        if mode in "CD":
            scores["C"] = fuse(order["A"], order["B"])
            order["C"] = rank(scores["C"], 20)
            timing["C"] = ms(t)
        if mode == "D":
            start = time.perf_counter()
            ids = order["C"][:depth]
            scores["D"] = dict(
                zip(ids, map(float, predict([content(self.rows[c]) for c in ids], q)))
            )
            order["D"] = rank(scores["D"], depth)
            timing["rerank"] = ms(start)
            timing["D"] = ms(t)
        info = {
            c: dict(
                **self.rows[c],
                ranks={k: l.index(c) + 1 for k, l in order.items() if c in l},
                scores={k: round(v[c], 6) for k, v in scores.items() if c in order[k]},
            )
            for c in sorted(set().union(*order.values()))
        }
        return dict(
            query=q,
            mode=mode,
            index=self.version,
            order=order,
            items=info,
            timing=timing,
            top=order[mode][:5],
        )


if __name__ == "__main__":
    build(280)
