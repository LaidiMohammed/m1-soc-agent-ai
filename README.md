# m1-soc-agent-ai

Minimal Agentic SOC teaching lab: Wazuh alert → webhook → enrichment → local LLM
triage → human approval → case creation. No automated blocking.

**Équipe :** Laidi Mohammed (monôme, travail individuel) · **Encadrant :** équipe pédagogique
M1 Sécurité Informatique, Université Oran 1 · **Dépôt public :**
`https://github.com/LaidiMohammed/m1-soc-agent-ai`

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
streamlit run ui/app.py              # http://127.0.0.1:8503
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

## Dashboard

```bash
pip install -r src/requirements.txt
streamlit run ui/app.py
# http://127.0.0.1:8503 (dark theme)
```

Features: verdict and severity bar charts, MITRE techniques table, metric cards
(total, true positives, false positives, pending approvals, average confidence),
colour-coded severity, Approve/Reject buttons, CSV download, Refresh.

## Evaluation results (9 simulated alerts)

7 accepted, 1 rejected (`level < 10`), 1 deduplicated; verdicts 4 true_positive /
2 false_positive / 1 needs_investigation (7/7 expected); severity {2:2, 3:1, 4:3, 5:1};
confidence 65 / 85 / 95; MITRE T1110, T1016, T1021.004, T1003. Local model used:
`qwen2.5:7b` (`deepseek-r1:8b` took 329 s for a trivial JSON prompt on CPU;
override with `--model deepseek-r1:8b`). Wazuh 4.14.9 images pulled and compose
validated, but integration blocked by TLS cert `demo.indexer` and Docker VHDX
saturation — documented in `docs/rapport_technique.md`.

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
ui/animated_dashboard.html  static animated dashboard (UNSW agents, HITL, data from results/)
ui/command_center.html  static command-center dashboard (Wazuh triage story, bundled single file)
docker-compose.yml Wazuh 4.14.9, n8n, TheHive 5, Cortex, optional Ollama
```

## Update 23/12/2026 - UNSW-NB15 agent replay (AI project)

New modules:
```
src/prepare_unsw.py   download UNSW-NB15 (HF mirror) and export an official-column CSV slice
src/unsw_replay.py    chronological replay loader (CLI: --csv, --limit)
src/llm_client.py     Ollama HTTP client with latency measurement
src/agents.py         reflex / model-based / LLM agents + justified cost matrix
src/evaluate.py       runs the 3 agents on the same sequence, writes decision logs + summary
docs/agent_design.md  formalization (PEAS), cost matrix, results
```

Commands:
```bash
python src/prepare_unsw.py --features data/unsw/NUSW-NB15_features.csv --rows 20000 --out data/unsw/unsw_nb15_slice_20k.csv
python src/evaluate.py --csv data/unsw/unsw_nb15_slice_20k.csv --limit 2000 --agents reflex,model,llm --max-llm-calls 40
python src/aggregate_slices.py
python -m unittest discover -s tests -v   # 15 unit tests
```

- Data: UNSW-NB15 via https://huggingface.co/datasets/Mouwiya/UNSW-NB15 (accessed 22/12/2026,
  academic-research licence); columns follow the official `NUSW-NB15_features.csv`.
- Model: `qwen2.5:3b` served by local Ollama (http://127.0.0.1:11434), temperature 0,
  prompt versioned in `src/agents.py`.
- LLM metrics (2 000 flows): 40 calls, 194 cache hits, 0 invalid, mean latency 5 451.0 ms (total 218.0 s).
- 10 slices (offsets 0–18000, full 20 000-flow export): mean utilities reflex −1337.74 / model −5487.32 / llm −1038.02, bootstrap 95% CIs in `results/agents_slices/slices_summary.json` (`src/aggregate_slices.py`).
- Model recalibration (raised thresholds, `src/evaluate_recalibration.py`): mean utility −5487.32 → −5025.08 over 10 slices (`results/model_recalibration.json`).
- HITL tested end-to-end: `results/respond_execute_approved.log`
  (`executed 1 approved action(s); no blocking performed`).
- Report re-exported 24/12/2026 (6 pages incl. cover).

## Update 30/12/2026 - Local LLM inventory & known issues

`ollama list` (30/12/2026): `qwen2.5:3b`, `huihui_ai/qwen3.5-abliterated:9b`,
`qwen-sec-7b:latest`, `huihui_ai/qwen2.5-coder-abliterate:7b-instruct-q4_K_M`.
`src/triage.py` defaults to the **standard** local model `qwen2.5:3b` (same as the UNSW-NB15
evaluation); abliterated variants are selectable via `--model` for experiments only.
Historical 7-alert triage used `qwen2.5:7b` (`ollama pull qwen2.5:7b` then
`python src/triage.py --model qwen2.5:7b`). Published metrics are NOT reassigned to other
models. Trivial baselines are reproducible:
```bash
python src/evaluate.py --csv data/unsw/unsw_nb15_slice_20k.csv --limit 2000 \
  --agents always_monitor,always_ignore --outdir results/baselines
# always_monitor = -612.8 ; always_ignore = -560.0 (results/baselines/summary.json)
```
Wazuh TLS / Docker VHDX limits and workarounds: `docs/known_issues.md` and
`docs/rapport_technique.md` §11.
