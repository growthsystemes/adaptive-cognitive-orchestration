# WorkBench · Q1 · manque de raisonnement ou manque de place pour raisonner ?

Campagne du 10 au 11 décembre 2026. **L’agent Solo, sur les 530 tâches WorkBench du holdout, dans cinq conditions et avec trois graines : 7 950 essais et 38 594 appels au modèle.** Le plan d’analyse a été écrit et commité pendant la campagne, avant toute lecture des résultats. [Plan pré-enregistré](../../docs/ANALYSIS-PLAN-Q1.md) · [Préparation](../../docs/PREPARATION-V2.md) · [Run de décembre](../2026-12-08/README.md) · [Ensembles de décembre](../2026-12-08-workbench-ensembles/README.md)

> **Mise à jour du 12 décembre (Q2a).** À plafond égal de 4 096 tokens par tour, Swarm garde un gain de décision sur l’agent seul : **+3,0 points** [1,1 à 5,1], p de Holm = 0,031. La conclusion « un agent seul fait aussi bien que Swarm » ne vaut que face au Swarm de décembre, plafonné à 1 024 tokens. Vote, lui, n’apporte plus rien à budget suffisant. Retirer « synthetic workspace » de la consigne ne change ni la réussite ni le raisonnement. Les passages concernés ci-dessous sont annotés. [Résultats de Q2a](../2026-12-11-q2a-workbench/README.md)

Fichiers : [CSV par condition](summary.csv) · [métriques par essai](trials.jsonl) · [analyse pré-enregistrée](analysis.json) · [analyses exploratoires](exploration.json) · [rapport de campagne](campaign-report.json)

## Conclusions

- **Les échecs de décembre venaient surtout d’un manque de place.** Relever le plafond par tour de 1 024 à 4 096 tokens fait passer la réussite de **82,9 % à 92,0 %** : **+9,1 points** [IC 95 % 4,5 à 14,0], p de Holm = 0,001. Le résultat tient sans les tâches du pilote (+8,7 points).
- **Tout le gain se trouve dans les tâches où le modèle a besoin de plus de 1 024 tokens.** Sur les 318 tâches où aucun tour ne dépasse ce seuil, l’écart est **exactement nul** (96,4 % dans les deux conditions). Sur les 212 autres, il atteint **+22,6 points**.
- **Avec assez de place, un agent seul fait aussi bien que Swarm, pour 28 % de ses tokens.** Sur les 317 tâches du run de décembre : 90,9 % pour C2 contre 89,6 % pour Swarm (+1,3 point, IC de −2,5 à +5,4). C2 consomme **47 000 tokens par cas contre 169 000**, en 4,9 appels contre 17,7. Le gain des ensembles de décembre était un gain de robustesse à la troncature. Les traces le laissaient penser ; l’intervention le confirme. *Q2a nuance ce point : à 4 096 tokens par tour eux aussi, Vote reste au niveau de l’agent seul, mais Swarm le dépasse de 3,0 points.*
- **Retirer un tour tronqué aide peu.** Le gain est de +3,0 points (p de Holm = 0,04), contre +9,1 en relevant le plafond. Après un tirage tronqué à 1 024 tokens, le suivant l’est aussi **2 fois sur 3**. La troncature dépend de l’état de la tâche, pas du hasard du tirage.
- **Le raisonnement compte pour écrire, pas pour lire.** Sans raisonnement, la réussite baisse de **7,6 points** (p de Holm = 0,04), dont **−10,9 points sur les tâches qui écrivent**. Sur les tâches en lecture seule, elle passe même de 83,9 % à 91,8 %, près de C2 (93,9 %). L’agent est alors 3,3 fois plus rapide que C2 et génère 7 fois moins de tokens.
- **Les échecs qui restent sont silencieux.** **81 % des échecs de C2 se terminent par une réponse de clôture**, contre 30 % pour C0. Un signal de confiance tiré de la trace les détecte mal (AUROC de 0,71 sur les essais qui ont répondu).
- **Un raisonnement long délibère sur l’ambiguïté et sur le correcteur.** Il ne tourne pas en rond. 72 % des tours de plus de 2 048 tokens évoquent le correcteur, le corrigé ou le concepteur du benchmark, et 86 % une ambiguïté. Les essais concernés réussissent à **77,8 %**, contre **95,3 %** pour les autres *(exploratoire)*.

