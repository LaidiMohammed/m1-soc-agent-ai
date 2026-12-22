"""Triage enriched alerts with a local Ollama LLM.

The model returns strict JSON; malformed answers are retried once and then
marked parse_error. No external service receives alert data.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
INPUT = RESULTS / "alerts_enriched.jsonl"
OUTPUT = RESULTS / "alerts_triaged.jsonl"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL = "deepseek-r1:8b"

PROMPT = """You are a SOC L1 analyst. Given this Wazuh alert, return ONLY a strict JSON object with exactly these keys:
verdict ("true_positive" | "false_positive" | "needs_investigation"), confidence (0-100), mitre_technique ("TXXXX" or null), why (one sentence), recommended_action (one sentence), severity (1-5).

Alert:
{alert}
"""


def extract_json(text: str) -> dict:
    """Pick the last balanced JSON object with the required keys."""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned.strip())
    candidates = []
    for start, char in enumerate(cleaned):
        if char != "{":
            continue
        depth = 0
        in_string = False
        escaped = False
        for end in range(start, len(cleaned)):
            current = cleaned[end]
            if in_string:
                if escaped:
                    escaped = False
                elif current == "\\":
                    escaped = True
                elif current == '"':
                    in_string = False
                continue
            if current == '"':
                in_string = True
            elif current == "{":
                depth += 1
            elif current == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(cleaned[start:end + 1])
                    break
    keys = {"verdict", "confidence", "mitre_technique", "why", "recommended_action", "severity"}
    for candidate in reversed(candidates):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict) and keys.issubset(parsed):
            return parsed
    raise ValueError("no valid verdict JSON in model answer")


def ask_ollama(alert: dict) -> dict:
    """Call the local LLM once; raise on failure so the caller can retry."""
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": [{"role": "user", "content": PROMPT.format(
                alert=json.dumps(alert, ensure_ascii=False)[:4000])}],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1, "num_predict": 1024, "num_ctx": 4096},
        },
        timeout=900,
    )
    response.raise_for_status()
    return extract_json(response.json()["message"]["content"])


def main() -> None:
    """Write one triage record per enriched alert."""
    if not INPUT.exists():
        print(f"[triage] no input file {INPUT}")
        return
    count = 0
    with INPUT.open(encoding="utf-8") as source, OUTPUT.open("w", encoding="utf-8") as target:
        for line in source:
            if not line.strip():
                continue
            record = json.loads(line)
            verdict = {"verdict": "parse_error", "confidence": 0, "mitre_technique": None,
                       "why": "", "recommended_action": "", "severity": 0}
            for attempt in range(2):
                try:
                    verdict = ask_ollama(record["alert"])
                    break
                except Exception as exc:
                    print(f"[triage] attempt {attempt+1} failed: {exc}")
            output = {
                "received_at": record["received_at"],
                "level": record["level"],
                "agent": record["alert"].get("agent", {}).get("name", "unknown"),
                "iocs": record.get("iocs", {}),
                **verdict,
            }
            target.write(json.dumps(output, ensure_ascii=False) + "\n")
            count += 1
            print(f"[triage] {output['agent']}: {output['verdict']} severity={output['severity']}")
    print(f"[triage] wrote {count} triaged alert(s) to {OUTPUT}")


if __name__ == "__main__":
    main()
