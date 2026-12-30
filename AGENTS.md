# AGENTS.md — m1-soc-agent-ai

## Project goal
Minimal viable Agentic SOC teaching lab: Wazuh alerts -> webhook ingestion ->
enrichment -> local LLM triage (Ollama) -> human-in-the-loop approval -> case
creation (TheHive). No automated blocking action.

## Tech stack
- Python 3.10+, Flask (webhook), requests
- Docker Compose: Wazuh 4.14.9, n8n, TheHive 5, Cortex, Ollama
- Ollama models (local, 127.0.0.1:11434), inventory 30/12/2026 (`ollama list`): `qwen2.5:3b` (standard default in `src/triage.py` and UNSW-NB15 agent evaluation, `results/agents/summary.json`), plus `huihui_ai/qwen3.5-abliterated:9b`, `qwen-sec-7b:latest`, `huihui_ai/qwen2.5-coder-abliterate:7b-instruct-q4_K_M` available for experiments via `--model` only. Historical measurements were produced with `qwen2.5:7b` (7-alert triage) and `deepseek-r1:8b` (original design, 329 s on CPU); documented in `docs/rapport_technique.md` §7 and §11, reproducible with `--model`. Trivial baselines (`always_monitor`, `always_ignore`) are included in `src/evaluate.py`.
- Streamlit dashboard with Approve / Reject buttons

## Strict rules (NON-NEGOTIABLE)
- All data stays local; no real production logs and no external targets.
- No automated blocking: every high-risk action requires explicit human
  approval in the Streamlit UI (HITL mandatory).
- No invented alerts, verdicts or confidence scores: every row comes from a
  real simulated alert and a real Ollama response.
- API keys absent => reputation marked "unknown", never guessed.
- Code comments in English, reports/docs in French.
- Every version and command documented in README.md.

## Conventions
- Raw/simulated alerts under data/ and results/*.jsonl (append-only).
- Faits observés / hypothèses / limites explicitly separated in the report.
