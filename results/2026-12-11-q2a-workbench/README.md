# WorkBench · Q2a · la consigne, et les ensembles à budget suffisant

Campagne du 11 au 12 décembre 2026. **Les 530 tâches WorkBench du holdout, à 4 096 tokens par tour dans toutes les conditions : l’agent seul avec la consigne de décembre (R) et avec une consigne neutre (S, trois graines), Vote (V) et Swarm (W). 3 180 essais et 27 279 appels au modèle.** Le plan d’analyse a été commité avant le lancement. [Plan pré-enregistré](../../docs/ANALYSIS-PLAN-Q2A.md) · [Q1, qui motive cette campagne](../2026-12-10-q1-workbench/README.md) · [Ensembles de décembre](../2026-12-08-workbench-ensembles/README.md)

Fichiers : [graphique](workbench-budget.svg) · [CSV par condition](summary.csv) · [métriques par essai](trials.jsonl) · [analyse pré-enregistrée](analysis.json) · [analyses exploratoires](exploration.json) · [rapport de campagne](campaign-report.json)

## Conclusions

- **À budget par tour égal, Swarm garde un gain de décision sur l’agent seul.** 95,5 % contre 92,5 % : **+3,0 points** [IC 95 % 1,1 à 5,1], 20 gains pour 4 pertes, p de Holm = 0,031. Le plan prédisait un écart proche de zéro. **Ce résultat corrige la conclusion de Q1** : l’agent seul à 4 096 tokens rejoignait le Swarm de décembre, plafonné à 1 024 tokens, pas Swarm à plafond égal.
- **Vote, lui, n’apporte plus rien.** 92,6 % contre 92,5 % : +0,2 point [−1,1 à +1,5]. Son gain de décembre était bien un gain de robustesse à la troncature, et un budget suffisant le reproduit sans appel supplémentaire.
- **Le gain de Swarm tient face à chacun des sept runs de l’agent seul** à 4 096 tokens (R, S et C2 de Q1, trois graines chacun) : de +3,0 à +4,2 points, et les sept intervalles excluent zéro *(exploratoire)*. Il ne dépend donc pas du tirage de l’agent seul choisi comme témoin. Il repose en revanche sur **un seul tirage de Swarm**.
- **Swarm stabilise, il n’étend pas.** Les 20 tâches qu’il gagne sur R sont des tâches que l’agent seul réussit **une fois sur deux** sur ses sept runs. Swarm ne réussit **aucune** tâche que l’agent seul ne réussit jamais. Il écrit faux moins souvent : 10 écritures fausses et 9 clôtures sur un état faux, contre 17 et 16 pour R *(exploratoire pour l’interprétation)*.
- **Ce gain coûte cher.** Swarm consomme **3,7 fois** les tokens de R, génère 3,8 fois plus et double la durée médiane d’un essai (56,5 s contre 26,3 s). Soit environ **4,2 millions de tokens par réussite supplémentaire**.
- **Retirer « synthetic workspace » de la consigne ne change rien.** Réussite identique (91,95 % dans les deux cas, +0,0 point [−1,5 à +1,4]). Les raisonnements qui évoquent le correcteur ne diminuent pas : 20,0 % des essais contre 17,7 %, +2,3 points [−0,1 à +4,7], p de Holm = 0,28. La piste avancée par Q1 ne se confirme pas : le modèle déduit le contexte d’évaluation de la tâche elle-même, pas de ce mot.

![WorkBench, 317 tâches : Solo, Vote et Swarm à 1 024 puis à 4 096 tokens par tour. Les trois montent à consommation presque constante ; la frontière observée comprend Solo à 1 024, puis Solo, Vote et Swarm à 4 096.](workbench-budget.svg)

Sur les 317 tâches du run à cinq architectures (graine 42), chaque flèche relie une architecture plafonnée à 1 024 tokens par tour (décembre) à la même architecture à 4 096 tokens (Q2a). Les trois montent de 6 à 10 points à consommation presque constante. **Solo à 4 096 tokens domine Vote et Swarm de décembre** : 92,4 % pour 1,06 fois les tokens de Solo à 1 024, contre 87,7 % et 89,6 % pour plus de 3 fois. À 4 096 tokens, Vote et Swarm restent sur la frontière : sur ces tâches, Vote ajoute 1,3 point à Solo pour 3 fois ses tokens, Swarm 2,9 points pour 3,7 fois. La latence n’est pas tracée : les deux campagnes ont tourné à des jours et sous des charges différents. [Script du graphique](../../scripts/plot_budget.py)

## Contrôles avant analyse

