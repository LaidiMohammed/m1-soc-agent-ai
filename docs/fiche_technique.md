# FICHE TECHNIQUE — SOC Agent AI

**Matière :** M1 Cybersécurité — Piratage Éthique / SOC
**Équipe :** [à compléter] — **Encadrant :** [à compléter]
**Date :** 21/12/2026

## 1. Objectif
Construire un agent SOC minimal qui reçoit des alertes Wazuh, les enrichit,
produit un verdict à l'aide d'un LLM local, puis soumet toute action risquée à
une validation humaine avant exécution. Aucune action de blocage n'est
automatique.

## 2. Environnement et ressources
| Composant | Version / référence | Rôle |
|---|---|---|
| Wazuh | 4.14.9 (manager, indexer, dashboard) | collecte et règles d'alerte |
| n8n | n8nio/n8n:latest | orchestration webhook (défini dans Compose) |
| Ollama | deepseek-r1:8b, http://127.0.0.1:11434 | verdict JSON local |
| TheHive / Cortex | strangebee/thehive:5 / cortex:latest | gestion de cas |
| Python | 3.12.10 — Flask 3.1.3, requests 2.31.0, pandas 3.1.2, Streamlit 1.68.0 | pipeline et UI |
| Matériel | HP EliteBook R7 5850U, 16 Go RAM | exécution locale |

Wazuh all-in-one nécessite environ 4 vCPU, 8 Go de RAM et 50 Go de disque ; la
machine dispose de 16 Go, ce qui permet un labo combiné mais reste tendu. Le
pipeline Python a été validé avec une alerte simulée, sans démarrer la pile
Wazuh complète.

## 3. Méthodologie — 40 % théorie / 60 % pratique
| Phase | Nature | Poids | Contenu |
|---|---|---:|---|
| Tri SOC, MITRE ATT&CK, HITL, Agent vs SOAR | Théorie | 40 % | Concepts et limites |
| `ingest.py` | Pratique | 15 % | Webhook, déduplication 10 s, filtre niveau >= 10 |
| `enrich.py` | Pratique | 15 % | IOC IP/hash/domaines, réputation ou `unknown` |
| `triage.py` | Pratique | 15 % | Prompt Ollama, JSON strict, retry unique |
| `respond.py` + UI | Pratique | 15 % | Candidats d'action, Approve/Reject, cas TheHive |

## 4. Livrables attendus
- `docker-compose.yml` (pile complète).
- Pipeline Python exécutable sur alerte simulée.
- Tableau de bord Streamlit avec validation humaine.
- `docs/rapport_technique.md` et son PDF.

## 5. Résultats mesurés (22/12/2026)
- 9 alertes simulées envoyées : 7 acceptées, 1 rejetée (`level < 10`), 1 dédupliquée.
- Verdicts : 4 `true_positive`, 2 `false_positive`, 1 `needs_investigation` (7/7 conformes aux attentes).
- Gravités : {2: 2, 3: 1, 4: 3, 5: 1} ; confiance min 65 / médiane 85 / max 95.
- Techniques MITRE : T1110, T1016, T1021.004, T1003 ; tactiques : Credential Access, Reconnaissance, Lateral Movement, Exfiltration.
- Modèle : `qwen2.5:7b` local (`deepseek-r1:8b` mesuré à 329 s pour un JSON trivial sur CPU).
- 4 actions candidates, 0 exécutée (HITL).
- Intégration Wazuh : 3 images 4.14.9 tirées, Compose validé, mais certificat TLS `demo.indexer` et saturation du VHDX Docker → pas d'alerte Wazuh réelle capturée.
- Détail complet : `docs/rapport_technique.md` ; données : `results/*.jsonl`.

## 6. Consignes éthiques impératives
- Laboratoire host-only ; aucune cible réelle ou production.
- Aucune action de blocage automatique ; HITL obligatoire.
- Aucune donnée d'alerte envoyée à un service externe (LLM local).
- Sans clé API, la réputation est `unknown` : jamais de valeur inventée.
