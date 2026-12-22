"""Aggregate utility across the three replayed slices (small sample, no CI)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
paths = [ROOT / "results" / "agents" / "summary.json"]
paths += sorted((ROOT / "results" / "agents_slices").glob("slice_*/summary.json"))
runs = [json.loads(p.read_text(encoding="utf-8")) for p in paths]

out = {
    "runs": [
        {"summary": str(p.relative_to(ROOT)), "offset": r.get("offset"), "limit": r.get("limit"),
         "input_sha256": r.get("input_sha256")}
        for p, r in zip(paths, runs)
    ],
    "agents": {},
    "note": "Small sample: 3 slices of 2 000 flows from one 20 000-flow export; no confidence interval.",
}
for name in ("reflex", "model", "llm"):
    utils = [s["utility"] for r in runs for s in r["summaries"] if s["agent"] == name]
    out["agents"][name] = {
        "utilities": utils,
        "mean": round(sum(utils) / len(utils), 2),
        "min": min(utils),
        "max": max(utils),
        "range": round(max(utils) - min(utils), 2),
    }

dest = ROOT / "results" / "agents_slices" / "slices_summary.json"
dest.write_text(json.dumps(out, indent=2), encoding="utf-8")
print("written:", dest)
print(json.dumps(out["agents"], indent=2))