| Contrôle prévu | Résultat |
| --- | --- |
| 530, 1 590, 530 et 530 essais, sans doublon | **Conforme** |
| Moins de 1 % d’erreurs de transport | **Conforme** : 0 erreur |
| Champs `aco-trace/2` remplis ; texte de raisonnement exigé dès que le serveur compte un token de raisonnement | **Conforme** |
| Une seule empreinte de serveur, identique à Q1 | **Conforme** : `vllm-0.1.dev26393+gf247de72b-dd03d111` sur les 27 279 appels, comme les 7 860 appels de C2 |
| Dérive : R − C2 (graine 42) contient 0 | **Conforme** : +0,6 point (18 gains, 15 pertes), IC de −0,9 à +2,5. Les contrastes face à C2 restent confirmatoires |
| Moins de 2 % des appels de V et W sous le plafond de 4 096 tokens | **Conforme** : 0,0 % pour V, 0,34 % pour W |

**Écarts au plan.** Deux corrections, décidées après lecture des résultats et sans effet sur les quatre hypothèses :

1. **M3 comptait mal les désaccords du coordinateur.** Quand les trois candidats proposaient trois actions différentes, le script retenait la première comme « majorité » : presque tous les tours partagés devenaient un désaccord (805). Une majorité exige désormais deux propositions identiques sur trois. Le chiffre corrigé est de **281**.
2. **M6 sur les 317 tâches de décembre** demandait l’option `--ensembles`, oubliée au premier lancement. Elle a été ajoutée ; la commande complète figure plus bas.

## Résultats par condition

Une réussite exige l’état final attendu et une réponse de clôture. Les quatre conditions ont tourné **en même temps**, avec au plus 13 requêtes simultanées. Leurs latences se comparent entre elles, pas avec celles de Q1 ni de décembre.

| Condition | Réussite | vs R (gains / pertes) | Écart, IC 95 % | Sans clôture | Écriture fausse | Clôture sur un état faux | Appels tronqués | Tokens / essai (entrée + sortie) | dont générés | Appels / essai | p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| R · Solo, consigne de décembre | 92,5 % | — | — | 7 | 17 | 16 | 0,7 % | 47 781 | 2 624 | 4,9 | 26,3 / 152 s |
| S · Solo, consigne neutre (3 graines) | 92,0 % | 16 / 16 | +0,0 [−1,7 ; 1,7] | 17 | 52 | 59 | 0,7 % | 44 703 | 2 475 | 4,6 | 24,8 / 152 s |
| V · Vote | 92,6 % | 11 / 10 | +0,2 [−1,1 ; 1,5] | 5 | 18 | 16 | 0,9 % | 144 050 | 8 279 | 14,8 | 30,8 / 189 s |
| **W · Swarm** | **95,5 %** | 20 / 4 | **+3,0 [1,1 ; 5,1]** | 5 | **10** | **9** | 1,7 % | 174 687 | 9 966 | 17,9 | 56,5 / 319 s |

Les colonnes d’échecs comptent des essais : sur 530 pour R, V et W, sur 1 590 pour S. La comparaison de S à R ne porte que sur la graine 42. Les intervalles viennent d’un bootstrap apparié par gabarit (53 grappes) ; une paire est un couple (tâche, graine).

### Hypothèses pré-enregistrées

| | Contraste | Prédiction | Écart, IC 95 % | p (inversion de signe) | p de Holm | Verdict |
| --- | --- | --- | ---: | ---: | ---: | --- |
| A1 | S − C2, réussite (530 × 3) | pas de signe imposé | **+0,00** [−1,51 ; 1,38] · 49 gains / 49 pertes | 1,0 | 1,0 | **aucun effet** |
| A2 | S − C2, essais qui évoquent le correcteur | négatif | **+2,26** [−0,06 ; 4,66] · 20,0 % contre 17,7 % | 0,094 | 0,28 | **non confirmée** (signe opposé, non significatif) |
| B1 | W − R, réussite (530, graine 42) | proche de zéro, sous +3 points | **+3,02** [1,13 ; 5,09] · 20 gains / 4 pertes | 0,008 | **0,031** | **réfutée : gain de décision de Swarm** |
| B2 | V − R, réussite (530, graine 42) | proche de zéro, sous +3 points | **+0,19** [−1,13 ; 1,51] · 11 gains / 10 pertes | 1,0 | 1,0 | **confirmée** (tout gain reste sous 3 points) |

Aucun essai n’a d’erreur de transport : l’analyse de sensibilité qui les exclut donne les mêmes chiffres.

## Mécanismes (définis à l’avance)