## Contrôles avant analyse

| Contrôle prévu | Résultat |
| --- | --- |
| 7 950 essais, sans doublon, en-têtes de tranches identiques | **Conforme** : 1 590 essais par condition, 3 tranches fusionnées par condition |
| Moins de 1 % d’erreurs de transport | **Conforme** : 0 erreur |
| Champs `aco-trace/2` remplis, une seule empreinte de serveur | **Écart mineur, voir ci-dessous.** Une seule empreinte (`vllm-0.1.dev26393+gf247de72b-dd03d111`) sur les 38 594 appels |
| C0, graine 42, reproduit le Solo de décembre | **Conforme** : +1,1 point (33 gains, 27 pertes), IC de −1,3 à +3,8 |

**Écart au plan.** Le contrôle des champs exige un texte de raisonnement non vide sur chaque appel terminé normalement. **4 appels sur environ 32 000** n’en ont pas : 2 en C0, 1 en C1 et 1 en C2. Sur ces 4 appels, le serveur compte `reasoning_tokens = 0` et le modèle a écrit directement un `CALL` d’outil, au deuxième tour de la tâche. Les champs sont remplis ; c’est le modèle qui n’a pas raisonné. Le contrôle, plus strict que la règle qu’il devait vérifier, a donc échoué, et l’analyse a été lancée avec `--skip-gates`. Les quatre essais concernés sont des réussites ; les exclure déplacerait les taux de moins de 0,1 point.

## Résultats par condition

Une réussite exige l’état final attendu et une réponse de clôture. Les cinq conditions ont tourné **en même temps**, sur les mêmes tâches, avec 3 processus chacune et au plus 15 requêtes simultanées. Leurs latences sont donc comparables entre elles, mais pas avec celles de décembre.

| Condition | Réussite | vs C0 (gains / pertes) | Écart, IC 95 % | Sans clôture | Écriture fausse | Clôture sur un état faux | Appels tronqués | Tokens / essai (entrée + sortie) | dont générés | p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| C0 · 1 024, reformuler | 82,9 % | — | — | 190 | 46 | 36 | 9,2 % | 44 934 | 1 860 | 31,0 / 102 s |
| C1 · 1 024, retirer | 85,9 % | 104 / 56 | +3,0 [0,9 ; 5,3] | 120 | 61 | 43 | 21,5 % | 57 069 | 2 923 | 29,6 / 209 s |
| **C2 · 4 096, reformuler** | **92,0 %** | 182 / 38 | **+9,1 [4,5 ; 14,0]** | 24 | 56 | 48 | 0,9 % | 48 164 | 2 685 | 29,2 / 197 s |
| C3 · 4 096, retirer | 92,1 % | 178 / 31 | +9,3 [4,8 ; 14,0] | 17 | 55 | 53 | 1,6 % | 49 052 | 2 924 | 28,6 / 214 s |
| C4 · sans raisonnement | 75,3 % | 129 / 250 | −7,6 [−13,0 ; −1,9] | 22 | 197 | 174 | 0,0 % | 33 363 | 377 | 8,8 / 27 s |

Les trois colonnes d’échecs comptent des essais sur 1 590. « Écriture fausse » désigne un essai qui a modifié un état qu’il ne devait pas modifier. Les intervalles viennent d’un bootstrap apparié par gabarit (53 grappes) ; une paire est un couple (tâche, graine).

### Hypothèses pré-enregistrées

