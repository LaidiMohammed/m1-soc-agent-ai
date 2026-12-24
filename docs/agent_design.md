# Conception de l'agent SOC (formalisation PEAS)

## 1. Environnement
Séquence de flux réseau UNSW-NB15 (`data/unsw/unsw_nb15_slice_20k.csv`, 20 000 flux
triés par `Stime`), rejouée de façon déterministe sur les 2 000 premiers flux.
Environnement : partiellement observable (un flux à la fois), non déterministe du point de
vue de l'agent (les attaques ne sont pas étiquetées), séquentiel, dynamique.

## 2. Percepts
Un flux par pas : `srcip`, `sport`, `dstip`, `dsport`, `proto`, `service`, `state`, `dur`,
`Spkts`/`Dpkts`, `sbytes`/`dbytes`, `sttl`/`dttl`, `ct_*` (connexions récentes), `Stime`.
Les colonnes `attack_cat` et `Label` ne sont **jamais** fournies aux agents : elles servent
uniquement à l'évaluation (aucune fuite de label).

## 3. Actions
`ignore`, `monitor`, `block_src` (bloquer l'adresse source), `isolate_host` (isoler l'hôte
destination), `escalate` (escalader à un analyste). Aucune action n'est réellement exécutée :
les décisions sont journalisées (simulation).

## 4. Mesure de performance et matrice de coûts
Performance = **utilité = −Σ coût**, avec `coût[action][réalité]` :

| Action | Attaque (label 1) | Normal (label 0) |
|---|---:|---:|
| ignore | 10,0 | 0,0 |
| monitor | 4,0 | 0,2 |
| block_src | 1,0 | 3,0 |
| isolate_host | 2,0 | 6,0 |
| escalate | 3,0 | 2,0 |

Justification : ignorer une attaque est le pire cas (10) ; isoler un hôte normal est plus
grave que bloquer une source (6 vs 3) car tout l'hôte est privé de réseau ; escalader à tort
coûte du temps analyste (2) ; surveiller est peu coûteux (0,2 / 4).

## 5. Trois agents sur la même séquence
| Agent | Type | Décision |
|---|---|---|
| `reflex` | réflexe simple | règles condition → action, sans mémoire |
| `model` | fondé sur un modèle | état par `srcip` : compteurs, ports distincts, fenêtre glissante de 20 flux |
| `llm` | LLM local (`qwen2.5:3b`, API Ollama) | état résumé en texte → JSON strict `{"action", "justification"}` |

**Gestion LLM** : appel uniquement si heuristique observable « suspecte », cooldown de 3 flux
par source, cache par état résumé, budget global 40 appels, validation stricte (action dans
l'ensemble, justification non vide), repli `monitor` si invalide ou budget épuisé.
Latence et coût mesurés à chaque appel.

## 6. Résultats (2 000 flux : 56 attaques, 1 944 normaux)
| Agent | Utilité | Coût moyen | Attaques ignorées | Normaux bloqués | Actions |
|---|---:|---:|---:|---:|---|
| `reflex` | **−543,8** | 0,2719 | 50 | 0 | ignore 1895, monitor 105 |
| `model` | −5563,6 | 2,7818 | 7 | **1778** | ignore 100, monitor 105, block_src 1795 |
| `llm` | −598,2 | 0,2991 | **10** | 0 | ignore 383, monitor 1617 |

LLM (tranche 0-2 000) : 40 appels, 194 cache hits, 0 réponse invalide (taux 0 %),
latence moyenne 5 451,0 ms, max 12 421,6 ms, totale 218,0 s.

### Dix tranches de 2 000 flux (export complet de 20 000)

| Agent | Utilité moyenne | Écart-type (échantillon) | IC 95 % (bootstrap) | Étendue |
|---|---:|---:|---|---:|
| `reflex` | −1337,74 | 464,52 | [−1620,18 ; −1067,44] | 1608,6 |
| `model` | −5487,32 | 124,96 | [−5569,42 ; −5422,28] | 393,0 |
| `llm` | **−1038,02** | 248,51 | [−1183,84 ; −889,28] | 882,4 |

Dix tranches d'un seul export de 20 000 flux (offsets 0 à 18 000), IC bootstrap à 95 %
sur la moyenne (graine 42, 10 000 rééchantillonnages, `src/aggregate_slices.py`).
Le LLM gagne sur 9 tranches sur 10 (le réflexe uniquement sur la tranche 0) ; en
moyenne LLM (−1038,02) > réflexe (−1337,74) > modèle (−5487,32), mais les IC du LLM
et du réflexe se recouvrent partiellement. Tranches d'un même export : non indépendantes
d'autres trafics (`results/agents_slices/slices_summary.json`).

## 7. Analyse des erreurs coûteuses
- `model` : 1 778 faux blocages × 3 = 5 334 points, soit 96 % de son coût. Ses seuils
  (8 suspects/20 flux, 5 ports) sont trop bas pour des sources légitimes très actives
  d'UNSW-NB15 : il bloque des serveurs normaux à fort trafic.
- `reflex` : 50 attaques ignorées × 10 = 500 points, soit 92 % de son coût. Ses règles
  ne couvrent pas les attaques discrètes.
- `llm` : 10 attaques ignorées (100) + 46 attaques surveillées (184) + 1 571 normaux
  surveillés (314,2). Meilleure couverture des attaques, mais coût de surveillance.

## 8. Compromis coût / latence / qualité
Sur cette séquence, `reflex` gagne en utilité brute, `llm` améliore la détection des
attaques (10 ignorées vs 50) pour +54,4 de coût et 218 s de latence. Le LLM ne peut pas traiter chaque flux à haut débit (≈5,5 s/appel en moyenne sur la tranche 0) : le
fenêtrage et le cache sont indispensables.

**Recalibration de `model` (avant/après, 10 tranches).** Seuils relevés
(`src/evaluate_recalibration.py`) : blocage ≥14/20 suspects sur ≥10 ports (au lieu de
8/20 sur ≥5), escalade ≥20 ports (au lieu de 12), monitor ≥8 suspects récents (au lieu
de 4) — état suivi inchangé, donc contexte LLM inchangé. Résultat moyen sur les 10
tranches de 2 000 flux : utilité **−5487,32 → −5025,08** (+462,24, amélioration sur
10/10 tranches), normaux bloqués **1696,4 → 1240,5** par tranche, attaques ignorées
**8,1 → 17,2** par tranche (`results/model_recalibration.json`). Le gain vient surtout
de la baisse des faux blocages ; le modèle reste néanmoins le moins performant des trois agents.

## 9. Limites
Dix tranches de 2 000 flux couvrant l'export complet de 20 000 flux, avec intervalles de
confiance bootstrap sur les utilités moyennes ; tranches d'un même export, non
indépendantes d'autres trafics ; coût matriciel choisi a priori ; verdicts LLM non
contrôlés par un analyste ; l'agent LLM est limité à 40 appels (le reste du temps il retombe sur `monitor`).
