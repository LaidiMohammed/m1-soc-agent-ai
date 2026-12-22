# m1-soc-agent-ai

Minimal Agentic SOC teaching lab: Wazuh alert → webhook → enrichment → local LLM
triage → human approval → case creation. No automated blocking.

> **Ethics:** host-only lab, simulated alerts only, no external targets. The local LLM keeps all alert data on the machine. Every high-risk action requires explicit human approval (HITL).

## Architecture

```text
Wazuh (Docker) --webhook--> ingest.py (Flask, dedupe, level>=10)
                              -> enrich.py (IOC + reputation APIs or "unknown")
                              -> triage.py (Ollama deepseek-r1:8b, strict JSON)
                              -> Streamlit UI (Approve / Reject)
                              -> respond.py --execute-approved (TheHive case)
```

n8n and TheHive/Cortex are defined in `docker-compose.yml`. n8n is published on
`127.0.0.1:15678` because Windows reserves port 5678; the internal port stays
5678. Ollama runs on the host at `127.0.0.1:11434` (the container profile is
optional to avoid a port conflict). Verified: `docker compose up -d n8n` →
`m1-soc-agent-ai-n8n-1 Up 127.0.0.1:15678->5678/tcp`.

## Quick start

```bash
pip install -r src/requirements.txt
docker compose up -d                 # Wazuh + n8n + TheHive + Cortex
python src/ingest.py &               # http://127.0.0.1:8000/webhook/wazuh
python src/enrich.py
python src/triage.py
python src/respond.py                # writes candidates only, no action executed
streamlit run ui/app.py              # http://localhost:8501
```

After an operator clicks **Approve** in the UI:

```bash
python src/respond.py --execute-approved
```

## Test with a simulated alert

```bash
curl -X POST http://127.0.0.1:8000/webhook/wazuh \
  -H "Content-Type: application/json" \
  -d '{"rule":{"level":12,"description":"SSH brute force"},"agent":{"name":"web01"},"data":{"srcip":"192.168.56.100"}}'
```

Alerts with `rule.level < 10` are rejected; identical alerts within 10 seconds
are deduplicated. Without `ABUSEIPDB_API_KEY` / `VIRUSTOTAL_API_KEY`, reputation
is written as `"unknown"` — never guessed.

## Résultats mesurés

Measured on 2026-12-21 with the simulated alert above: 1 alert stored, 1 low-level
alert rejected, 1 duplicate rejected; enrichment produced 1 record with IOC
`192.168.56.100` and reputation `unknown`. See `results/` for the triage verdict
and approval records (no value in this README is invented).

## Files

```
src/ingest.py      Flask webhook, dedupe, level filter
src/enrich.py      IOC extraction + optional reputation APIs
src/triage.py      Ollama JSON verdict (retry once, parse_error fallback)
src/respond.py     candidate actions / approved-only case creation
ui/app.py          Streamlit dashboard with Approve / Reject
docker-compose.yml Wazuh 4.14.9, n8n, TheHive 5, Cortex, optional Ollama
```
