"""Replay development responses without new inference after changing citation parsing."""

import sys, json, hashlib
from corpus import read, dump, Path
from answer import validate
from evaluate import summary

root = Path(sys.argv[1])
r = read(root / "result.json")
assert r["config"]["split"] == "dev"
dest = root.with_name(root.name + "-replay")
dest.mkdir(exist_ok=True)
r["name"] = dest.name
r["config"]["replayed_from"] = root.name
r["config"]["validator"] = hashlib.sha256(Path("answer.py").read_bytes()).hexdigest()
keys = read(root / "keys.json")
blind = read(root / "blind.json")
for x in r["rows"]:
    case = read(root / (x["qid"] + ".json"))
    for k, o in x["outputs"].items():
        if "raw" in o:
            raw = o["raw"]
            try:
                o.update(
                    validate(
                        json.loads(raw[raw.index("{") : raw.rindex("}") + 1]),
                        [case["items"][c] for c in o["context"]],
                    )
                )
            except (ValueError, TypeError, AttributeError):
                pass
        b = next(t for t in blind if keys[t["id"]] == [x["qid"], k])
        b.update(
            answer=o["answer"],
            missing=o["missing"],
            sources={str(c["number"]): c["text"] for c in o["citations"]},
        )
    case.update(x)
    dump(dest / (x["qid"] + ".json"), case)
r["stats"] = {k: summary(r["rows"], k) for k in "ABCD"}
for k, v in [("config", r["config"]), ("keys", keys), ("blind", blind), ("result", r)]:
    dump(dest / (k + ".json"), v)
