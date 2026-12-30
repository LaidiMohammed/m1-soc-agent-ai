# Rapport Technique — SOC Agent AI
## Agent SOC de réponse aux alertes : agents réflexe, à modèle et LLM comparés sur UNSW-NB15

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

<svg viewBox="0 0 760 262" width="100%" height="auto" font-family="Segoe UI, Arial, sans-serif" role="img" aria-label="Architecture des agents SOC">
<defs><marker id="as" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6 Z" fill="#00695c"/></marker></defs>
<g text-anchor="middle">
<rect x="10" y="84" width="150" height="62" rx="10" fill="#e0f2f1" stroke="#00695c"/><text x="85" y="106" font-size="13" font-weight="bold" fill="#004d40">Environnement</text><text x="85" y="124" font-size="11" fill="#37474f">UNSW-NB15 rejoué</text><text x="85" y="139" font-size="11" fill="#37474f">percepts = flux</text>
<rect x="200" y="12" width="210" height="48" rx="10" fill="#e0f2f1" stroke="#00695c"/><text x="305" y="33" font-size="13" font-weight="bold" fill="#004d40">ReflexAgent</text><text x="305" y="51" font-size="11" fill="#37474f">règles · sans mémoire</text>
<rect x="200" y="84" width="210" height="48" rx="10" fill="#00695c" stroke="#00695c"/><text x="305" y="105" font-size="13" font-weight="bold" fill="#ffffff">ModelBasedAgent</text><text x="305" y="123" font-size="11" fill="#b2dfdb">état par source · seuils</text>
<rect x="200" y="156" width="210" height="48" rx="10" fill="#e0f2f1" stroke="#00695c"/><text x="305" y="177" font-size="13" font-weight="bold" fill="#004d40">LLMAgent</text><text x="305" y="195" font-size="11" fill="#37474f">Ollama qwen2.5:3b · cache + budget</text>
<rect x="450" y="84" width="150" height="62" rx="10" fill="#00695c" stroke="#00695c"/><text x="525" y="106" font-size="13" font-weight="bold" fill="#ffffff">Actions</text><text x="525" y="124" font-size="11" fill="#b2dfdb">ignore · monitor · block</text><text x="525" y="139" font-size="11" fill="#b2dfdb">isolate · escalate</text>
<rect x="635" y="84" width="115" height="62" rx="10" fill="#e0f2f1" stroke="#00695c"/><text x="692" y="106" font-size="13" font-weight="bold" fill="#004d40">Score coût</text><text x="692" y="124" font-size="11" fill="#37474f">utilité = −Σ coût</text><text x="692" y="139" font-size="11" fill="#37474f">labels : éval. only</text>
<rect x="10" y="228" width="740" height="26" rx="8" fill="#fff3e0" stroke="#ef6c00"/><text x="380" y="246" font-size="12" font-weight="bold" fill="#e65100">Validation humaine (HITL) — aucune action automatique</text>
</g>
<g stroke="#00695c" stroke-width="1.5" fill="none">
<path d="M160 115 H180 V36 H198" marker-end="url(#as)"/><path d="M160 115 H198" marker-end="url(#as)"/><path d="M160 115 H180 V180 H198" marker-end="url(#as)"/>
<path d="M410 36 H430 V100 H448" marker-end="url(#as)"/><path d="M410 108 H448" marker-end="url(#as)"/><path d="M410 180 H430 V130 H448" marker-end="url(#as)"/>
<path d="M600 115 H633" marker-end="url(#as)"/>
<path d="M525 146 V226" marker-end="url(#as)"/>
</g>
<path d="M255 156 V134" stroke="#00695c" stroke-width="1.3" stroke-dasharray="4 3" fill="none" marker-end="url(#as)"/>
<text x="263" y="150" font-size="10" fill="#00695c">summary() : résumé d'état</text>
</svg>

*Figure 1 — Architecture des trois agents : mêmes percepts, trois mécanismes de décision, mêmes actions journalisées ; les labels ne servent qu'au score. L'agent LLM réutilise le modèle d'état pour résumer le contexte (lien pointillé).*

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

