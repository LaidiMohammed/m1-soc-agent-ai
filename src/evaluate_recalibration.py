"""Before/after recalibration of the model-based agent on the same 10 slices.

Old thresholds (defaults): block >=8/20 suspicious on >=5 ports, escalate >=12 ports,
monitor >=4 recent suspicious. They over-block legitimate high-traffic sources
(1 778 false blocks on slice 0), so the recalibrated variant raises every threshold:
block >=14/20 on >=10 ports, escalate >=20 ports, monitor >=8 recent suspicious.
State tracking (per-source counters, last-20 window) is identical, so the LLM
agent's summarized context is unaffected. Labels are used only to score.

Usage:
    python src/evaluate_recalibration.py --csv data/unsw/unsw_nb15_slice_20k.csv
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from agents import ModelBasedAgent
from evaluate import run_agent, summarize
from unsw_replay import load_flows

OLD_PARAMS = {"block_recent": 8, "block_ports": 5, "escalate_ports": 12, "monitor_recent": 4}
NEW_PARAMS = {"block_recent": 14, "block_ports": 10, "escalate_ports": 20, "monitor_recent": 8}


def brief(summary):
    return {
        "utility": summary["utility"],
        "normals_blocked": summary["normals_blocked"],
        "attacks_ignored": summary["attacks_ignored"],
        "attacks_blocked": summary["attacks_blocked"],
        "action_counts": summary["action_counts"],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--slices", type=int, default=10)
    ap.add_argument("--limit", type=int, default=2000)
    args = ap.parse_args()

    rows = []
    for k in range(args.slices):
        offset = k * args.limit
        df = load_flows(args.csv, args.limit, offset)
        before_agent = ModelBasedAgent(**OLD_PARAMS)
        before = brief(summarize(run_agent(before_agent, df, "model"), before_agent, "model"))
        after_agent = ModelBasedAgent(**NEW_PARAMS)
        after = brief(summarize(run_agent(after_agent, df, "model"), after_agent, "model"))
        rows.append({"offset": offset, "before": before, "after": after})
        print(f"offset={offset} avant utilite={before['utility']} "
              f"normaux_bloques={before['normals_blocked']} | apres utilite={after['utility']} "
              f"normaux_bloques={after['normals_blocked']} attaques_ignorees={after['attacks_ignored']}")

    def mean_of(key, which):
        vals = [r[which][key] for r in rows]
        return round(sum(vals) / len(vals), 2)

    out = {
        "params_before": OLD_PARAMS,
        "params_after": NEW_PARAMS,
        "slices": rows,
        "mean_utility_before": mean_of("utility", "before"),
        "mean_utility_after": mean_of("utility", "after"),
        "mean_normals_blocked_before": mean_of("normals_blocked", "before"),
        "mean_normals_blocked_after": mean_of("normals_blocked", "after"),
        "mean_attacks_ignored_before": mean_of("attacks_ignored", "before"),
        "mean_attacks_ignored_after": mean_of("attacks_ignored", "after"),
    }
    dest = Path("results") / "model_recalibration.json"
    dest.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("written:", dest)
    print(json.dumps({k: v for k, v in out.items() if k != "slices"}, indent=2))


if __name__ == "__main__":
    main()
