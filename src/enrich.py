"""Extract IOCs and query reputation APIs when keys are configured.

Without API keys the reputation fields are set to "unknown": no value is ever
invented. Every input alert comes from results/alerts_received.jsonl.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
INPUT = RESULTS / "alerts_received.jsonl"
OUTPUT = RESULTS / "alerts_enriched.jsonl"
IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
HASH = re.compile(r"\b[a-fA-F0-9]{32}|[a-fA-F0-9]{40}|[a-fA-F0-9]{64}\b")
DOMAIN = re.compile(r"\b(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}\b")


def reputation(ip: str) -> str:
    """AbuseIPDB reputation, or 'unknown' when no key is configured."""
    key = os.environ.get("ABUSEIPDB_API_KEY")
    if not key:
        return "unknown"
    try:
        response = requests.get(
            "https://api.abuseipdb.com/api/v2/check",
            params={"ipAddress": ip, "maxAgeInDays": 90},
            headers={"Key": key, "Accept": "application/json"},
            timeout=20,
        )
        response.raise_for_status()
        return str(response.json()["data"].get("abuseConfidenceScore", "unknown"))
    except Exception as exc:
        return f"error: {exc}"


def hash_reputation(value: str) -> str:
    """VirusTotal reputation, or 'unknown' when no key is configured."""
    key = os.environ.get("VIRUSTOTAL_API_KEY")
    if not key:
        return "unknown"
    try:
        response = requests.get(
            f"https://www.virustotal.com/api/v3/files/{value}",
            headers={"x-apikey": key}, timeout=20,
        )
        response.raise_for_status()
        stats = response.json()["data"]["attributes"]["last_analysis_stats"]
        return f"malicious={stats.get('malicious', 0)}"
    except Exception as exc:
        return f"error: {exc}"


def main() -> None:
    """Enrich every received alert and write the enriched stream."""
    if not INPUT.exists():
        print(f"[enrich] no input file {INPUT}")
        return
    count = 0
    with INPUT.open(encoding="utf-8") as source, OUTPUT.open("w", encoding="utf-8") as target:
        for line in source:
            if not line.strip():
                continue
            record = json.loads(line)
            text = json.dumps(record["alert"], ensure_ascii=False)
            iocs = {
                "ips": sorted(set(IPV4.findall(text))),
                "hashes": sorted(set(HASH.findall(text))),
                "domains": sorted(set(DOMAIN.findall(text))),
            }
            enriched = {
                **record,
                "iocs": iocs,
                "ip_reputation": {ip: reputation(ip) for ip in iocs["ips"]},
                "hash_reputation": {h: hash_reputation(h) for h in iocs["hashes"]},
            }
            target.write(json.dumps(enriched, ensure_ascii=False) + "\n")
            count += 1
    print(f"[enrich] wrote {count} enriched alert(s) to {OUTPUT}")


if __name__ == "__main__":
    main()