| | Contraste | Prédiction | Écart, IC 95 % | p (inversion de signe) | p de Holm | Sans les tâches du pilote | Verdict |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| H1 | C2 − C0 | positif | **+9,06** [4,53 ; 14,03] | 0,0003 | **0,001** | +8,74 [4,19 ; 13,70] | **confirmée** |
| H2 | C3 − C2 | nul | +0,19 [−0,88 ; 1,19] | 0,82 | 0,82 | +0,28 [−0,84 ; 1,33] | **conforme** (aucun effet détecté) |
| H3 | C1 − C0 | plus faible que H1 | +3,02 [0,88 ; 5,28] | 0,013 | **0,040** | +2,87 [0,63 ; 5,10] | **confirmée** |
| H4 | C4 − C0 | pas de prédiction | −7,61 [−13,02 ; −1,89] | 0,015 | **0,040** | −8,04 [−13,63 ; −2,38] | **couper le raisonnement coûte** |

Aucun essai n’a d’erreur de transport : l’analyse de sensibilité qui les exclut donne les mêmes chiffres.

## Mécanismes (définis à l’avance)

**M1 · La troncature explique tout le gain.** Les tâches sont réparties selon qu’un tour de C3 dépasse ou non 1 024 tokens. C3 n’intervient ni dans C0 ni dans C2, donc ce classement ne biaise pas leur comparaison.

| Tâches | Nombre | C0 | C2 | C2 − C0 |
| --- | ---: | ---: | ---: | ---: |
| Aucun tour au-dessus de 1 024 tokens dans C3 | 318 | 96,4 % | 96,4 % | **0,0** [−0,7 ; 0,7] · 12 gains / 12 pertes |
| Au moins un tour au-dessus | 212 | 62,6 % | 85,2 % | **+22,6** [13,6 ; 31,8] · 170 gains / 26 pertes |

**M2 · La longueur naturelle d’un tour.** Sans plafond contraignant (C2 et C3, premier tirage), la médiane est de 306 tokens générés, le 90ᵉ centile de 1 315, le 95ᵉ de 1 825 et le 99ᵉ de 3 812. **15 % des tours dépassent 1 024 tokens**, alors que C0 n’en tronque que 9,2 % : probablement parce que les essais de C0 s’arrêtent plus tôt et atteignent moins souvent les tours tardifs, où se concentrent les tours longs. La part qui dépasse croît avec le rang du tour :

| Rang du tour | 1 | 2 | 3 | 4 | 5 | 6 et plus |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Part au-dessus de 1 024 tokens | 0 % | 3,5 % | 8,7 % | 19,5 % | 27,6 % | **40,7 %** |
| Tokens de raisonnement, médiane | 75 | 159 | 239 | 375 | 411 | 646 |

Le raisonnement grossit au fil de l’historique, comme l’annonçaient les traces de décembre. Les tâches `multi_domain` sont les plus touchées : 27 % de leurs tours dépassent 1 024 tokens, contre 3 % pour `email` et `project_management`.

**M3 · Les retirages tronquent à leur tour.** Dans C1, 12,3 % des premiers tirages sont tronqués, mais **67,5 %** des retirages qui suivent une troncature le sont aussi (1 546 retirages). Dans C3, les chiffres sont de 1,1 % et 41,2 % (102 retirages). Un tour trop long pour son plafond le reste à la graine suivante : la troncature vient de l’état de la tâche.

**M4 · La nature des échecs change.** Relever le plafond fait passer les essais sans clôture de **190 à 24**. Les écritures fausses augmentent un peu (46 à 56), car davantage d’essais vont jusqu’à l’écriture. Sans raisonnement, le modèle clôt presque toujours (22 essais sans clôture), mais il écrit faux **4 fois plus souvent** que C0 (197 contre 46).

**M5 · Un tirage est plus fiable avec assez de place.**

| Condition | 0/3 | 1/3 | 2/3 | 3/3 | pass@3 | pass^3 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| C0 | 51 | 35 | 49 | 395 | 90,4 % | 74,5 % |
| C1 | 44 | 27 | 38 | 421 | 91,7 % | 79,4 % |
| C2 | 19 | 18 | 35 | 458 | 96,4 % | 86,4 % |
| C3 | 23 | 16 | 24 | 467 | 95,7 % | **88,1 %** |
| C4 | 74 | 39 | 93 | 324 | 86,0 % | 61,1 % |

