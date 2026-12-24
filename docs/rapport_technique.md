<p><img src="assets/logo-univ-oran1.jpg" width="130" alt="Université Oran 1"></p>

# Rapport Technique — SOC Agent AI
## Agent SOC de réponse aux alertes : agents réflexe, à modèle et LLM comparés sur UNSW-NB15

**Équipe :** Laidi Mohammed (monôme) — **Module :** Intelligence artificielle pour la cybersécurité — **Promotion :** Master 1 Sécurité Informatique, Université Oran 1 — Date : 23/12/2026

---

### 1. Problématique

Peut-on concevoir un agent de réponse SOC qui choisisse des actions graduées (ignorer,
surveiller, bloquer une source, isoler un hôte, escalader) sur des flux réseau **non
étiquetés**, avec une mesure de performance explicite, et comparer trois architectures
d'agent (réflexe simple, fondé sur un modèle, LLM local) sur la même séquence ? La question
secondaire est le compromis coût / latence / qualité de ces trois approches.

### 2. État de l'art ciblé (théorie)

**Tri SOC et MITRE ATT&CK.** Le tri L1 classifie une alerte en vrai positif, faux positif ou
cas à investiguer. La cartographie MITRE ATT&CK fournit un vocabulaire commun des tactiques
et techniques ; un modèle propose un identifiant `Txxxx` comme **hypothèse**, pas comme vérité.

**Agent contre SOAR.** Un SOAR exécute un playbook fixe et déterministe ; un **agent** décide
de la prochaine étape selon le contexte perçu. La différence est le pouvoir de décision sur
la suite du traitement.

**Human-in-the-loop (HITL).** Toute action à risque (blocage, isolation, création de cas)
exige une validation explicite : l'interface expose `Approve` / `Reject`, et
`respond.py --execute-approved` ne traite que les décisions enregistrées.

**Domaines de l'IA concernés et histoire.** Le travail traverse quatre grands domaines :
les **systèmes symboliques** (agent réflexe à règles), les **agents fondés sur un modèle**
(état interne du monde), l'**apprentissage automatique** (le LLM est un modèle génératif) et
l'**IA agentique** avec supervision humaine. Historiquement : systèmes experts des années
1970-80 (MYCIN), détection d'intrusion par ML sur KDD'99 puis NSL-KDD, création d'UNSW-NB15
en 2015 (Nour Moustafa et Jill Slay, UNSW Canberra) pour corriger les biais des jeux KDD,
montée du deep learning pour les IDS, puis agents LLM (2022+) avec outils et HITL. Ce projet
se situe à l'intersection « agents classiques vs agent génératif » sur des données réseau
réelles de recherche.

### 3. Environnement et ressources

| Ressource | Origine / URL | Date d'accès | Version | Licence | Limites |
|---|---|---|---|---|---|
| UNSW-NB15 | https://huggingface.co/datasets/Mouwiya/UNSW-NB15 (miroir de l'original UNSW Canberra) | 22/12/2026 | 2 280 090 enregistrements, 49 features officielles (NUSW-NB15_features.csv) | recherche académique uniquement | miroir tiers ; colonnes nommées d'après la description officielle |
| Ollama | http://127.0.0.1:11434 | 22/12/2026 | qwen2.5:3b (1,8 Go) ; qwen2.5:7b et deepseek-r1:8b disponibles | modèles open weights | inférence CPU lente |
| Python | python.org | 22/12/2026 | 3.12.10 | PSF | — |
| pandas / requests / Flask / Streamlit | PyPI | 22/12/2026 | 3.1.2 / 2.31.0 / 3.1.3 / 1.68.0 | BSD / Apache-2.0 | dashboard local |
| datasets (préparation) | PyPI | 22/12/2026 | 5.2.0 | Apache-2.0 | uniquement pour télécharger UNSW |
| Matériel | HP EliteBook | 22/12/2026 | R7 5850U, 16 Go RAM | — | CPU uniquement |

Aucune clé API n'est nécessaire : le LLM est servi par l'API HTTP locale d'Ollama.

### 4. Méthodologie

**Formalisation (PEAS).**
- *Environnement* : séquence de flux UNSW-NB15 triée chronologiquement (`Stime`), rejouée de
  façon déterministe (2 000 flux) ; partiellement observable, séquentiel, dynamique.
- *Percepts* : un flux à la fois (adresses, ports, protocole, service, état, compteurs
  `ct_*`, octets, paquets, TTL, horodatage). Les colonnes `attack_cat` et `Label` ne sont
  **jamais** fournies aux agents (évaluation seule, aucune fuite de label ; aucun
  entraînement donc pas de découpage train/validation/test).
