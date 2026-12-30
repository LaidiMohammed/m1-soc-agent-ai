# Limites connues et contournements — SOC Agent AI

*Document mis à jour le 30/12/2026. Séparation explicite : **faits observés / hypothèses / limites**.*

## 1. Intégration Wazuh complète (bloquée)

**Fait observé.** Les images Wazuh 4.14.9 ont été téléchargées et `docker compose config` valide la
stack ; mais `docker compose up -d` échoue sur le certificat TLS `demo.indexer`, et le disque
virtuel Docker (VHDX) est saturé sur la machine hôte. Le webhook `ingest.py` a donc été validé
avec des alertes simulées (`data/alerts.jsonl`), pas avec un flux Wazuh réel.

**Hypothèse.** Le certificat auto-signé `demo.indexer` généré au premier démarrage n'est pas
accepté par le composant Filebeat/indexer dans cet environnement, et l'espace disque insuffisant
empêche la création des volumes persistants.

**Limite / contournement.** Le pipeline `webhook → enrich → triage → HITL → respond` fonctionne
de bout en bout sur alertes simulées ; la collecte Wazuh réelle reste un travail futur. Pour
reproduire l'intégration sur une machine disposant d'au moins 30 Go libres :
`docker compose up -d` après régénération des certificats (`docker compose down -v`).

## 2. Inventaire des modèles Ollama locaux (30/12/2026)

**Fait observé.** `ollama list` retourne :

| Modèle | Taille | Rôle actuel |
|---|---|---|
| `qwen2.5:3b` | 1,9 Go | **défaut standard `src/triage.py`** + évaluation UNSW-NB15 (`src/agents.py`, `src/evaluate.py`) |
| `huihui_ai/qwen3.5-abliterated:9b` | 6,6 Go | variante abliterated, essais via `--model` uniquement |
| `qwen-sec-7b:latest` | 4,7 Go | variante, essais via `--model` uniquement |
| `huihui_ai/qwen2.5-coder-abliterate:7b-instruct-q4_K_M` | 4,7 Go | variante, essais via `--model` uniquement |

**Limite.** `qwen2.5:7b` (triage 7 alertes) et `deepseek-r1:8b` (329 s sur CPU) ne sont plus
présents localement. Les mesures publiées dans `docs/rapport_technique.md` restent **celles du
22–24/12/2026** avec ces modèles : elles ne sont pas réattribuées au modèle par défaut actuel
(`qwen2.5:3b`). Pour reproduire exactement le triage historique : `ollama pull qwen2.5:7b` puis
`python src/triage.py --model qwen2.5:7b`.

**Baselines triviales (cohérentes avec §6–7 du rapport).** `results/baselines/summary.json`
(30/12/2026, commande `src/evaluate.py --agents always_monitor,always_ignore --outdir results/baselines`) :
`always_monitor = −612,8`, `always_ignore = −560,0`, à comparer avec `llm = −598,2` et
`reflex = −543,8` sur la même tranche de 2 000 flux (56 attaques, 1 944 normaux).

## 3. Inférence CPU

**Fait observé.** `qwen2.5:3b` : latence moyenne 5 451,0 ms par appel LLM sur 40 appels ;
`deepseek-r1:8b` : 329 s pour un JSON trivial.

**Limite.** Aucun GPU ; le budget d'appels (40) et le cooldown (3 flux/source) sont nécessaires
pour que l'évaluation reste praticable. Le coût monétaire est nul (local), le coût réel est la
latence.

## 4. Port n8n

**Fait observé.** Windows réserve le port 5678 : n8n est publié sur `127.0.0.1:15678` et le port
interne reste 5678. Aucun impact fonctionnel.