**M1 · La consigne neutre ne raccourcit pas le raisonnement.** S contre C2 de Q1, sur l’ensemble des appels :

| | Appels | Tours de plus de 2 048 tokens | Mots d’hésitation par tour | Tours qui évoquent une ambiguïté | Tours qui évoquent le correcteur |
| --- | ---: | ---: | ---: | ---: | ---: |
| C2 · « in the synthetic workspace » | 7 860 | 3,6 % | 4,2 | 18,8 % | 5,9 % |
| S · consigne neutre | 7 345 | 3,4 % | 4,0 | 17,9 % | **7,7 %** |

Les différences sont faibles et vont dans les deux sens. Les durées (p95 de 152 s pour S, 197 s pour C2) ne se comparent pas : les deux campagnes n’ont pas tourné sous la même charge.

**M2 · La consigne neutre ne change pas les décisions.** Sur 1 590 essais chacun : 17 essais sans clôture pour S contre 24 pour C2, 52 écritures fausses contre 56, 59 clôtures sur un état faux contre 48. Par type de tâche, S − C2 vaut +1,8 point [−0,7 ; 4,5] en lecture seule et −0,4 [−2,1 ; 1,2] en écriture. Sur les 8 tâches où l’absence de raisonnement battait C2 dans Q1, S réussit 6 essais sur 24, contre 3 pour C2.

**M3 · Les ensembles sans troncature.**

| | Appels tronqués | Candidats illisibles | Tours unanimes | Tours avec une majorité de 2 sur 3 | Tours |
| --- | ---: | ---: | ---: | ---: | ---: |
| V · Vote | 0,9 % | 1,5 % | 49,7 % | 70,4 % | 2 611 |
| W · Swarm | 1,7 % | 2,0 % | 53,1 % | 73,4 % | 2 376 |

La troncature ne joue presque plus : à 1 024 tokens, environ 12,5 % des appels de décembre atteignaient le plafond. **Les candidats ne s’accordent pas sur l’action suivante dans un tour sur deux**, et ne dégagent même pas de majorité dans plus d’un tour sur quatre. Sur un tel tour, Vote retient le premier candidat, ce qui revient à un tirage unique. Le coordinateur de Swarm relit les trois propositions face aux observations. Il va contre une majorité de 2 sur 3 dans **281 tours**, répartis sur 220 essais. Ces essais réussissent à 95,0 %, contre 95,8 % pour les autres : contredire la majorité ne coûte pas.

**M4 · Swarm réduit les écritures fausses.** Sur 530 essais chacun (graine 42 pour R et S) :

| | Réussite | Écriture fausse | Clôture sur un état faux | Sans clôture |
| --- | ---: | ---: | ---: | ---: |
| R | 490 | 17 | 16 | 7 |
| S | 490 | 20 | 15 | 5 |
| V | 491 | 18 | 16 | 5 |
| **W** | **506** | **10** | **9** | 5 |

Vote se trompe comme l’agent seul. Swarm divise par près de deux les deux erreurs silencieuses : modifier ce qu’il ne fallait pas et clore sur un état faux.

**M5 · Coût.**

| | Tokens / essai | dont générés | Appels / essai | Tokens / réussite | Entrée hors cache / réussite | p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| R | 47 781 | 2 624 | 4,9 | 51 681 | 13 891 | 26,3 / 152 s |
| S | 44 703 | 2 475 | 4,6 | 48 617 | 15 206 | 24,8 / 152 s |
| V | 144 050 | 8 279 | 14,8 | 155 492 | 27 178 | 30,8 / 189 s |
| W | 174 687 | 9 966 | 17,9 | 182 972 | 31 029 | 56,5 / 319 s |

Comme en décembre, les candidats partagent l’invite et le cache de préfixes en sert une grande part : l’entrée hors cache par réussite de Swarm n’est que 2,2 fois celle de R. Cette part dépend des conditions qui tournaient en même temps ; elle n’est pas attribuée à une condition. Sur la campagne, le serveur a servi **77 %** des tokens d’invite depuis son cache, à environ 484 tokens générés par seconde.

**M6 · Ce que le budget change pour les ensembles.**

| Comparaison appariée | Paires | Gains / pertes | Écart, IC 95 % |
| --- | ---: | ---: | ---: |
| V − C2 (Q1, graine 42) | 530 | 14 / 10 | +0,8 [−0,9 ; 2,5] |
| W − C2 (Q1, graine 42) | 530 | 25 / 6 | +3,6 [1,1 ; 6,6] |
| Vote à 4 096 − Vote de décembre à 1 024 | 317 | 19 / 0 | +6,0 [3,5 ; 8,8] |
| Swarm à 4 096 − Swarm de décembre à 1 024 | 317 | 20 / 2 | +5,7 [1,9 ; 9,8] |