Les tâches à issue variable entre graines passent de **15,8 %** (C0) à **10,0 %** (C2) et **7,5 %** (C3). Sans raisonnement, elles montent à **24,9 %**. Entre deux graines de C0, 56 tâches changent d’issue en moyenne ; 35 pour C2, 27 pour C3 et 88 pour C4. **La troncature est elle-même une source de hasard** : la supprimer rend l’agent plus reproductible. Le raisonnement réduit lui aussi la variance.

**M6 · Où le raisonnement compte.** C4 − C0 par famille : de −4 à −5 points sur `analytics`, `calendar` et `multi_domain`, −7,5 sur `project_management`, −14 sur `email`, −16 sur `customer_relationship_manager`. Seuls `email` et `project_management` ont un intervalle qui exclut zéro. Par type de tâche :

| Type | Essais | C0 | C2 | C4 | C4 − C0 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lecture seule | 279 | 83,9 % | 93,9 % | **91,8 %** | +7,9 [−1,7 ; 18,1] |
| Écriture | 1 311 | 82,7 % | 91,5 % | 71,8 % | **−10,9** [−17,8 ; −4,0] |

Sur une tâche en lecture seule, raisonner sous un plafond de 1 024 tokens fait pire que ne pas raisonner du tout. Sans plafond contraignant, raisonner redevient légèrement meilleur.

## Analyses exploratoires

Les analyses E1 à E3 étaient prévues par le plan, sans seuil de signification. Les analyses X1 à X9 ont été ajoutées **après la lecture des résultats** ([`scripts/explore_q1.py`](../../scripts/explore_q1.py)). Elles décrivent et suggèrent ; elles ne prouvent pas.

### X1 · Face aux ensembles de décembre, sur les 317 mêmes tâches

C2 et C3 avec la graine 42, appariés aux runs de décembre tâche par tâche. Les deux campagnes ont tourné à des jours différents, sur un serveur partagé : ce sont des tirages indépendants, et les latences ne se comparent pas.

| Configuration | Réussite | Tokens / cas | Appels / cas | Comparaison appariée |
| --- | ---: | ---: | ---: | --- |
| Solo, décembre | 82,6 % | 44 207 | 4,67 | — |
| C0 · réplique | 84,5 % | 43 193 | 4,60 | — |
| Vote, décembre | 87,7 % | 144 400 | 15,06 | C2 − Vote : +3,2 [0,3 ; 6,0] · 18 gains / 8 pertes, p = 0,10 |
| Swarm, décembre | 89,6 % | 168 562 | 17,67 | C2 − Swarm : **+1,3 [−2,5 ; 5,4]** · 13 gains / 9 pertes, p = 0,71 |
| **C2 · 4 096, reformuler** | **90,9 %** | **47 261** | **4,85** | — |
| C3 · 4 096, retirer | 91,8 % | 47 203 | 4,85 | C3 − Swarm : +2,2 [−1,3 ; 6,3] |

**C2 rejoint Swarm, il ne le dépasse pas de façon établie**, pour 3,6 fois moins de tokens et d’appels. L’intervalle laisse une petite marge à Swarm (2,5 points au plus), mais aucun gain de décision propre aux ensembles n’apparaît. *Cette comparaison oppose C2 à un Swarm plafonné à 1 024 tokens. Q2a a comparé les deux à 4 096 tokens : Swarm gagne alors 3,0 points [1,1 ; 5,1].*

### X2 · Ce que C2 rate encore

