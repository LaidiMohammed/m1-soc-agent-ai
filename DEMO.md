# Démo 5 minutes — SOC Agent AI

Prérequis : Ollama local (qwen2.5:3b), dashboard 8503, résultats déjà générés dans `results/agents/`.

## 1. Données et rejeu (1 min)
**À exécuter**
```powershell
(Import-Csv data\unsw\unsw_nb15_slice_20k.csv).Count
python src/unsw_replay.py --csv data/unsw/unsw_nb15_slice_20k.csv --limit 5
```
**Attendu** : 20000 flux, colonnes officielles (srcip, dstip, dsport, Stime, Label...), puis 5 flux triés chronologiquement.
**Plan B** : montrer `data\unsw\NUSW-NB15_features.csv` (description officielle des colonnes).

## 2. Formalisation de l'agent (1 min)
**À faire** : ouvrir `docs/agent_design.md`
**Attendu** : PEAS (environnement, percepts, actions, mesure de performance) + matrice de coûts justifiée.
**Plan B** : `src/agents.py` (constante `COST` et commentaires).

## 3. Trois agents, une même séquence (1 min)
**À exécuter (optionnel, ~6 min)** ou montrer les résultats déjà générés :
```powershell
Get-Content results\agents\summary.json
```
**Attendu** : utilités −543,8 (réflexe) / −5563,6 (modèle) / −598,2 (LLM) ; le LLM n'ignore que 10 attaques contre 50.
**Plan B** : ouvrir `results\agents\decisions_model.csv` et montrer les blocages massifs.

## 4. LLM et HITL (1 min)
**À faire** : ouvrir `results\agents\decisions_llm.csv` (colonnes llm_latency_ms, llm_cached) et `results\respond_execute_approved.log`.
**Attendu** : 40 appels, 0 réponse invalide, latence moyenne 5 451,0 ms (totale 218,0 s) ; `executed 1 approved action(s); no blocking performed`.
**Plan B** : `Select-String -Path results\agents\summary.json -Pattern "latency|invalid|model"`.

## 5. Dashboard et rapport (1 min)
**À faire** : ouvrir http://127.0.0.1:8503 puis `docs\rapport_technique.pdf` (6 pages, dont la page de garde).
**Attendu** : interface HITL (Approve/Reject), rapport complet avec comparaison des 3 agents et section Éthique.
**Plan B** : `docs\rapport_technique.md` et `git log --oneline -3`.
