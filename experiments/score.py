"""Recompute the presentation tables with Python's standard library only."""

import csv
from collections import defaultdict
from pathlib import Path


def summarize(path):
    groups = defaultdict(dict)
    with path.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            bucket = groups[r["dataset"], r["condition"]]
            case = r["case"]
            if case in bucket or {r["gold"], r["review"]} - {"0", "1"}:
                raise ValueError(f"Invalid or duplicate case {case}")
            bucket[case] = r
    baseline = {}
    for (dataset, condition), cases in sorted(groups.items()):
        labels = {k: v["gold"] for k, v in cases.items()}
        if labels != baseline.setdefault(dataset, labels):
            raise ValueError(f"Inconsistent sample or labels: {dataset}, {condition}")
        rows = list(cases.values())
        fp = sum(r["gold"] == "0" and r["review"] == "1" for r in rows)
        fn = sum(r["gold"] == "1" and r["review"] == "0" for r in rows)
        desc = [r for r in rows if r["cos_correct"]]
        # Against the three distractors, ties are misses.
        hits = sum(float(r["cos_correct"]) > float(r["cos_best_other"]) for r in desc)
        yield (
            dataset,
            condition,
            len(rows),
            len(rows) - fp - fn,
            fp,
            fn,
            hits,
            len(desc),
        )


if __name__ == "__main__":
    print("Dataset  Model   Accuracy       FP  FN  Explanation")
    for ds, condition, n, correct, fp, fn, hits, m in summarize(
        Path(__file__).with_name("results.csv")
    ):
        rate = f"{hits}/{m} ({hits / m:.1%})" if m else "—"
        print(
            f"{ds:8} {condition:5} {correct:3}/{n:<3} {correct / n:5.1%} {fp:3} {fn:3}  {rate}"
        )