**Connexion IA/LLM, environnement et outils.** L'agent LLM (`src/agents.py`, classe
`LLMAgent`) parle à un serveur **Ollama local** via le client minimal `src/llm_client.py` :
`POST http://127.0.0.1:11434/api/chat` (base surchargeable par la variable d'environnement
`OLLAMA_BASE_URL`, défaut boucle locale), corps `{model, messages:[system,user],
stream:false, format:"json", options:{temperature:0, num_predict:120}}`, délai 180 s,
latence mesurée à chaque appel, toute erreur → repli `monitor` compté. Aucune clé API,
aucun envoi cloud : inférence 100 % locale sur CPU.

| Modèle (`ollama list`) | Taille | Rôle dans le projet | Mesure associée |
|---|---|---|---|
| `qwen2.5:3b` | 1,9 Go | évaluation UNSW des agents | 40 appels par tranche, 0 invalide ; latence moyenne tranche 0 (run de référence du 22/12) : 5 451,0 ms |
| `qwen2.5:7b` | 4,7 Go | triage des 7 alertes simulées (`src/triage.py`) | verdicts 7/7 conformes aux attendus |
| `deepseek-r1:8b` | 5,2 Go | testé en raisonnement, écarté pour l'évaluation | **329 s** pour un JSON trivial sur CPU (mesuré) |

La **CLI Ollama** (`ollama serve` pour démarrer le serveur local, `ollama list`/`pull`
pour gérer les modèles, Figure 2) et **l'API HTTP** ci-dessus sont deux usages du même
serveur local : la CLI administre, l'API sert le runtime. **Environnement de
développement** (à ne pas confondre avec le runtime) : le code et les tests ont été
écrits avec un assistant de code local (OpenCode) piloté par l'étudiant ; le projet livré
est autonome (Python + API Ollama locale) et ne dépend pas de cet outil à l'exécution.
Un serveur **MCP lecture seule** du workspace (dossier `mcp-workspace-server/` sur la
machine de développement, configurations Claude Desktop / `.mcp.json`) a servi à la
relecture externe des fichiers pendant le développement ; il n'est pas utilisé par le
runtime SOC. Le code est versionné sur **GitHub en dépôt public**
(`LaidiMohammed/m1-soc-agent-ai`), sans aucun effet sur l'exécution locale.

<p><img src="assets/ollama_list.png" width="100%" alt="Capture du terminal ollama list"></p>

*Figure 2 — Capture du terminal `ollama list` (24/12/2026) : les trois modèles locaux
présents ; seul `qwen2.5:3b` sert à l'évaluation UNSW, `qwen2.5:7b` au triage, et
`deepseek-r1:8b` a été écarté après mesure de lenteur.*

### 6. Résultats

**Baselines triviales (reproductibles, `results/baselines/summary.json`).**

| Baseline | Décision constante | Utilité | Attaques ignorées | Coût moyen |
|---|---|---:|---:|---:|
| `always_monitor` | `monitor` sur 2 000 flux | −612,8 | 0 | 0,3064 |
| `always_ignore` | `ignore` sur 2 000 flux | −560,0 | 56 | 0,2800 |

Calcul vérifié par `python src/evaluate.py --csv data/unsw/unsw_nb15_slice_20k.csv --limit 2000 --agents always_monitor,always_ignore --outdir results/baselines` :
`always_monitor = −(56 × 4,0 + 1 944 × 0,2) = −612,8` ;
`always_ignore = −(56 × 10,0 + 1 944 × 0,0) = −560,0`.

| Agent | Utilité | Coût moyen | Attaques ignorées | Normaux bloqués | Actions |
|---|---:|---:|---:|---:|---|
| `always_ignore` (baseline) | −560,0 | 0,2800 | 56 | 0 | ignore 2000 |
| `always_monitor` (baseline) | −612,8 | 0,3064 | 0 | 0 | monitor 2000 |
| `reflex` | **−543,8** | 0,2719 | 50 | 0 | ignore 1895, monitor 105 |
| `model` | −5563,6 | 2,7818 | 7 | **1778** | ignore 100, monitor 105, block_src 1795 |
| `llm` | −598,2 | 0,2991 | **10** | 0 | ignore 383, monitor 1617 |

- **Matrice action/réalité** (extraits) : `model` → block_src sur 1 778 normaux et 17 attaques ;
  `llm` → monitor sur 46 attaques et 1 571 normaux ; `reflex` → ignore sur 50 attaques.
- **LLM** : 40 appels, 194 hits de cache, **0 réponse invalide** (0 %), latence moyenne
  **5 451,0 ms**, max 12 421,6 ms, totale 218,0 s.