Relever le plafond profite aux ensembles autant qu’à l’agent seul. Le gain de Swarm face à C2 de Q1, une autre campagne, reproduit celui face à R.

## Analyses exploratoires

Ajoutées **après la lecture des résultats** ([`scripts/explore_q2a.py`](../../scripts/explore_q2a.py)), pour vérifier si le gain de Swarm tient au témoin choisi. Elles décrivent et suggèrent ; elles ne prouvent pas.

### X1 · Swarm et Vote face à chacun des sept runs de l’agent seul

Les sept runs à 4 096 tokens de l’agent seul : R, S et C2 sur les graines 42, 1 051 et 2 077. Swarm et Vote sont appariés à chacun, tâche par tâche.

| Run de l’agent seul | Réussite | Swarm − run | Vote − run |
| --- | ---: | ---: | ---: |
| R (42) | 92,5 % | +3,0 [1,1 ; 5,1] | +0,2 [−1,1 ; 1,5] |
| S (42) | 92,5 % | +3,0 [1,1 ; 5,3] | +0,2 [−1,7 ; 2,1] |
| C2 (42) | 91,9 % | +3,6 [1,1 ; 6,6] | +0,8 [−0,9 ; 2,5] |
| S (1 051) | 91,3 % | +4,2 [2,3 ; 6,2] | +1,3 [−0,4 ; 3,0] |
| C2 (1 051) | 92,3 % | +3,2 [1,5 ; 5,1] | +0,4 [−1,5 ; 2,1] |
| S (2 077) | 92,1 % | +3,4 [1,5 ; 5,3] | +0,6 [−1,1 ; 2,5] |
| C2 (2 077) | 91,7 % | +3,8 [1,7 ; 6,0] | +0,9 [−0,6 ; 2,5] |

**Les sept intervalles de Swarm excluent zéro ; aucun de ceux de Vote.** L’agent seul varie peu d’un run à l’autre (91,3 % à 92,5 %). Si le tirage de Swarm varie autant, son avance de 3 points résiste à l’aléa. Cette hypothèse n’a pas été vérifiée : il faudrait deux graines de Swarm en plus, environ 5 heures de GPU.

### X2 · Où Swarm gagne

- **Par type de tâche** : +3,0 points sur les tâches qui écrivent [0,9 ; 5,2] (16 gains / 3 pertes) ; +3,2 en lecture seule [0,0 ; 8,1] (4 / 1), sur 93 essais seulement.
- **Par famille** : `multi_domain` 7 gains / 0 perte, `analytics` 5 / 2, `calendar` 4 / 0, `customer_relationship_manager` 3 / 1, `email` 1 / 1, `project_management` 0 / 0.

### X3 · Swarm stabilise des tâches instables

| Tâches | Nombre | Réussite moyenne de l’agent seul sur ses 7 runs | Jamais réussies par l’agent seul |
| --- | ---: | ---: | ---: |
| Gagnées par Swarm sur R | 20 | **50 %** | 0 |
| Perdues par Swarm face à R | 4 | 68 % | 0 |
| Échouées par Swarm | 24 | 18 % | 13 |

Swarm ne résout aucune tâche hors de portée de l’agent seul. Ses gains portent sur des tâches que l’agent seul réussit une fois sur deux. Ses échecs portent sur les mêmes tâches difficiles que l’agent seul : 13 des 24 ne sont jamais réussies sur les sept runs de l’agent seul. On y retrouve quatre tâches `project_management`, `multi_domain/145` à `147` et `calendar/25`, l’exemple de convention ambiguë (« *move by 2 hours* ») décrit dans Q1.

### X4 · Contredire la majorité ne coûte pas

Les 220 essais où le coordinateur va contre une majorité de 2 sur 3 réussissent à 95,0 %, les 310 autres à 95,8 %. Le coordinateur ne se contente pas d’entériner le vote, et ses corrections ne dégradent pas l’issue.

### X5 · Coût marginal

Swarm réussit 16 essais de plus que R. Rapporté à ces 16 réussites, l’écart coûte **4,2 millions de tokens** (dont 243 000 générés) et environ 31 minutes de calcul cumulé par réussite supplémentaire.

### X6 · Les tours sans majorité n’expliquent pas tout