- **128 échecs, dont 81 % avec une réponse de clôture** : l’agent croit avoir fini.
- **19 tâches ne sont jamais réussies par C2**, dont 18 qui écrivent. Elles relèvent de 12 gabarits, 3 tâches au plus par gabarit : ce n’est pas un gabarit cassé. 13 de ces tâches échouent aussi dans C3 pour les trois graines.
- **Le noyau dur de décembre se réduit.** Sur les 19 tâches qu’aucune des cinq architectures n’avait réussies en décembre, C2 en réussit 7 au moins une fois et 3 à chaque graine. 12 restent hors de portée. L’analyse de décembre les attribuait surtout à des conventions métier implicites et à des corrigés discutables. [Les vraies erreurs du modèle](../../docs/COMPORTEMENT-DU-MODELE.md#8-ses-vraies-erreurs--conventions-implicites-et-logique-des-consignes)

### X3 · Ce que coûte le plafond relevé

| | C0 | C2 | Écart |
| --- | ---: | ---: | ---: |
| Tokens par essai (entrée + sortie) | 44 934 | 48 164 | +7 % |
| Tokens générés par essai | 1 860 | 2 685 | +44 % |
| Part de l’entrée servie par le cache | 69 % | 71 % | — |
| Durée médiane d’un essai | 31,0 s | 29,2 s | −6 % |
| Durée p95 d’un essai | 102 s | 197 s | **×1,9** |
| Tokens générés par réussite | 2 244 | 2 920 | +30 % |

Le coût moyen bouge peu : un tour plus long évite la reformulation et les tours à vide qui suivaient la troncature. **La latence de queue, elle, double** : quelques tâches ambiguës produisent des tours de 2 000 à 4 000 tokens (X5). Pour un usage interactif, c’est la contrepartie réelle du gain.

### X4 · Une cascade ou un aiguillage ne paient pas ici

- **Cascade (E2).** Répondre d’abord sans raisonnement, puis reprendre l’essai C2 quand la confiance est basse, donne 89,9 % avec 50 % d’essais repris et 91,4 % avec 60 %, pour 2 316 à 2 521 tokens générés par essai, contre 2 685 pour C2 seul. L’économie est faible : C4 échoue souvent (393 essais), surtout par des écritures fausses clôturées sans hésitation, et il faut reprendre plus de la moitié des essais pour approcher C2.
- **Aiguillage par type de tâche.** C4 pour la lecture seule et C2 pour l’écriture donne 91,6 % pour 2 369 tokens générés : 12 % d’économie pour −0,4 point. Il utilise de plus l’annotation du corrigé, inconnue au moment de l’inférence ; c’est donc un plafond optimiste.

### X5 · De quoi parle un raisonnement long

Lecture des textes de raisonnement de C2 et C3 par motifs lexicaux (`grader`, `gold`, `designer`, `benchmark`, `expected answer` pour le correcteur ; `ambiguous`, `interpret` pour l’ambiguïté ; `wait`, `actually`, `hmm` pour l’hésitation). « Evaluation » et « dataset » sont exclus, car les agendas de WorkBench contiennent des réunions « performance evaluation ».

| Tokens générés par le tour | Appels | Évoque le correcteur | Évoque une ambiguïté | Mots d’hésitation par tour | Phrases répétées |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 024 ou moins | 13 375 | 1,7 % | 11,7 % | 1,8 | 0,1 % |
| 1 025 à 2 048 | 1 799 | 21,3 % | 50,4 % | 12,2 | 0,3 % |
| Plus de 2 048 | 646 | **72,1 %** | **86,2 %** | **40,3** | 0,4 % |

- **Le modèle ne boucle pas, il hésite.** Les phrases répétées restent sous 0,5 %. Les tours longs pèsent des interprétations concurrentes d’une consigne, puis cherchent laquelle le correcteur attend : « *Let me think about what the "correct" answer is in this synthetic benchmark* », « *If the grader expects 7 updates and we do nothing, we fail* », « *the gold action is likely add_customer(…)* ».
- **Ces essais réussissent moins.** 600 essais sur 3 180 évoquent le correcteur ; ils réussissent à 77,8 %, contre 95,3 % pour les autres. Les essais qui touchent le plafond de 4 096 tokens réussissent à 48,5 %, et ceux dont le plus long tour dépasse 2 048 tokens à 71,8 %.
- **Notre consigne y contribue peut-être.** Elle commence par « *Complete the requested task in the synthetic workspace* ». Le mot « synthetic » peut suffire à faire raisonner le modèle sur le benchmark plutôt que sur la demande. Ce facteur n’a pas été isolé. *Q2a l’a isolé : sans ce mot, la réussite est identique et les raisonnements qui évoquent le correcteur ne diminuent pas.*

Ce que cela suggère : quand une convention métier manque (« la tâche la plus proche », « move by 2 hours », « depuis mercredi »), le modèle la reconstruit en devinant l’intention du concepteur, et il se trompe une fois sur cinq. C’est le terrain de Q2 : donner ces conventions plutôt que plus de calcul. Les comptes reposent sur des motifs lexicaux et sur une lecture d’échantillons ; ils indiquent une tendance et ne classent pas les essais un par un.

### X6 · Parfois, raisonner nuit

Sur 8 tâches, C4 réussit au moins 2 graines sur 3 alors que C2 et C3 réunis ne réussissent qu’au plus 1 essai sur 6. Sur 3 d’entre elles, C4 réussit les 3 graines et C2 et C3 aucune. À l’inverse, 42 tâches sont réussies 3 fois par C2 et jamais par C4. Exemple : `calendar/25`, « *move by 2 hours* ». Sans raisonnement, le modèle décale l’événement de deux heures plus tard, comme le corrigé. Avec raisonnement, il débat du sens du décalage, des conflits et de la fenêtre de travail, puis choisit autre chose. Le bilan net du raisonnement est très positif, mais pas uniforme.

### X7 · Ce que la confiance peut voir

| Condition | AUROC, tous les essais (E1) | AUROC, essais avec clôture | Échecs avec clôture |
| --- | ---: | ---: | ---: |
| C0 | 0,88 | 0,60 | 82 |
| C2 | 0,76 | 0,71 | 104 |
| C4 | 0,77 | 0,76 | 371 |

L’AUROC élevée de C0 vient surtout des essais sans clôture, que n’importe quelle règle repère. Une fois l’agent arrivé à une clôture, les logprobs de la réponse, la longueur du raisonnement et le nombre de tours séparent mal les réussites des échecs. Pour Q3, l’abstention devra s’appuyer sur autre chose que la seule confiance du modèle en sa réponse : l’ambiguïté détectée dans le raisonnement est un candidat (X5).

### E3 · Coût par réussite

| Condition | Tokens générés / réussite | Tokens d’entrée hors cache / réussite | Secondes / réussite |
| --- | ---: | ---: | ---: |
| C0 | 2 244 | 16 125 | 50,1 |
| C1 | 3 403 | 12 702 | 68,9 |
| C2 | 2 920 | 14 539 | 60,2 |
| C3 | 3 174 | 12 611 | 63,5 |
| C4 | **501** | 16 152 | **15,5** |

La part servie par le cache dépend des conditions qui tournaient en même temps ; elle n’est pas une propriété de la condition. Sur l’ensemble de la campagne, le serveur a servi **72 %** des tokens d’invite depuis son cache de préfixes, à environ 525 tokens générés par seconde.

## Ce qu’on en déduit

**Pour concevoir un agent avec un modèle à raisonnement**

1. **Dimensionner le budget par tour sur la longueur naturelle du raisonnement, pas sur la réponse attendue.** Ici, le 99ᵉ centile est de 3 812 tokens et le besoin croît avec le rang du tour. Un plafond de 1 024 tokens coûtait 9 points de réussite et rendait l’agent moins reproductible ; rien ne le signalait, la réponse était simplement vide.
2. **Ne pas réparer une troncature par un nouveau tirage.** Le tour suivant tronque 2 fois sur 3. Donner de la place est la seule réparation efficace.
3. **Avant d’ajouter des candidats, vérifier que l’agent seul a la place de finir.** Sur WorkBench, l’agent seul correctement dimensionné égale le Swarm de décembre pour 28 % de ses tokens. Une comparaison d’architectures qui ne fixe pas ce point mesure surtout leur sensibilité à la troncature. *Q2a : à budget égal, Swarm garde 3 points pour 3,7 fois les tokens ; Vote n’apporte plus rien.*
4. **Le raisonnement se paie surtout en latence de queue**, pas en coût moyen : +7 % de tokens, p95 ×1,9. Pour les lectures simples, un mode sans raisonnement est 3,3 fois plus rapide sans perte, mais il écrit faux 4 fois plus souvent.
5. **Les erreurs restantes viennent de conventions implicites.** Le modèle hésite, devine l’intention du correcteur et clôt avec assurance. Expliciter les conventions métier et ne pas présenter la tâche comme un exercice sont les prochains leviers à tester.

**Pour la suite de l’étude**

1. **Q2 avec C2 comme référence** : conventions métier explicites contre ensembles, à budget suffisant. Ajouter une condition qui retire « synthetic » de la consigne. *La consigne et les ensembles à budget suffisant ont été testés dans [Q2a](../2026-12-11-q2a-workbench/README.md) ; les conventions métier restent à tester.*
2. **Q3 · abstention** : les échecs restants étant silencieux, mesurer si l’ambiguïté repérée dans le raisonnement permet de s’abstenir ou de demander une précision.
3. **Comparer les architectures de décembre à 4 096 tokens par tour.** Seul ce run dira si Vote ou Swarm gardent un gain de décision une fois la troncature neutralisée ; l’écart restant face à Swarm est au plus de 2,5 points. *Fait dans [Q2a](../2026-12-11-q2a-workbench/README.md) : Vote +0,2 point, Swarm +3,0 points.*
4. **Pour des designs couplés** (même tirage, deux conditions), il faudrait l’inférence invariante au batch de vLLM : sous charge, une graine ne reproduit pas la réponse.

## Limites

- **Un modèle (Qwen4-35B-A3B), un jeu (WorkBench) et une température (0,2).** Rien ne permet de généraliser à d’autres modèles ou à d’autres tâches.
- **Les essais d’une paire sont des tirages indépendants**, pas des trajectoires couplées. L’appariement neutralise la difficulté de la tâche, pas l’aléa du tirage.
- **La comparaison aux ensembles de décembre (X1) croise deux campagnes** : mêmes tâches, même modèle, même serveur, mais pas le même jour ni la même charge.
- **Les analyses X sont postérieures aux résultats.** Celles qui portent sur le contenu du raisonnement (X5, X6) reposent sur des motifs lexicaux et une lecture d’échantillons par un seul lecteur.
- **Le serveur est partagé** avec d’autres clients : les latences absolues dépendent du créneau.

## Reproduction

```bash
# Campagne : 5 conditions × 3 processus. campaign.env fixe RUN, SHARDS et COMMON ; URL désigne le serveur vLLM
set -a; . campaigns/2026-12-q1-workbench/campaign.env; set +a
URL=http://HOST:PORT/v1 sh scripts/run_campaign.sh campaigns/2026-12-q1-workbench/conditions.txt

# Analyse pré-enregistrée (ajouter --skip-gates pour les 4 appels sans raisonnement, voir « Écart au plan »)
python3 scripts/analyze_q1.py RUN --skip-gates --december results/2026-12-08/trials.jsonl --pilot PILOT/C0-1024-reformat.jsonl

# Analyses exploratoires et export
python3 scripts/explore_q1.py RUN --ensembles results/2026-12-08-workbench-ensembles/trials.jsonl --december results/2026-12-08/trials.jsonl
python3 scripts/export_q1.py RUN results/2026-12-10-q1-workbench
```

Les traces brutes (invites, raisonnements, réponses, logprobs résumés) pèsent 336 Mo et ne sont pas publiées. [`trials.jsonl`](trials.jsonl) garde, pour chaque essai : l’issue, la nature de l’échec, les métriques de WorkBench, les tokens (entrée, cache, sortie, raisonnement), le plus long tour, les troncatures, les tirages écartés, les réparations de format et la durée.
