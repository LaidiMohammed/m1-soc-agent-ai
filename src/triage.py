"""Triage accepted alerts with a local Ollama LLM.

Retries malformed JSON once, then writes an error row. Never crashes when
Ollama is unreachable. No alert data leaves the machine.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
INPUT = RESULTS / "alerts_received.jsonl"
OUTPUT = RESULTS / "alerts_triaged.jsonl"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
# Standard local model available in `ollama list` (30/12/2026) and used by the
# UNSW-NB15 evaluation: qwen2.5:3b. Non-standard / abliterated models remain
# selectable with --model for experiments without changing the published baseline.
# Historical 7-alert triage used qwen2.5:7b (7/7 expected): `ollama pull qwen2.5:7b`
# then `python src/triage.py --model qwen2.5:7b` reproduces that measurement.
MODEL = "qwen2.5:3b"
IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
HASH = re.compile(r"\b[a-fA-F0-9]{32}|[a-fA-F0-9]{40}|[a-fA-F0-9]{64}\b")
DOMAIN = re.compile(r"\b(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}\b")

PROMPT = """You are a senior SOC L1 analyst. Analyze this Wazuh alert and return ONLY a strict JSON object with exactly these keys:
verdict ("true_positive" | "false_positive" | "needs_investigation"), confidence (integer 0-100), mitre_technique ("TXXXX" or null), mitre_tactic (tactic name or null), why (one sentence), recommended_action (one sentence), severity (integer 1-5).

Analyst guidance:
- Explicitly allowlisted or authorized sources, routine administrative commands and monitoring services are false_positive (severity 1-2, mitre_technique null).
- Clear attack indicators (brute force, port scanning, reverse shell, credential dumping tools) are true_positive; provide the matching ATT&CK technique (e.g. T1110 brute force, T1046 network service discovery, T1071 application layer protocol, T1003 OS credential dumping) and severity 4-5.
- Ambiguous suspicious activity without certain malicious evidence is needs_investigation with moderate severity.
- Calibrate confidence to the clarity of the evidence; do not repeat a constant value.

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
        depth, in_string, escaped = 0, False, False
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
    keys = {"verdict", "confidence", "mitre_technique", "mitre_tactic", "why",
            "recommended_action", "severity"}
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
    global MODEL
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", type=int, help="Triage only the Nth accepted alert (1-based), append")
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args()
    MODEL = args.model
    if not INPUT.exists():
        print(f"[triage] no input file {INPUT}")
        return
    records = [json.loads(line) for line in INPUT.read_text(encoding="utf-8").splitlines() if line.strip()]
    accepted = [r for r in records if r.get("status", "accepted") == "accepted"]
    print(f"[triage] {len(records)} received -> {len(accepted)} accepted for triage")
    if args.only is not None:
        if not 1 <= args.only <= len(accepted):
            raise SystemExit(f"--only must be 1..{len(accepted)}")
        accepted = [accepted[args.only - 1]]
        mode = "a"
    else:
        mode = "w"

    with OUTPUT.open(mode, encoding="utf-8") as target:
        for record in accepted:
            alert = record["alert"]
            text = json.dumps(alert, ensure_ascii=False)
            iocs = {
                "ips": sorted(set(IPV4.findall(text))),
                "hashes": sorted(set(HASH.findall(text))),
                "domains": sorted(set(DOMAIN.findall(text))),
            }
            verdict = {"verdict": "parse_error", "confidence": 0, "mitre_technique": None,
                       "mitre_tactic": None, "why": "", "recommended_action": "", "severity": 0}
            status = "error"
            for attempt in range(2):
                try:
                    verdict = ask_ollama(alert)
                    status = "ok"
                    break
                except Exception as exc:
                    print(f"[triage] attempt {attempt+1} failed: {exc}")
            row = {
                "received_at": record["received_at"],
                "level": record["level"],
                "rule_id": alert.get("rule", {}).get("id", ""),
                "agent": alert.get("agent", {}).get("name", "unknown"),
                "iocs": iocs,
                "ollama_status": status,
                **verdict,
            }
            target.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"[triage] {row['rule_id']} {row['agent']}: {row['verdict']} "
                  f"sev={row['severity']} conf={row['confidence']} "
                  f"mitre={row['mitre_technique']} status={status}")
    print(f"[triage] wrote {len(accepted)} row(s) to {OUTPUT}")


if __name__ == "__main__":
    main()
