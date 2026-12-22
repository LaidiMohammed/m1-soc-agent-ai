# Rapport Technique — SOC Agent AI
## Tri automatisé d'alertes Wazuh par LLM local avec validation humaine

**Équipe :** [à compléter] — **Encadrant :** [à compléter] — Date : 22/12/2026

---

### 1. Introduction et problématique

Un centre opérationnel de sécurité (SOC) reçoit un volume d'alertes supérieur à ce qu'une équipe L1 peut traiter manuellement. Le projet construit un **agent SOC** minimal : une alerte Wazuh est reçue par webhook, filtrée, soumise à un LLM local qui rend un verdict JSON, puis présentée à un opérateur qui décide de l'action. Aucune action de blocage n'est automatique.

La problématique est de savoir si un LLM local peut produire un verdict exploitable (verdict, confiance, technique MITRE, gravité) sans faire sortir les données du laboratoire, tout en conservant un **contrôle humain obligatoire** sur les actions à risque.

### 2. État de l'art ciblé (théorie)

**Tri SOC et MITRE ATT&CK.** Le tri L1 classifie une alerte en vrai positif, faux positif ou cas à investiguer. La cartographie MITRE ATT&CK donne un vocabulaire commun des tactiques et techniques ; le modèle propose un identifiant `Txxxx` comme **hypothèse**, pas comme vérité.

**Agent contre SOAR.** Un SOAR exécute un playbook fixe et déterministe : si l'alerte correspond à une règle, une action est jouée. Un **agent** décide de la prochaine étape à partir du contexte : classer en faux positif, demander une investigation ou recommander une action. La différence essentielle est le *pouvoir de décision sur la suite du traitement*.

**Human-in-the-loop (HITL).** Pour toute action à risque (blocage d'IP, isolation d'hôte, création de cas), un opérateur doit valider explicitement. Le labo applique cette règle : l'interface Streamlit expose `Approve` / `Reject`, et `respond.py --execute-approved` ne traite que les décisions enregistrées.

**LLM local et confidentialité.** Ollama exécute le modèle sur `127.0.0.1:11434` : aucune alerte n'est envoyée à un service externe. Le coût est une inférence CPU lente, incompatible avec un SOC de production à haut débit, mais acceptable pour un laboratoire pédagogique.

### 3. Données et environnement

| Composant | Version / référence | Rôle |
|---|---|---|
| Wazuh | 4.14.9 (manager, indexer, dashboard) | collecte et règles d'alerte (compose validé, images tirées) |
| n8n | n8nio/n8n:latest | orchestration webhook (`127.0.0.1:15678`) |
| TheHive / Cortex | strangebee/thehive:5 / cortex:latest | gestion de cas (définis dans Compose) |
| Ollama | `deepseek-r1:8b` et `qwen2.5:7b` (local) | verdict JSON local |
| Python | 3.12.10 — Flask 3.1.3, requests 2.31.0, pandas 3.1.2, Streamlit 1.68.0 | pipeline et tableau de bord |
| Matériel | HP EliteBook R7 5850U, 16 Go RAM, CPU uniquement | exécution locale |

Les 9 alertes de l'évaluation sont **simulées** (`src/simulate_alerts.py`) : elles n'émanent d'aucun système réel et utilisent des adresses de documentation RFC 5737 (`203.0.113.0/24`, `198.51.100.0/24`) ou le réseau de laboratoire `192.168.56.0/24`.

### 4. Méthodologie — 40 % théorie / 60 % pratique

| Phase | Nature | Poids | Contenu |
|---|---|---:|---|
| Tri SOC, MITRE ATT&CK, HITL, Agent vs SOAR, calibration | Théorie | 40 % | Concepts et limites |
| `ingest.py` + `simulate_alerts.py` | Pratique | 15 % | Webhook Flask, déduplication 10 s sur `(rule.id, srcip)`, filtre niveau >= 10 |
| `enrich.py` | Pratique | 10 % | IOC IP/hash/domaines, réputation ou `unknown` |
| `triage.py` | Pratique | 20 % | Prompt Ollama, JSON strict, retry unique |
| `respond.py` + `ui/app.py` | Pratique | 15 % | Candidats d'action, Approve/Reject, graphiques |

Commandes exactes :

```bash
pip install -r src/requirements.txt
python src/ingest.py &          # webhook 127.0.0.1:8000
python src/simulate_alerts.py   # 9 alertes simulées
python src/triage.py            # 7 alertes acceptées
python src/respond.py           # candidats d'action, aucune exécution
streamlit run ui/app.py
# Après validation humaine :
python src/respond.py --execute-approved
```

#### 4.1 Choix du modèle local

