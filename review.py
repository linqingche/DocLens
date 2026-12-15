"""Blind review CLI. Run python review.py runs/<name>."""

from corpus import Path, dump, read
import sys


def summarize(root, rows, output="grades.json"):
    keys = read(root / "keys.json")
    results = read(root / "result.json")
    by_id = {r["qid"]: r for r in results["rows"]}
    grades = {}
    for row in rows:
        q, k = keys[row["id"]]
        if (
            type(row["correct"]) != bool
            or not 0 <= row["supported"] <= row["assertions"]
        ):
            raise ValueError(row["id"])
        status = by_id[q]["outputs"][k]["status"]
        if (
            status in ("timeout", "error")
            or (not by_id[q]["answerable"] and status != "refused")
            or (
                by_id[q]["answerable"]
                and (
                    status == "refused"
                    or not row["assertions"]
                    or row["supported"] < row["assertions"]
                )
            )
        ):
            row["correct"] = False
        grades.setdefault(k, {})[q] = row
    summary = {}
    for k, g in grades.items():

        def total(key):
            return sum(r[key] for r in g.values())

        correct = lambda ans: sum(
            row["correct"] for q, row in g.items() if by_id[q]["answerable"] == ans
        )
        summary[k] = dict(
            correct=correct(True),
            accuracy=correct(True) / results["stats"][k]["count"],
            correct_refusals=correct(False),
            assertions=total("assertions"),
            supported=total("supported"),
            no_claims=sum(not r["assertions"] for r in g.values()),
            support_rate=total("supported") / total("assertions")
            if total("assertions")
            else None,
        )
    if len(grades) == 2:
        a, b = sorted(grades)
        for group in ["all", "multi"]:
            changes = {
                q: int(grades[b][q]["correct"]) - int(grades[a][q]["correct"])
                for q in grades[a]
                if group == "all" or by_id[q]["type"] == group
            }
            summary[group] = {
                label: [q for q in changes if changes[q] == v]
                for label, v in [("gain", 1), ("loss", -1), ("tie", 0)]
            }
    dump(root / output, summary)
    return summary


if __name__ == "__main__":
    root = Path(sys.argv[1])
    save = root / "reviewed.json"
    rows = read(save if save.exists() else root / "blind.json")
    for i, row in enumerate(rows):
        if row["correct"] is not None:
            continue
        print(
            i + 1,
            row["question"],
            row["expected"],
            row["answer"],
            row["missing"],
            sep="\n",
        )
        for n, t in row["sources"].items():
            print(f"[{n}]", t)
        while True:
            try:
                ok, a, s = map(
                    int,
                    input("完整正确(1/0) 事实断言数 有据断言数，空格分隔 > ").split(),
                )
                if ok in (0, 1) and 0 <= s <= a:
                    break
            except ValueError:
                pass
        row.update(correct=bool(ok), assertions=a, supported=s)
        dump(save, rows)
    print(summarize(root, rows))