- **HITL** : `[respond] executed 1 approved action(s); no blocking performed` ; cas local créé
  dans `results/thehive_cases.jsonl` (`web01 - T1110`), journal `results/respond_execute_approved.log`.

#### 6.1 Matrices action / réalité
Détail des matrices par agent reporté en **Annexe A** (tableau A.1), pour respecter la limite
de 6 pages hors annexes. Synthèse : `model` → block_src sur 1 778 normaux et 17 attaques ;
`llm` → monitor sur 46 attaques et 1 571 normaux ; `reflex` → ignore sur 50 attaques.

#### 6.2 Sources les plus bloquées par `model`
Détail en **Annexe A** (tableau A.2). Ces adresses émettent majoritairement des flux
étiquetés **normaux** dans UNSW-NB15 : le sur-blocage vient de compteurs par source qui ne
distinguent pas un serveur actif d'un attaquant.

#### 6.3 Exemple de justification LLM (réponse réelle, en cache)
> « Suspicious HTTP traffic with multiple distinct destination ports and recent suspicious activity. »
> (`qwen2.5:3b`, extrait de `results/agents/decisions_llm.csv`)

#### 6.4 Dix tranches de 2 000 flux (export complet de 20 000)
Tableau détaillé en **Annexe A** (tableau A.3) : `llm` −1038,02 > `reflex` −1337,74 > `model` −5487,32 (IC bootstrap à 95 %). | `llm` | **−1038,02** | [−1183,84 ; −889,28] | 882,4 |

Dix tranches d'un seul export de 20 000 flux (offsets 0 à 18 000), IC bootstrap à 95 %
sur la moyenne (graine 42, 10 000 rééchantillonnages, `src/aggregate_slices.py`).
Le LLM gagne sur 9 tranches sur 10 (le réflexe uniquement sur la tranche 0 :
−543,8 contre −598,2) ; en moyenne LLM (−1038,02) > réflexe (−1337,74) > modèle
(−5487,32), avec un recouvrement partiel des IC du LLM et du réflexe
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
218 s de latence ; `model` a été recalibré (voir ci-dessous). Le LLM ne peut pas traiter chaque flux à
haut débit : fenêtrage et cache sont indispensables.

**Comparaison aux baselines triviales (lecture critique).** Sur les 2 000 flux,
`always_monitor` donne −612,8 et `always_ignore` −560,0. Le `llm` (−598,2) est **presque
équivalent à « toujours surveiller »** : il émet 1 617 `monitor` sur 2 000 décisions
(80,9 %), n'ignore que 10 attaques contre 56 pour `always_ignore`, et ne bloque rien. Il
bat `always_monitor` de 14,6 points mais est **dépassé par la baseline `always_ignore`
(−560,0)** et par `reflex` (−543,8) sur cette tranche. Ce constat invite à ne pas sur-interpréter
le gain du LLM : son intérêt principal est de réduire les attaques ignorées (10 contre 50 pour
`reflex`, 0 pour `always_monitor`) au prix d'une latence de 218 s, pas de dépasser les
baselines en utilité brute. Sur les 10 tranches en revanche, le LLM obtient la meilleure
utilité moyenne (−1038,02 contre −1337,74 pour `reflex`), les tranches étant plus riches en
attaques que la tranche 0.

**Recalibration de `model` (avant/après, 10 tranches).** Seuils relevés par rapport à
l'agent d'origine (blocage : ≥14/20 flux suspects sur ≥10 ports au lieu de ≥8/20 sur
≥5 ; escalade ≥20 ports ; monitor ≥8 suspects récents), état suivi inchangé. Sur les
10 tranches de 2 000 flux : utilité moyenne **−5487,32 → −5025,08** (+462,24,
amélioration sur les 10 tranches), normaux bloqués **1696,4 → 1240,5** par tranche en
moyenne, attaques ignorées **8,1 → 17,2** par tranche (`results/model_recalibration.json`).
Le modèle reste le moins performant des trois agents malgré ce gain.

**HYPOTHÈSES.** La matrice de coût reflète un SOC réel ; les labels UNSW-NB15 sont une
vérité-terrain raisonnable ; la séquence est représentative.

