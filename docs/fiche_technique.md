# FICHE TECHNIQUE « PRO » — SOC Agent AI

## 1. Identité du projet
- **Titre :** Tri automatisé d'alertes Wazuh par LLM local avec validation humaine (HITL)
- **Matière :** Intelligence artificielle pour la cybersécurité (Projet 2 — Agent SOC)
- **Équipe :** Laidi Mohammed (monôme, travail individuel) · **Encadrant :** équipe pédagogique M1 Sécurité Informatique, Université Oran 1 · **Promotion :** Master 1 Sécurité Informatique, Université Oran 1
- **Date :** 22/12/2026
- **Dépôt :** `m1-soc-agent-ai` (public) · **Dashboard :** `http://127.0.0.1:8503`

## 2. Objectif
Construire un **agent SOC minimal** : une alerte Wazuh est reçue par webhook, filtrée, enrichie, soumise à un LLM local qui rend un verdict JSON (verdict, confiance, technique MITRE, gravité), puis présentée à un opérateur qui décide de l'action. **Aucune action de blocage n'est automatique.**

## 3. Contexte et problématique
Un SOC reçoit plus d'alertes qu'une équipe L1 ne peut en traiter manuellement. La question posée : un LLM local peut-il produire un verdict exploitable **sans faire sortir les données du laboratoire**, tout en conservant un contrôle humain obligatoire sur les actions à risque ?

## 4. Périmètre et cadre
- **Périmètre :** laboratoire local ; alertes simulées réalistes ou alertes Wazuh du labo ; aucune cible réelle.
- **Flux :** `simulate_alerts.py` → webhook Flask `127.0.0.1:8000` → enrichissement → triage Ollama → dashboard Streamlit.
- **Filtres :** niveau de règle ≥ 10 ; déduplication 10 s sur la clé `(rule.id, srcip)`.
- **HITL :** boutons `Approve` / `Reject` ; `respond.py --execute-approved` ne traite que les décisions enregistrées.

## 5. Architecture et environnement technique
| Composant | Version / référence | Rôle |
|---|---|---|
| Wazuh | 4.14.9 (manager, indexer, dashboard) | collecte et règles d'alerte (compose validé) |
| Ollama | `qwen2.5:3b` standard (défaut `src/triage.py` + évaluation UNSW) ; `qwen2.5:7b` triage historique ; variantes abliterated via `--model` (local, 127.0.0.1:11434) | verdict JSON local ; décision d'agent LLM |
| Python | 3.12.10 — Flask 3.1.3, requests 2.31.0, pandas 3.1.2, Streamlit 1.68.0 | pipeline et UI |
| n8n / TheHive / Cortex | images définies dans Compose | orchestration et gestion de cas |
| Matériel | HP EliteBook R7 5850U, 16 Go RAM, CPU uniquement | exécution locale |

