"""Run the three SOC agents on the same UNSW-NB15 sequence and score them.

Labels are used here only for evaluation, never for decisions.

Usage:
    python src/evaluate.py --csv data/unsw/unsw_nb15_slice_20k.csv --limit 2000
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from agents import COST, LLMAgent, ModelBasedAgent, ReflexAgent, flow_cost
from unsw_replay import load_flows


class TrivialAgent:
    """Deterministic baseline returning one constant action for every flow."""

    def __init__(self, action: str, name: str):
        self.action = action
        self.name = name

    def decide(self, flow):
        return self.action, f"trivial baseline: always {self.action}"


def run_agent(agent, df: pd.DataFrame, kind: str) -> pd.DataFrame:
    rows = []
    for idx, flow in df.iterrows():
        if kind == "llm":
            action, reason, latency, cached = agent.decide(flow)
        else:
            action, reason = agent.decide(flow)
            latency, cached = None, False
        label = int(flow["Label"])
        rows.append({
            "idx": int(idx),
            "Stime": int(flow["Stime"]),
            "srcip": flow["srcip"],
            "sport": int(flow["sport"]),
            "dstip": flow["dstip"],
            "dsport": int(flow["dsport"]),
            "proto": flow["proto"],
            "service": flow["service"],
            "state": flow["state"],
            "dur": float(flow["dur"]),
            "sbytes": int(flow["sbytes"]),
            "dbytes": int(flow["dbytes"]),
            "Spkts": int(flow["Spkts"]),
            "Dpkts": int(flow["Dpkts"]),
            "attack_cat": str(flow.get("attack_cat", "")).strip(),
            "Label": label,
            "action": action,
            "cost": flow_cost(action, label),
            "reason": reason,
            "llm_latency_ms": latency,
            "llm_cached": cached,
        })
    return pd.DataFrame(rows)


def summarize(log: pd.DataFrame, agent, kind: str) -> dict:
    total_cost = float(log["cost"].sum())
    attacks = log[log["Label"] == 1]
    normals = log[log["Label"] == 0]
    summary = {
        "agent": agent.name,
        "flows": int(len(log)),
        "attack_flows": int(len(attacks)),
        "normal_flows": int(len(normals)),
        "total_cost": round(total_cost, 2),
        "utility": round(-total_cost, 2),
        "mean_cost": round(total_cost / max(len(log), 1), 4),
        "action_counts": {a: int((log["action"] == a).sum()) for a in COST},
        "confusion": {
            a: {
                "attack": int(((log["action"] == a) & (log["Label"] == 1)).sum()),
                "normal": int(((log["action"] == a) & (log["Label"] == 0)).sum()),
            }
            for a in COST
        },
        "attacks_ignored": int(((log["action"] == "ignore") & (log["Label"] == 1)).sum()),
        "normals_blocked": int(((log["action"] == "block_src") & (log["Label"] == 0)).sum()),
        "normals_isolated": int(((log["action"] == "isolate_host") & (log["Label"] == 0)).sum()),
        "attacks_blocked": int(((log["action"] == "block_src") & (log["Label"] == 1)).sum()),
    }
    if kind == "llm":
        lat = [v for v in agent.latencies]
        summary["llm"] = {
            "model": agent.model,
            "calls": agent.calls,
            "cached": agent.cached,
            "invalid": agent.invalid,
            "invalid_rate": round(agent.invalid / max(agent.calls, 1), 4),
            "latency_ms_total": round(sum(lat), 1),
            "latency_ms_mean": round(sum(lat) / max(len(lat), 1), 1),
            "latency_ms_max": round(max(lat), 1) if lat else 0.0,
            "max_calls": agent.max_calls,
            "cooldown_flows": agent.cooldown,
        }
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True, help="UNSW-NB15 CSV with official column names")
    ap.add_argument("--limit", type=int, default=2000, help="number of flows to replay")
    ap.add_argument("--offset", type=int, default=0, help="start row after chronological sort (slice)")
    ap.add_argument("--agents", default="reflex,model,llm",
                    help="comma-separated: always_monitor,always_ignore,reflex,model,llm")
    ap.add_argument("--model", default="qwen2.5:3b")
    ap.add_argument("--max-llm-calls", type=int, default=60)
    ap.add_argument("--outdir", default=str(Path("results") / "agents"))
    args = ap.parse_args()

    df = load_flows(args.csv, args.limit, args.offset)
    input_sha256 = hashlib.sha256(Path(args.csv).read_bytes()).hexdigest()
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    factories = {
        "always_monitor": lambda: TrivialAgent("monitor", "always_monitor"),
        "always_ignore": lambda: TrivialAgent("ignore", "always_ignore"),
        "reflex": lambda: ReflexAgent(),
        "model": lambda: ModelBasedAgent(),
        "llm": lambda: LLMAgent(model=args.model, max_calls=args.max_llm_calls),
    }

    summaries = []
    for kind in [a.strip() for a in args.agents.split(",") if a.strip()]:
        agent = factories[kind]()
        log = run_agent(agent, df, kind)
        log_path = outdir / f"decisions_{agent.name}.csv"
        log.to_csv(log_path, index=False)
        s = summarize(log, agent, kind)
        s["decision_log"] = str(log_path)
        s["slice"] = {"offset": args.offset, "limit": args.limit}
        s["input_sha256"] = input_sha256
        summaries.append(s)
        print(f"--- {agent.name}: utility={s['utility']} mean_cost={s['mean_cost']} "
              f"attacks_ignored={s['attacks_ignored']} normals_blocked={s['normals_blocked']} "
              f"normals_isolated={s['normals_isolated']} actions={s['action_counts']}")
        if kind == "llm":
            print(f"    llm: {s['llm']}")

    with open(outdir / "summary.json", "w", encoding="utf-8") as fh:
        json.dump({"flows_replayed": int(len(df)), "csv": args.csv,
                   "input_sha256": input_sha256, "offset": args.offset, "limit": args.limit,
                   "summaries": summaries}, fh, indent=2)
    with open(outdir / "cost_matrix.json", "w", encoding="utf-8") as fh:
        json.dump(COST, fh, indent=2)
    print(f"written: {outdir / 'summary.json'}")


if __name__ == "__main__":
    main()