- *Actions* : `ignore`, `monitor`, `block_src`, `isolate_host`, `escalate` (journalisées,
  jamais réellement exécutées).
- *Mesure de performance* : utilité = −Σ coût avec la matrice justifiée ci-dessous.

| Action | Attaque | Normal | Justification |
|---|---:|---:|---|
| ignore | 10,0 | 0,0 | rater une attaque est le pire cas |
| monitor | 4,0 | 0,2 | surveillance peu coûteuse mais lente |
| block_src | 1,0 | 3,0 | efficace, mais perturbe une source légitime |
| isolate_host | 2,0 | 6,0 | efficace, mais coupe tout un hôte normal |
| escalate | 3,0 | 2,0 | analyste humain, coût en temps |

**Trois agents sur la même séquence.**
1. `reflex` : règles condition → action, sans mémoire.
2. `model` : état par `srcip` (compteur, ports distincts, fenêtre de 20 flux suspects).
3. `llm` : état résumé en texte → JSON strict via l'API Ollama.

**Gestion du LLM.** Prompt système : *« You are a SOC triage agent... choose exactly one
action from ignore, monitor, block_src, isolate_host, escalate... Reply with strict JSON
only: {"action": ..., "justification": ...} »*. Sortie validée (action dans l'ensemble,
justification non vide) ; réponse invalide → repli `monitor` ; appels limités (heuristique
suspecte, cooldown 3 flux par source, cache d'état, budget 40) ; latence mesurée à chaque
appel. Coût monétaire : 0 (inférence locale) ; coût réel = latence CPU.

**Protocole HITL.** Une approbation est enregistrée dans `results/approvals.jsonl`, puis
`respond.py --execute-approved` est exécuté et sa sortie journalisée.

### 5. Expérimentations

```bash
python src/prepare_unsw.py --rows 20000            # une fois (téléchargement UNSW)
python src/unsw_replay.py --csv data/unsw/unsw_nb15_slice_20k.csv --limit 5
python src/evaluate.py --csv data/unsw/unsw_nb15_slice_20k.csv --limit 2000 --agents reflex,model,llm --max-llm-calls 40
python src/respond.py --execute-approved
```
Tous les agents voient exactement la même séquence de 2 000 flux (56 attaques, 1 944
normaux). Le LLM utilisé est `qwen2.5:3b` (température 0).

### 6. Résultats

| Agent | Utilité | Coût moyen | Attaques ignorées | Normaux bloqués | Actions |
|---|---:|---:|---:|---:|---|
| `reflex` | **−543,8** | 0,2719 | 50 | 0 | ignore 1895, monitor 105 |
| `model` | −5563,6 | 2,7818 | 7 | **1778** | ignore 100, monitor 105, block_src 1795 |
| `llm` | −598,2 | 0,2991 | **10** | 0 | ignore 383, monitor 1617 |

- **Matrice action/réalité** (extraits) : `model` → block_src sur 1 778 normaux et 17 attaques ;
  `llm` → monitor sur 46 attaques et 1 571 normaux ; `reflex` → ignore sur 50 attaques.
- **LLM** : 40 appels, 194 hits de cache, **0 réponse invalide** (0 %), latence moyenne
  **5 451,0 ms**, max 12 421,6 ms, totale 218,0 s.
- **HITL** : `[respond] executed 1 approved action(s); no blocking performed` ; cas local créé
  dans `results/thehive_cases.jsonl` (`web01 - T1110`), journal `results/respond_execute_approved.log`.

#### 6.1 Matrices action / réalité (logs de décision)
| Agent | Action | Normal (0) | Attaque (1) |
|---|---|---:|---:|
| `reflex` | ignore | 1845 | 50 |
| `reflex` | monitor | 99 | 6 |
| `model` | block_src | 1778 | 17 |
| `model` | monitor | 73 | 32 |
| `model` | ignore | 93 | 7 |
| `llm` | monitor | 1571 | 46 |
| `llm` | ignore | 373 | 10 |

#### 6.2 Sources les plus bloquées par `model`
| srcip | Flux bloqués |
|---|---:|
| 59.166.0.0 | 205 |
| 59.166.0.5 | 201 |
| 59.166.0.3 | 200 |
| 59.166.0.8 | 189 |
| 59.166.0.7 | 176 |

Ces adresses émettent majoritairement des flux étiquetés **normaux** dans UNSW-NB15 : le
sur-blocage vient de compteurs par source qui ne distinguent pas un serveur actif d'un
attaquant.

#### 6.3 Exemple de justification LLM (réponse réelle, en cache)
> « Suspicious HTTP traffic with multiple distinct destination ports and recent suspicious activity. »
> (`qwen2.5:3b`, extrait de `results/agents/decisions_llm.csv`)

#### 6.4 Trois tranches de 2 000 flux (petit échantillon)
| Tranche (offset) | reflex | model | llm |
|---|---:|---:|---:|
| 0 | −543,8 | −5 563,6 | −598,2 |
| 2 000 | −922,6 | −5 597,0 | −769,0 |
| 4 000 | −1 020,2 | −5 482,0 | −904,8 |
| **Moyenne** | **−828,87** | **−5 547,53** | **−757,33** |
| **Étendue** | 476,4 | 115,0 | 306,6 |

Trois tranches d'un seul export, sans intervalle de confiance : échantillon réduit.
Le classement varie selon la tranche : le réflexe gagne en tranche 0 (−543,8 vs −598,2
pour le LLM), le LLM gagne sur les tranches 2 000 et 4 000 ; en moyenne
LLM (−757,33) > réflexe (−828,87) > modèle (−5 547,53)
(`results/agents_slices/slices_summary.json`).

### 7. Discussion : faits, hypothèses, limites, erreurs possibles

**FAITS OBSERVÉS.** Sur 2 000 flux : utilités −543,8 / −5563,6 / −598,2 ; `model` bloque
1 778 flux normaux ; `llm` n'ignore que 10 attaques (contre 50 pour `reflex`) ; LLM 40
appels, 0 invalide, 5,5 s de latence moyenne ; 1 action approuvée exécutée en mode local.

**Analyse des erreurs coûteuses.** `model` : 1 778 faux blocages × 3 = 5 334 points (96 %
de son coût) ; ses seuils (8 suspects/20, 5 ports) sont trop bas face à des sources
légitimes très actives. `reflex` : 50 attaques ignorées × 10 = 500 points (92 %). `llm` :
10 attaques ignorées (100) + 46 attaques surveillées (184) + 1 571 normaux surveillés (314,2).

**Compromis coût / latence / qualité.** `reflex` gagne l'utilité brute sur cette séquence ;
`llm` améliore la détection des attaques (+40 attaques non ignorées) pour +54,4 de coût et
218 s de latence ; `model` doit être recalibré. Le LLM ne peut pas traiter chaque flux à
haut débit : fenêtrage et cache sont indispensables.

**HYPOTHÈSES.** La matrice de coût reflète un SOC réel ; les labels UNSW-NB15 sont une
vérité-terrain raisonnable ; la séquence est représentative.

**LIMITES.** Trois tranches de 2 000 flux (échantillon réduit), sans intervalle de confiance ;
coût matriciel choisi a priori ; verdicts LLM non contrôlés par un analyste ; `llm` limité à
40 appels (reste en `monitor`). Côté Wazuh : la pile 4.14.9 a été téléchargée, le correctif
SAN appliqué (`c00b38a`) et l'index de sécurité initialisé, mais les redémarrages du moteur
Docker ont empêché la capture d'une alerte réelle ; **le pipeline évalué n'utilise pas
Wazuh**, il rejoue UNSW-NB15.

**ERREURS POSSIBLES.** Sensibilité au coût matriciel (un coût de blocage plus faible
changerait le classement) ; variabilité du LLM malgré température 0 ; labels UNSW
possiblement bruités ; le cache peut favoriser l'agent LLM sur cette séquence.

### 8. Recommandations

Recalibrer `model` (seuils plus élevés, décroissance temporelle) ; répéter l'expérience sur
plusieurs séquences avec intervalles de confiance ; intégrer le coût de latence dans la
matrice ; faire valider les verdicts LLM par un analyste ; étendre le HITL à un cas TheHive
réel si l'infrastructure est disponible.

### 9. Reproductibilité

Versions épinglées dans `src/requirements.txt` ; données UNSW téléchargées depuis le miroir HF
avec `src/prepare_unsw.py` ; `src/evaluate.py --limit 2000` régénère
`results/agents/summary.json` et les `decisions_*.csv` ; modèle et prompt versionnés dans
`src/agents.py` (`SYSTEM_PROMPT`) ; sortie du HITL dans `results/respond_execute_approved.log`.

### 10. Éthique

- Données : flux de recherche UNSW-NB15 (aucune donnée personnelle réelle), alertes simulées
  pour la démo legacy (pas de logs de production).
- LLM : Ollama local, aucun envoi cloud.
- HITL : toute action passe par validation humaine ; aucune action de blocage exécutée.
- Wazuh : config validée, non exploité sur système réel.