Modules : `ingest.py` (webhook et déduplication), `enrich.py` (IOC IP/hash/domaines), `triage.py` (prompt Ollama, JSON strict, retry unique), `respond.py` (candidats d'action), `ui/app.py` (dashboard), `simulate_alerts.py` (9 alertes de test).

## 6. Données et sources
- `results/alerts_received.jsonl` : les 9 alertes reçues avec leur `status` (accepted / rejected_low_level / duplicate).
- `results/alerts_triaged.jsonl` : les 7 verdicts LLM complets (`verdict`, `confidence`, `mitre_technique`, `mitre_tactic`, `why`, `recommended_action`, `severity`).
- `results/pending_actions.jsonl`, `results/high_severity_alerts.jsonl`, `results/approvals.jsonl` (écrit par l'UI après décision).
- Adresses de documentation RFC 5737 (`203.0.113.0/24`, `198.51.100.0/24`) et réseau de labo `192.168.56.0/24`.

## 7. Méthodologie (40 % théorie / 60 % pratique)
| Phase | Nature | Poids | Contenu |
|---|---|---:|---|
| Tri SOC, MITRE ATT&CK, HITL, Agent vs SOAR | Théorie | 40 % | Concepts et limites |
| `ingest.py` + `simulate_alerts.py` | Pratique | 15 % | Webhook, déduplication, filtre de niveau |
| `enrich.py` | Pratique | 10 % | IOC, réputation ou `unknown` |
| `triage.py` | Pratique | 20 % | Prompt Ollama, JSON strict, retry |
| `respond.py` + `ui/app.py` | Pratique | 15 % | Candidats d'action, Approve/Reject, graphiques |
| **Total** | | **100 %** | **40 % théorie / 60 % pratique** |

## 8. Résultats clés (22/12/2026)
- **Ingestion :** 9 alertes envoyées → 1 rejetée (`rule.level = 5 < 10`), 1 dédupliquée (même `rule.id=5710` et `srcip=203.0.113.50` dans la fenêtre de 10 s), **7 triées**.
- **Verdicts :** 4 `true_positive`, 2 `false_positive`, 1 `needs_investigation` (**7/7 conformes aux verdicts attendus** de `simulate_alerts.py`).
- **Gravités :** {2: 2, 3: 1, 4: 3, 5: 1} ; **confiance** min 65 / médiane 85 / max 95.
- **MITRE :** T1110 (Credential Access), T1016 (Reconnaissance), T1021.004 (Lateral Movement), T1003 (Lateral Movement) ; 2 identifiants diffèrent de l'attendu, ce qui montre que la technique doit être vérifiée par un analyste.
- **Modèle :** `qwen2.5:7b` local ; `deepseek-r1:8b` mesuré à **329 s** pour un JSON trivial sur CPU.
- **Évaluation UNSW-NB15 (projet IA) :** rejeu chronologique, 3 agents (réflexe / modèle / LLM `qwen2.5:3b`), utilités tranche 0 −543,8 / −5 563,6 / −598,2 ; LLM 40 appels, 0 invalide, latence moyenne 5 451,0 ms ; sur 10 tranches, utilités moyennes −1337,74 / −5487,32 / −1038,02 (IC bootstrap au rapport §6.4 ; détail : `docs/agent_design.md`).
- **Actions :** 4 candidats produits, **0 exécuté** (règle HITL respectée).
- **Wazuh :** 3 images 4.14.9 tirées (7,51 Go), Compose validé, mais certificat TLS intégré `demo.indexer` et saturation du VHDX Docker → **aucune alerte Wazuh réelle capturée**.
- **Baselines triviales (30/12/2026) :** `always_monitor` −612,8 ; `always_ignore` −560,0 (`results/baselines/summary.json`). Le LLM (−598,2) est proche de « toujours surveiller » (1 617 `monitor`/2 000) et reste derrière `reflex` (−543,8) sur la tranche 0.
- **Inventaire Ollama au 30/12/2026 :** `qwen2.5:3b` (défaut standard), `huihui_ai/qwen3.5-abliterated:9b`, `qwen-sec-7b:latest`, `huihui_ai/qwen2.5-coder-abliterate:7b-instruct-q4_K_M`. `qwen2.5:7b` et `deepseek-r1:8b` ne sont plus locaux ; les mesures ci-dessus restent celles du 22–24/12/2026 (reproductibles via `--model`), détail dans `docs/known_issues.md`.
- Rapport détaillé : `docs/rapport_technique.pdf` (6 pages).

## 9. Reproductibilité et limites
**Reproductibilité :** versions épinglées dans `src/requirements.txt`, ports dans `docker-compose.yml` et `docker/wazuh-compose.yml`, modèle et prompt versionnés dans `triage.py` ; sorties régénérables par `python src/ingest.py &`, `python src/simulate_alerts.py`, `python src/triage.py`, `python src/respond.py`.

**Limites :** les verdicts attendus constituent la vérité-terrain de l'analyste, non vérifiée par une source externe ; alertes simulées qui ne valident ni le parallélisme ni la charge d'un SOC réel ; chaîne Wazuh → webhook → LLM non démontrée en conditions réelles ; sans clés API, la réputation reste `unknown` ; le chemin `--execute-approved` a été exercé sur un cas approuvé journalisé (`results/respond_execute_approved.log`) : `executed 1 approved action(s); no blocking performed`.

## 10. Éthique
- Données : alertes simulées réalistes (pas de logs de production).
- LLM : Ollama local, aucun envoi cloud.
- HITL : toute action passe par validation humaine.
- Wazuh : config validée, non exploité sur système réel.

## 11. Contacts et liens
- Repo : https://github.com/LaidiMohammed/m1-soc-agent-ai (PRIVATE)
- Dashboard : http://127.0.0.1:8503
- Rapport : `docs/rapport_technique.pdf` (6 pages) · Fiche : `docs/fiche_technique.pdf`
