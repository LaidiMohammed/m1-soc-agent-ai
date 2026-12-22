"""Flask webhook that receives Wazuh alerts and filters them.

Deduplicates identical alerts within a 10-second sliding window and keeps only
rule.level >= 10. Appends accepted alerts to results/alerts_received.jsonl.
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


def is_duplicate(payload: str, now: float) -> bool:
    """Return True if the same payload was seen in the last 10 seconds."""
    while recent and now - recent[0][0] > WINDOW_SECONDS:
        recent.popleft()
    if any(seen_payload == payload for _, seen_payload in recent):
        return True
    recent.append((now, payload))
    return False


@app.post("/webhook/wazuh")
def webhook():
    """Accept one Wazuh alert JSON document."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status": "rejected", "reason": "invalid JSON"}), 400
    level = int(data.get("rule", {}).get("level", 0))
    if level < MIN_LEVEL:
        return jsonify({"status": "rejected", "reason": f"level {level} < {MIN_LEVEL}"}), 200

    raw = json.dumps(data, sort_keys=True)
    now = time.time()
    if is_duplicate(raw, now):
        return jsonify({"status": "duplicate"}), 200

    RESULTS.mkdir(parents=True, exist_ok=True)
    record = {
        "received_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now)),
        "level": level,
        "alert": data,
    }
    with OUTPUT.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return jsonify({"status": "stored", "level": level}), 200


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)