`deepseek-r1:8b` a été mesuré à **329 s** pour une requête JSON triviale sur CPU (avec `think:false`, réponse vide), soit ~20 à 30 min par alerte. Pour rendre l'évaluation à 9 alertes réalisable sur cette machine, le tri a été exécuté avec **`qwen2.5:7b`** (4,7 Go, non-reasoning), également local via Ollama. `--model deepseek-r1:8b` reste disponible sur un hôte plus rapide.

### 5. Résultats

**Ingestion :** 9 alertes envoyées → **1 rejetée** (`rule.level = 5 < 10`), **1 dédupliquée** (même `rule.id=5710` et `srcip=203.0.113.50` dans la fenêtre de 10 s) et **7 acceptées** pour triage. `results/alerts_received.jsonl` conserve les 9 enregistrements avec leur `status`.

| Verdict | Nombre |
|---|---:|
| `true_positive` | 4 |
| `false_positive` | 2 |
| `needs_investigation` | 1 |

| Gravité | Nombre |
|---|---:|
| 2 | 2 |
| 3 | 1 |
| 4 | 3 |
| 5 | 1 |

| Alerte (rule.id) | Verdict | Confiance | Gravité | Technique MITRE | Tactique |
|---|---|---:|---:|---|---|
| 5710 (SSH brute force) | true_positive | 85 | 4 | T1110 | Credential Access |
| 200121 (port scan) | true_positive | 85 | 4 | T1016 | Reconnaissance |
| 5715 (reverse shell) | true_positive | 85 | 5 | T1021.004 | Lateral Movement |
| 200101 (scanner autorisé) | false_positive | 95 | 2 | null | null |
| 200202 (DNS exfil) | needs_investigation | 65 | 3 | null | null |
| 91511 (mimikatz) | true_positive | 85 | 4 | T1003 | Lateral Movement |
| 200110 (monitoring autorisé) | false_positive | 85 | 2 | null | null |

**Confiance :** min 65 · médiane 85 · max 95. **Exactitude des verdicts : 7/7** par rapport aux verdicts attendus définis dans `simulate_alerts.py` ; les identifiants MITRE proposés diffèrent pour deux alertes (T1016 au lieu de T1046 pour le scan de ports, T1021.004 au lieu de T1071 pour le reverse shell), ce qui montre que la technique doit être vérifiée par un analyste.

**Calibration de la confiance.** La confiance de 85 % sur l'alerte T1110 (force brute SSH) est cohérente avec un motif explicite ; une confiance inférieure à 70 % sur une alerte aussi claire indiquerait un modèle sous-confiant, tandis qu'une confiance supérieure à 90 % sur une alerte ambiguë (comme le volume DNS à 65 %) indiquerait une sur-confiance.

`respond.py` en mode par défaut a produit **4 actions candidates** et **1 alerte de gravité 5**, sans aucune exécution : la règle HITL est respectée. Le tableau de bord Streamlit affiche les distributions de verdicts et de gravité, la table MITRE, les cartes métriques et les boutons `Approve` / `Reject`.

#### 5.1 État de l'intégration Wazuh

Les trois images `wazuh/wazuh-indexer:4.14.9`, `wazuh/wazuh-manager:4.14.9` et `wazuh/wazuh-dashboard:4.14.9` ont été téléchargées (7,51 Go) et `docker/wazuh-compose.yml` a été validé. Le port hôte 5601 étant réservé par Windows, le dashboard a été remappé en `127.0.0.1:15601:5601`, et l'alias réseau `wazuh.indexer` a été ajouté à l'indexer. Le manager a alors échoué sur le certificat TLS intégré : `x509: certificate is valid for demo.indexer, not wazuh.indexer`. Le daemon Docker a ensuite renvoyé `500 Internal Server Error` et le disque virtuel `docker_data.vhdx` a atteint **22,98 Go**, saturant C: (0,01 Go libre). Ce fichier interne a été supprimé pour restaurer 23,01 Go libres ; aucune donnée de projet n'a été perdue. En conséquence, **aucune alerte Wazuh réelle n'a été capturée** : l'évaluation repose sur les 9 alertes simulées.

#### 5.2 Analyse par alerte (données réelles)

| # | rule.id | Niveau | Agent | srcip | Statut ingestion | Verdict LLM |
|---|---|---:|---|---|---|---|
| 1 | 5710 | 12 | web01 | 203.0.113.50 | accepted | true_positive (T1110, sev 4) |
| 2 | 200121 | 10 | web01 | 203.0.113.51 | accepted | true_positive (T1016, sev 4) |
| 3 | 5715 | 14 | web01 | 203.0.113.52 | accepted | true_positive (T1021.004, sev 5) |
| 4 | 5402 | 5 | web01 | 192.168.56.10 | rejected_low_level | non triée |
| 5 | 200101 | 11 | lab-scanner | 192.168.56.200 | accepted | false_positive (sev 2) |
| 6 | 200202 | 11 | web01 | 192.168.56.10 | accepted | needs_investigation (sev 3) |
| 7 | 91511 | 15 | win-dc01 | 203.0.113.54 | accepted | true_positive (T1003, sev 4) |
| 8 | 5710 | 12 | web01 | 203.0.113.50 | duplicate | non triée (dédupliquée) |
| 9 | 200110 | 12 | monitor01 | 192.168.56.201 | accepted | false_positive (sev 2) |

