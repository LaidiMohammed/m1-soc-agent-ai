# Rapport Technique — SOC Agent AI
## Tri automatisé d'alertes Wazuh par LLM local avec validation humaine

**Équipe :** [à compléter] — **Encadrant :** [à compléter] — Date : 21/12/2026

---

### 1. Introduction et problématique

Un centre opérationnel de sécurité (SOC) reçoit un volume d'alertes supérieur à ce qu'une équipe L1 peut traiter manuellement. Le projet construit un **agent SOC** minimal : une alerte Wazuh est reçue par webhook, filtrée, enrichie, soumise à un LLM local qui rend un verdict JSON, puis présentée à un opérateur qui décide de l'action. Aucune action de blocage n'est automatique.

La problématique est de savoir si un LLM local peut produire un verdict exploitable (verdict, confiance, technique MITRE, gravité) sans faire sortir les données du laboratoire, tout en conservant un **contrôle humain obligatoire** sur les actions à risque.

### 2. État de l'art ciblé (théorie)

**Tri SOC et MITRE ATT&CK.** Le tri L1 classifie une alerte en vrai positif, faux positif ou cas à investiguer. La cartographie MITRE ATT&CK donne un vocabulaire commun des tactiques et techniques ; le modèle est ici invité à proposer un identifiant `Txxxx` comme hypothèse, pas comme vérité.

**SOAR vs Agent.** Un SOAR exécute un playbook fixe, déterministe : si l'alerte correspond à une règle, alors une action est jouée. Un **agent** décide de la prochaine étape à partir du contexte : il peut choisir de demander plus d'informations, de classer en faux positif ou de recommander une action. La différence essentielle est donc le *pouvoir de décision sur la suite du traitement*, pas la simple automatisation.

**Human-in-the-loop (HITL).** Pour toute action à risque (blocage d'IP, isolation d'hôte, création de cas), un opérateur doit valider explicitement. Le labo applique cette règle : l'interface Streamlit expose `Approve` / `Reject`, et `respond.py --execute-approved` ne traite que les décisions enregistrées.

**LLM local et confidentialité.** Ollama exécute `deepseek-r1:8b` sur la machine : aucune alerte n'est envoyée à un service externe. Le coût est une inférence CPU lente, incompatible avec un SOC de production à haut débit, mais acceptable pour un laboratoire pédagogique.

### 3. Données et environnement

| Composant | Version / référence | Rôle |
|---|---|---|
| Wazuh | 4.14.9 (manager, indexer, dashboard) | collecte et règles d'alerte |
| n8n | n8nio/n8n:latest | orchestration webhook (Compose validé) |
| TheHive / Cortex | strangebee/thehive:5 / cortex:latest | gestion de cas et analyse |
| Ollama | deepseek-r1:8b, http://127.0.0.1:11434 | verdict JSON local |
| Python | 3.12.10 — Flask 3.1.3, requests 2.31.0, pandas 3.1.2, Streamlit 1.68.0 | pipeline et tableau de bord |
| Matériel | HP EliteBook R7 5850U, 16 Go RAM | exécution locale |

L'alerte de test est **simulée** : elle n'est issue d'aucun système réel. Le champ `srcip` utilise l'adresse privée `192.168.56.100` du réseau de laboratoire.

### 4. Méthodologie — 40 % théorie / 60 % pratique

| Phase | Nature | Poids | Contenu |
|---|---|---:|---|
| Tri SOC, MITRE ATT&CK, HITL, Agent vs SOAR | Théorie | 40 % | Concepts et limites |
| `ingest.py` | Pratique | 15 % | Webhook Flask, déduplication 10 s, filtre `rule.level >= 10` |
| `enrich.py` | Pratique | 15 % | IOC IP/hash/domaines, réputation ou `unknown` |
| `triage.py` | Pratique | 15 % | Prompt Ollama, JSON strict, retry unique |
| `respond.py` + `ui/app.py` | Pratique | 15 % | Candidats d'action, Approve/Reject, cas TheHive |

Commandes exactes :

```bash
pip install -r src/requirements.txt
docker compose config --quiet
python src/ingest.py                  # webhook 127.0.0.1:8000
curl -X POST http://127.0.0.1:8000/webhook/wazuh \
  -H "Content-Type: application/json" \
  -d '{"rule":{"level":12,"description":"SSH brute force"},"agent":{"name":"web01"},"data":{"srcip":"192.168.56.100"}}'
python src/enrich.py
python src/triage.py
python src/respond.py
streamlit run ui/app.py
# Après validation humaine :
python src/respond.py --execute-approved
```

#### 4.1 Détail des flux JSONL

`alerts_received.jsonl` contient `received_at` (UTC), `level` et l'objet
`alert` complet. `alerts_enriched.jsonl` ajoute `iocs` (listes `ips`, `hashes`,
`domains`) et les champs `ip_reputation` / `hash_reputation`. `alerts_triaged.jsonl`
ajoute `verdict`, `confidence`, `mitre_technique`, `why`, `recommended_action`
et `severity`. `pending_actions.jsonl` contient les candidats d'action avec un
`block_id` formé de l'horodatage et du nom d'agent. `approvals.jsonl`, écrit par
l'interface, contient `block_id`, `decision` et `decided_at`.

Le webhook applique une fenêtre glissante de 10 secondes sur la représentation
JSON triée de l'alerte : une alerte identique reçue dans la fenêtre est
comptée comme doublon et n'est pas stockée. Le filtre `rule.level >= 10` est
appliqué avant la déduplication.

### 5. Résultats

Trois requêtes ont été envoyées au webhook : une alerte `rule.level = 12` stockée, une alerte de niveau 5 rejetée (`level 5 < 10`) et une copie identique de la première rejetée comme doublon dans la fenêtre de 10 secondes. Le fichier `results/alerts_received.jsonl` contient donc **1 enregistrement**.

