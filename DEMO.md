# Démonstration — SOC Agent AI

## Déroulé recommandé (3–5 min, 100 % local)

1. **Démarrer Ollama** et vérifier le modèle par défaut :
   ```bash
   ollama list
   # qwen2.5:3b (défaut standard = triage + agents UNSW) ; variantes abliterated via --model
   ```

2. **Rejouer les alertes simulées** (webhook → enrich → triage) :
   ```bash
   python src/ingest.py &
   python src/simulate_alerts.py
   python src/enrich.py
   python src/triage.py            # ou --model qwen2.5:7b pour rejouer la mesure historique
   python src/respond.py           # candidats uniquement, aucune action
   ```

3. **Montrer le HITL** :
   ```bash
   streamlit run ui/app.py --server.address 127.0.0.1
   # http://127.0.0.1:8503 -> boutons Approve / Reject
   python src/respond.py --execute-approved
   ```
   Preuve : `results/respond_execute_approved.log` (`no blocking performed`).

4. **Montrer la comparaison des 3 agents sur UNSW-NB15** :
   ```bash
   python src/evaluate.py --csv data/unsw/unsw_nb15_slice_20k.csv --limit 2000 --agents reflex,model,llm --max-llm-calls 40
   ```
   Résultats : `results/agents/summary.json`, `docs/agent_design.md`, `ui/animated_dashboard.html`.

## Points à mettre en avant

- Aucune action de blocage automatique (HITL obligatoire).
- Données locales uniquement (Ollama sur `127.0.0.1:11434`).
- Résultats réels et reproductibles (SHA-256 du CSV, journaux de décision, latences mesurées).

## Limites à announcer honnêtement

- Wazuh 4.14.9 : compose validé mais capture d'alerte réelle bloquée (TLS `demo.indexer`, VHDX) — voir `docs/known_issues.md`.
- CPU uniquement : latence moyenne 5 451 ms par appel LLM.