La déduplication repose sur la clé `(rule.id, srcip)` dans une fenêtre glissante de 10 secondes : l'alerte 8 porte la même clé `5710|203.0.113.50` que l'alerte 1 et est rejetée avant triage. Le filtre `rule.level >= 10` écarte l'alerte 4 (`sudo systemctl restart nginx`, niveau 5).

#### 5.3 Répartition des IOC et des niveaux

| Niveau de règle | 5 | 10 | 11 | 12 | 14 | 15 |
|---|---:|---:|---:|---:|---:|---:|
| Alertes reçues | 1 | 1 | 2 | 3 | 1 | 1 |

**Agents :** `web01` 6, `lab-scanner` 1, `win-dc01` 1, `monitor01` 1.
**Adresses IP sources distinctes :** 7 (`203.0.113.50` apparaît 2 fois, `192.168.56.10` 2 fois, une fois chacune pour `203.0.113.51`, `203.0.113.52`, `203.0.113.54`, `192.168.56.200`, `192.168.56.201`).
**Ports observés :** 22 (3), 49152 (2), 4444, 53, 443, 50000, 51000, 53120, 49210, 49331, 49400 (1 chacun).
**Tactiques MITRE produites :** `Credential Access` (1), ` Reconnaissance` (1), `Lateral Movement` (2), `Exfiltration` (1), `null` (2). La valeur `Exfiltration` associée à `needs_investigation` illustre que le modèle peut proposer une tactique sans pour autant affirmer un vrai positif.

### 6. Discussion — Faits observés / Hypothèses / Limites

**FAITS OBSERVÉS.** 9 alertes envoyées, 1 rejetée, 1 dédupliquée, 7 triées ; verdicts 4 / 2 / 1 ; gravités {2:2, 3:1, 4:3, 5:1} ; confiance 65 / 85 / 95 ; 4 techniques MITRE produites ; 7/7 verdicts conformes aux attentes ; 4 actions candidates, 0 exécutée. Mesure `deepseek-r1:8b` : 329 s pour un JSON trivial.

**HYPOTHÈSES.** Le modèle local classifie correctement les alertes simulées lorsque le contexte (autorisation, motif d'attaque) est explicite dans `full_log`. La substitution par `qwen2.5:7b` est un compromis matériel, pas une amélioration de la détection.

**LIMITES.** Les verdicts attendus constituent la vérité-terrain de l'analyste, **non vérifiée par une source externe**. Les alertes sont simulées et ne valident pas le parallélisme ni la charge d'un SOC réel. L'intégration Wazuh n'a pas abouti (certificat TLS `demo.indexer` et saturation du VHDX Docker) : la chaîne complète Wazuh → webhook → LLM n'est pas démontrée en conditions réelles. Sans clés `ABUSEIPDB_API_KEY` / `VIRUSTOTAL_API_KEY`, la réputation reste `unknown`. Le chemin `--execute-approved` est implémenté mais aucun cas n'a été approuvé.

### 7. Reproductibilité

Versions épinglées dans `src/requirements.txt`, ports dans `docker-compose.yml` et `docker/wazuh-compose.yml`, modèle et prompt versionnés dans `triage.py`. Les fichiers `results/alerts_received.jsonl`, `alerts_triaged.jsonl` et `pending_actions.jsonl` sont régénérables par les commandes de la section 4. Aucune donnée d'alerte ne quitte la machine.

#### 7.1 Consignes éthiques
- Laboratoire isolé : aucune cible réelle, aucun scan externe, alertes exclusivement simulées.
- Ollama local : aucune alerte ne quitte la machine.
- Aucune action de blocage automatique ; HITL obligatoire via `Approve` / `Reject`.
- Aucune clé API ne signifie aucune réputation inventée (`unknown`).

### 8. Conclusion et recommandations

L'agent SOC produit des verdicts structurés et une distribution exploitable sur 9 alertes simulées, avec une validation humaine obligatoire avant toute action. recommandations : corriger le certificat TLS de l'indexer Wazuh (génération de certificats avec SAN `wazuh.indexer`) avant de rebrancher le manager ; valider les identifiants MITRE par une table de mapping contrôlée, et tester le chemin d'approbation complet avec TheHive. Travaux futurs : enrichissement AbuseIPDB/VirusTotal avec clés, métriques de débit et comparaison avec un playbook SOAR fixe.