**LIMITES.** Dix tranches de 2 000 flux couvrant l'export complet de 20 000 flux, avec
IC bootstrap en §6.4 (tranches d'un même export, non indépendantes d'autres trafics) ;
coût matriciel choisi a priori ; verdicts LLM non contrôlés par un analyste ; `llm` limité à
40 appels (reste en `monitor`). Côté Wazuh : la pile 4.14.9 a été téléchargée, le correctif
SAN appliqué (`c00b38a`) et l'index de sécurité initialisé, mais les redémarrages du moteur
Docker ont empêché la capture d'une alerte réelle ; **le pipeline évalué n'utilise pas
Wazuh**, il rejoue UNSW-NB15.

**ERREURS POSSIBLES.** Sensibilité au coût matriciel (un coût de blocage plus faible
changerait le classement) ; variabilité du LLM malgré température 0 ; labels UNSW
possiblement bruités ; le cache peut favoriser l'agent LLM sur cette séquence.

### 8. Recommandations

Ajouter une décroissance temporelle à `model` (les seuils relevés ont déjà été testés,
§7 : +462 d'utilité moyenne sans changer le classement) ; intégrer le coût de latence dans la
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

### 11. Mise à jour 30/12/2026 — inventaire des modèles locaux

**FAIT OBSERVÉ.** `ollama list` sur la machine de développement retourne désormais :
`huihui_ai/qwen3.5-abliterated:9b` (6,6 Go), `qwen-sec-7b:latest` (4,7 Go),
`huihui_ai/qwen2.5-coder-abliterate:7b-instruct-q4_K_M` (4,7 Go), `qwen2.5:3b` (1,9 Go).
`qwen2.5:7b` et `deepseek-r1:8b` ne sont plus téléchargés localement.

**Décision de reproductibilité.** Conformément à la recommandation de relecture, `src/triage.py`
utilise à nouveau par défaut un modèle **standard** disponible localement, `qwen2.5:3b`
(identique à celui de l'évaluation UNSW-NB15). Les variantes « abliterated » installées sur la
machine restent accessibles pour des essais via `--model`, **sans modifier le modèle par défaut**
ni les résultats publiés. Pour rejouer la mesure historique du triage 7 alertes :
`ollama pull qwen2.5:7b` puis `python src/triage.py --model qwen2.5:7b`.

**Pourquoi des modèles « abliterated » sont présents localement (et non retenus par défaut).**
Ces variantes retirent certaines restrictions de refus et servent uniquement à explorer la
robustesse du prompt de triage sur des alertes ambiguës, dans le laboratoire isolé. Elles ne
sont **pas** nécessaires à la démonstration : le HITL (validation humaine obligatoire, aucun
blocage automatique) reste la garantie de sécurité du système, indépendamment du modèle.
Un modèle standard est préférable par défaut pour la reproductibilité académique.

**LIMITE.** Les résultats chiffrés des §5–7 (triage 7/7, utilités UNSW-NB15, latences) ont été
mesurés avec `qwen2.5:3b`, `qwen2.5:7b` et `deepseek-r1:8b` aux dates indiquées ; aucun de ces
chiffres n'est attribué aux variantes « abliterated » ni à une exécution non réalisée.
Détails et contournements : `docs/known_issues.md`.

---

## Annexe A — Tableaux détaillés (hors limite de 6 pages)

### A.1 Matrices action / réalité (logs de décision)
| Agent | Action | Normal (0) | Attaque (1) |
|---|---|---:|---:|
| `reflex` | ignore | 1845 | 50 |
| `reflex` | monitor | 99 | 6 |
| `model` | block_src | 1778 | 17 |
| `model` | monitor | 73 | 32 |
| `model` | ignore | 93 | 7 |
| `llm` | monitor | 1571 | 46 |
| `llm` | ignore | 373 | 10 |

### A.2 Sources les plus bloquées par `model`
| srcip | Flux bloqués |
|---|---:|
| 59.166.0.0 | 205 |
| 59.166.0.5 | 201 |
| 59.166.0.3 | 200 |
| 59.166.0.8 | 189 |
| 59.166.0.7 | 176 |

### A.3 Dix tranches de 2 000 flux (export complet de 20 000)
| Agent | Utilité moyenne | IC 95 % (bootstrap) | Étendue |
|---|---:|---|---:|
| `reflex` | −1337,74 | [−1620,18 ; −1067,44] | 1608,6 |
| `model` | −5487,32 | [−5569,42 ; −5422,28] | 393,0 |
