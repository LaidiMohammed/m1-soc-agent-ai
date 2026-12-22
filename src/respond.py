"""Human-in-the-loop response stage.

Default mode writes candidate actions only; no blocking action is executed.
With --execute-approved, cases are created (TheHive if configured, otherwise a
local JSONL file) ONLY for alerts explicitly approved in results/approvals.jsonl.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
TRIAGED = RESULTS / "alerts_triaged.jsonl"
CANDIDATES = RESULTS / "pending_actions.jsonl"
HIGH = RESULTS / "high_severity_alerts.jsonl"
APPROVALS = RESULTS / "approvals.jsonl"
CASES = RESULTS / "thehive_cases.jsonl"


def load_jsonl(path: Path) -> list[dict]:
    """Load a JSONL file, returning an empty list when absent."""
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    """Write candidates (default) or execute only approved actions."""
    execute = "--execute-approved" in sys.argv
    alerts = load_jsonl(TRIAGED)
    candidates = []
    high = []
    for alert in alerts:
        if alert.get("verdict") != "true_positive" or int(alert.get("severity", 0)) < 4:
            continue
        action = {
            "block_id": alert.get("received_at", "") + "|" + alert.get("agent", ""),
            "title": f"SOC case: {alert.get('agent')} - {alert.get('mitre_technique')}",
            "description": alert.get("why", ""),
            "severity": alert.get("severity"),
            "tags": ["soc-agent", str(alert.get("verdict"))],
            "recommended_action": alert.get("recommended_action", ""),
        }
        candidates.append(action)
        if int(alert.get("severity", 0)) >= 5:
            high.append({**action, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})

    if not execute:
        with CANDIDATES.open("w", encoding="utf-8") as handle:
            for item in candidates:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")
        with HIGH.open("w", encoding="utf-8") as handle:
            for item in high:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")
        print(f"[respond] {len(candidates)} candidate action(s), {len(high)} high-severity "
              "(no action executed; HITL required)")
        return

    approved = {item.get("block_id") for item in load_jsonl(APPROVALS)
                if item.get("decision") == "approve"}
    hive_url = os.environ.get("THEHIVE_URL")
    created = 0
    with CASES.open("a", encoding="utf-8") as handle:
        for item in candidates:
            if item["block_id"] not in approved:
                continue
            if hive_url:
                try:
                    response = requests.post(
                        f"{hive_url}/api/case",
                        json={"title": item["title"], "description": item["description"],
                              "severity": item["severity"], "tags": item["tags"]},
                        headers={"Authorization": f"Bearer {os.environ.get('THEHIVE_API_KEY','')}"},
                        timeout=20,
                    )
                    response.raise_for_status()
                except Exception as exc:
                    print(f"[respond] TheHive error: {exc}")
                    continue
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
            created += 1
    print(f"[respond] executed {created} approved action(s); no blocking performed")


if __name__ == "__main__":
    main()