L'enrichissement extrait un IOC IPv4 (`192.168.56.100`), aucun hash ni domaine. Aucune clé `ABUSEIPDB_API_KEY` ni `VIRUSTOTAL_API_KEY` n'étant configurée, la réputation est écrite **`unknown`** — aucune valeur n'est inventée.

Le triage Ollama a produit un verdict valide du premier essai :

| Champ | Valeur observée |
|---|---|
| `verdict` | `true_positive` |
| `confidence` | 60 |
| `mitre_technique` | `T1110` (Brute Force) |
| `severity` | 4 |
| `why` | « Multiple failed SSH login attempts from a single source IP indicate a brute force attack. » |
| `recommended_action` | « Block the source IP and reset the SSH service to prevent further brute force attempts. » |

`respond.py` en mode par défaut a produit **1 action candidate** et **0 alerte de gravité 5** ; aucune action n'a été exécutée, conformément à la règle HITL. Le tableau de bord Streamlit affiche les métriques (total, vrais positifs, faux positifs, approbations en attente) et les boutons d'approbation.

#### 5.1 Verdict JSON complet (extrait réel)

```json
{"received_at":"2026-12-21T09:23:39","level":12,"agent":"web01",
 "iocs":{"ips":["192.168.56.100"],"hashes":[],"domains":[]},
 "verdict":"true_positive","confidence":60,"mitre_technique":"T1110",
 "why":"Multiple failed SSH login attempts from a single source IP indicate a brute force attack.",
 "recommended_action":"Block the source IP and reset the SSH service to prevent further brute force attempts.",
 "severity":4}
```

#### 5.2 État du déploiement Docker observé

La configuration Compose est valide (`docker compose config --quiet`). Le
téléchargement de l'image `n8nio/n8n:latest` a réussi. Le premier lancement a
échoué car Windows réserve le port hôte 5678 (« *bind: An attempt was made to
access a socket in a way forbidden by its access permissions* »). Après
modification du mappage en `127.0.0.1:15678:5678`, le conteneur
`m1-soc-agent-ai-n8n-1` est démarré (`Up 127.0.0.1:15678->5678/tcp`). Les images
Wazuh 4.14.9, TheHive 5 et Cortex n'ont pas été téléchargées : avec moins de
10 Go libres, l'extraction de la pile complète dépasserait la capacité du disque.
Le pipeline Python a donc été validé avec l'alerte simulée et l'instance n8n.

### 6. Discussion — Faits observés / Hypothèses / Limites

**FAITS OBSERVÉS.** 3 requêtes webhook : 1 stockée, 1 rejetée pour niveau insuffisant, 1 dédupliquée. 1 IOC IPv4, réputation `unknown`. Verdict `true_positive`, confiance 60, technique `T1110`, gravité 4. 1 action candidate, 0 exécutée. Toutes ces valeurs proviennent des fichiers `results/*.jsonl`.

**HYPOTHÈSES.** La technique `T1110` proposée par le LLM correspond plausiblement à une tentative de force brute SSH décrite dans l'alerte simulée. La confiance de 60 reflète une incertitude modérée du modèle. Ces éléments restent des hypothèses d'analyse.

**LIMITES.** Un seul échantillon simulé ne permet aucune mesure statistique (taux de détection, taux de faux positifs). Le LLM local met plusieurs minutes par verdict sur CPU. Le catalogue MITRE proposé par le modèle n'est pas validé automatiquement. La pile Wazuh/TheHive complète n'a pas été démarrée : le fichier Compose est valide (`docker compose config --quiet`) mais l'extraction des images dépasserait l'espace disque disponible ; le pipeline Python a donc été validé sur alerte simulée. Enfin, aucune action n'a été approuvée : le chemin `--execute-approved` est implémenté mais non testé sur un cas réel.

#### 6.1 Pourquoi le HITL est obligatoire

Le verdict du LLM recommande explicitement de bloquer l'IP source et de redémarrer le service SSH. Ces actions auraient un impact opérationnel réel si elles étaient exécutées automatiquement : une erreur de classification pourrait couper un service légitime. Le pipeline sépare donc la **décision** (verdict JSON) de l'**exécution** : `respond.py` sans argument ne produit qu'un candidat, et l'exécution ne lit que les décisions `approve` enregistrées par l'interface Streamlit. Cette séparation est la traduction technique du principe HITL.

#### 6.2 Agent contre SOAR

Un SOAR appliquerait ici une règle fixe du type « si niveau >= 10 et IP externe, alors bloquer ». L'agent, lui, peut classer l'alerte en faux positif, demander une investigation ou recommander une action, avec une justification en langage naturel. La souplesse décisionnelle a un coût : le verdict dépend du modèle, de son prompt et de sa confiance, ce qui impose une traçabilité (verdict, `why`, `recommended_action`) et une validation humaine.

### 7. Reproductibilité

Versions épinglées dans `src/requirements.txt`, images et ports dans `docker-compose.yml`, seed non nécessaire (alerte simulée déterministe). Les chemins de données sont `results/alerts_received.jsonl`, `alerts_enriched.jsonl`, `alerts_triaged.jsonl`, `pending_actions.jsonl` et `approvals.jsonl` (créé par l'UI).

### 8. Conclusion et recommandations

Le pipeline démontre qu'un agent SOC local peut produire un verdict structuré et laisser la décision finale à un opérateur. recommandations : enrichir la liste d'alertes simulées pour mesurer la qualité du tri, tester le chemin d'approbation complet avec TheHive, et ajouter une validation automatique des identifiants MITRE. Travaux futurs : orchestration n8n effective, métriques de débit et comparaison avec un playbook SOAR fixe.
