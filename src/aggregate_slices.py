"""Aggregate utility across replayed slices (mean, spread, bootstrap CI)."""
import json
import random
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
paths = [ROOT / "results" / "agents" / "summary.json"]
paths += sorted((ROOT / "results" / "agents_slices").glob("slice_*/summary.json"))
runs = [json.loads(p.read_text(encoding="utf-8")) for p in paths]


def bootstrap_ci95(values, seed=42, resamples=10000):
    """Percentile bootstrap CI for the mean (deterministic seed)."""
    rng = random.Random(seed)
    n = len(values)
    means = sorted(
        sum(rng.choice(values) for _ in range(n)) / n for _ in range(resamples)
    )
    low = means[int(0.025 * resamples)]
    high = means[min(resamples - 1, int(0.975 * resamples))]
    return [round(low, 2), round(high, 2)]


out = {
    "runs": [
        {"summary": str(p.relative_to(ROOT)), "offset": r.get("offset"), "limit": r.get("limit"),
         "input_sha256": r.get("input_sha256")}
        for p, r in zip(paths, runs)
    ],
    "agents": {},
    "note": (
        f"{len(runs)} slices of 2 000 flows from one 20 000-flow export; "
        "bootstrap 95% CI on the mean utility across slices (seed 42, 10000 resamples). "
        "Slices of a single export are not independent samples of other traffic."
    ),
}
for name in ("reflex", "model", "llm"):
    utils = [s["utility"] for r in runs for s in r["summaries"] if s["agent"] == name]
    out["agents"][name] = {
        "utilities": utils,
        "mean": round(sum(utils) / len(utils), 2),
        "min": min(utils),
        "max": max(utils),
        "range": round(max(utils) - min(utils), 2),
        "std_population": round(statistics.pstdev(utils), 2),
        "std_sample": round(statistics.stdev(utils), 2),
        "ci95_mean": bootstrap_ci95(utils),
    }

dest = ROOT / "results" / "agents_slices" / "slices_summary.json"
dest.write_text(json.dumps(out, indent=2), encoding="utf-8")
print("written:", dest)
print(json.dumps(out["agents"], indent=2))
