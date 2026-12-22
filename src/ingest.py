"""Flask webhook that receives Wazuh alerts, filters and deduplicates them.

Dedup key = (rule.id, data.srcip) within a 10-second sliding window.
All 9 inbound records are written to results/alerts_received.jsonl with a
`status` field: accepted | rejected_low_level | duplicate.
"""
from __future__ import annotations

import json
import time
from collections import deque
from pathlib import Path

from flask import Flask, jsonify, request

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUTPUT = RESULTS / "alerts_received.jsonl"
MIN_LEVEL = 10
WINDOW_SECONDS = 10

app = Flask(__name__)
recent: deque[tuple[float, str]] = deque()


def dedup(key: str, now: float) -> bool:
    """Return True if key was seen within the sliding window."""
    while recent and now - recent[0][0] > WINDOW_SECONDS:
        recent.popleft()
    if any(seen == key for _, seen in recent):
        return True
    recent.append((now, key))
    return False


@app.post("/webhook/wazuh")
def webhook():
    """Accept one Wazuh alert JSON document."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status": "rejected", "reason": "invalid JSON"}), 400

    level = int(data.get("rule", {}).get("level", 0))
    rule_id = str(data.get("rule", {}).get("id", ""))
    srcip = str(data.get("data", {}).get("srcip", ""))
    key = f"{rule_id}|{srcip}"
    now = time.time()

    if level < MIN_LEVEL:
        status = "rejected_low_level"
    elif dedup(key, now):
        status = "duplicate"
    else:
        status = "accepted"

    RESULTS.mkdir(parents=True, exist_ok=True)
    record = {
        "received_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now)),
        "level": level,
        "status": status,
        "dedup_key": key,
        "alert": data,
    }
    with OUTPUT.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return jsonify({"status": status, "level": level, "key": key}), 200


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)