Si le gain de Swarm venait seulement des tours où Vote retombe sur un tirage unique, il se concentrerait dans les essais qui en contiennent. Ce n’est pas le cas : +2,8 points [0,5 ; 5,2] sur les 430 tâches où l’essai de Swarm rencontre un tel tour, +4,0 [0,9 ; 8,7] sur les 100 autres. Ce découpage dépend de la trajectoire de Swarm lui-même : il ne permet pas de conclure, seulement d’écarter une explication trop simple.

## Ce qu’on en déduit

**Pour concevoir un agent avec un modèle à raisonnement**

1. **Dimensionner d’abord le budget par tour.** C’est le levier le plus rentable : +9 points pour l’agent seul dans Q1, à coût moyen presque constant. Toute comparaison d’architectures faite sous un plafond contraignant mesure surtout leur sensibilité à la troncature.
2. **Une fois ce budget fixé, un vote majoritaire n’apporte plus rien.** Vote coûte 3 fois les tokens de l’agent seul pour +0,2 point. Les candidats se contredisent un tour sur deux, et un vote sans majorité revient à un tirage.
3. **Un coordinateur qui relit les propositions garde un gain réel**, d’environ 3 points, porté par moins d’écritures fausses et moins de clôtures sur un état faux. Il se paie 3,7 fois en tokens et 2 fois en latence. Sur des tâches qui écrivent et où une erreur silencieuse coûte cher, ce compromis peut se défendre ; sur des lectures simples, non.
4. **Ce gain stabilise, il n’étend pas.** Swarm transforme des tâches réussies une fois sur deux en réussites ; il ne résout pas les tâches où il manque une convention métier. Pour celles-là, plus de calcul ne suffit pas.
5. **Le mot « synthetic » n’est pas en cause.** Le modèle reconnaît un exercice d’évaluation sans lui ; le retirer ne change ni la réussite ni le raisonnement.

**Pour la suite de l’étude**

1. **Répliquer Swarm sur deux graines de plus** pour séparer l’effet de l’architecture de l’aléa de son tirage.
2. **Q2b · conventions métier explicites contre Swarm**, avec R et W comme références. Le noyau d’échecs commun à toutes les conditions est le terrain naturel de ce test.
3. **Chercher un coordinateur moins cher** : ne l’appeler que lorsque les candidats se contredisent, ou relire avec un seul candidat. Q2a ne permet pas de dire laquelle de ses fonctions porte le gain.
4. **Q3 · abstention**, inchangée : les échecs restants de Swarm sont aussi des clôtures confiantes.

## Limites

- **Un modèle (Qwen4-35B-A3B), un jeu (WorkBench), une température (0,2).** Rien ne permet de généraliser.
- **Une seule graine pour Vote et Swarm.** X1 montre que le gain ne dépend pas du run de l’agent seul choisi, pas qu’il résiste à un autre tirage de Swarm.
- **Les essais d’une paire sont des tirages indépendants** : l’appariement neutralise la difficulté de la tâche, pas l’aléa du tirage.
- **A1, A2 et M6 croisent deux campagnes.** Le contrôle de dérive est passé et le serveur est le même, mais la charge du serveur partagé diffère.
- **A2 repose sur un motif lexical** figé à l’avance ; il indique une tendance et ne classe pas un essai à coup sûr.
- **Les analyses X sont postérieures aux résultats.**

## Reproduction

```bash
# Campagne : R en 1 processus, S en 3, V en 1, W en 2 (13 requêtes simultanées au plus). URL désigne le serveur vLLM
set -a; . campaigns/2026-12-q2a-workbench/campaign.env; set +a
URL=http://HOST:PORT/v1 sh scripts/run_campaign.sh campaigns/2026-12-q2a-workbench/conditions.txt

# Analyse pré-enregistrée (Q1_RUN contient les traces brutes de C2 de Q1)
python3 scripts/analyze_q2a.py RUN --q1 Q1_RUN --ensembles results/2026-12-08-workbench-ensembles/trials.jsonl --out analysis.json

# Analyses exploratoires et export
python3 scripts/explore_q2a.py RUN --q1 Q1_RUN --out exploration.json
python3 scripts/export_q2a.py RUN results/2026-12-11-q2a-workbench

# Graphique (bibliothèque standard, à partir des fichiers publiés)
python3 scripts/plot_budget.py
```

Les traces brutes (invites, raisonnements, réponses, logprobs résumés) pèsent 246 Mo et ne sont pas publiées. [`trials.jsonl`](trials.jsonl) garde, pour chaque essai, les mêmes champs que pour Q1 : l’issue, la nature de l’échec, les métriques de WorkBench, les tokens, le plus long tour, les troncatures, les réparations de format et la durée.
