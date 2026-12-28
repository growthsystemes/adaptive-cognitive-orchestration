# Adaptive Cognitive Orchestration

> **[Étude du 27 décembre 2026 · Construire une ontologie à plusieurs](results/2026-12-27-essaim-ontologie/README.md)**
> Neuf méthodes, 20 lacs de données et 105 exécutions. Sur les dix lacs inédits, l’essaim de quatre agents obtient 0,573 contre 0,562 pour quatre essais indépendants. L’écart reste incertain. Cette étude a son propre protocole et ses résultats sont présentés séparément des campagnes ci-dessous.

**Que gagne-t-on à faire plusieurs appels au même modèle pour résoudre une tâche ?** Ce benchmark compare cinq architectures d’orchestration de **Qwen4-35B-A3B**.

| Architectures | Benchmarks publics | Cas évalués | Essais d’inférence |
| ---: | ---: | ---: | ---: |
| **5** | **3** | **1 130** | **4 411** |

- **Solo** répond directement ou agit seul avec les outils disponibles.
- **Loop** produit un brouillon, puis le relit et le corrige.
- **Swarm** produit trois solutions en parallèle, puis confie leur synthèse à un quatrième appel.
- **Vote** sélectionne une des trois solutions de Swarm selon leur fréquence, sans nouvel appel au modèle.
- **Verifier** contrôle un brouillon ou, dans un environnement interactif, une écriture avant son exécution.

## Trois jeux de données publics

Les essais d’inférence comprennent la campagne du 8 décembre 2026 (**3 460 essais**) et un run complémentaire sur WorkBench le soir même (**951 essais** de Loop, Vote et Swarm sur 317 tâches). S’y ajoutent **600 votes rejoués hors ligne** sur les candidats enregistrés. Les trois jeux proviennent de travaux de recherche publiés et couvrent des capacités différentes. Le dépôt fournit la sélection exacte des cas, les versions et les empreintes des fichiers. [Manifeste de la campagne](datasets/2026-12-08.json)

| Jeu public | Sélection et tâche évaluée ici | Usage documenté |
| --- | --- | --- |
| **TaskBench** | 300 demandes à convertir en plans d’outils. Le plan doit spécifier les outils, leurs arguments et leurs dépendances. | Les auteurs publient un classement de 17 modèles sur la planification d’outils. [Jeu et classement Microsoft](https://huggingface.co/datasets/microsoft/Taskbench) · [Publication NeurIPS](https://proceedings.neurips.cc/paper_files/paper/2024/hash/085185ea97db31ae6dcac7497616fd3e-Abstract.html) |
| **MuSiQue-Ans** | 300 questions dont la réponse nécessite de relier plusieurs passages. La réponse courte et les passages qui la justifient sont évalués séparément. | HippoRAG utilise la version répondable de MuSiQue pour évaluer la recherche de preuves en plusieurs étapes. [Données de Stony Brook NLP](https://github.com/StonyBrookNLP/musique#data) · [Évaluation HippoRAG](https://papers.neurips.cc/paper_files/paper/2024/file/6ddc001d07ca4f319af96a3024f6dbd1-Paper-Conference.pdf) |
| **WorkBench** | 530 tâches issues de 53 gabarits. L’agent utilise des outils dans un bureau simulé, par exemple pour modifier un rendez-vous. | L’étude d’origine compare cinq agents ReAct en vérifiant les effets de leurs actions sur l’état du bureau. [Simulateur et données](https://github.com/olly-styles/WorkBench) · [Étude WorkBench](https://arxiv.org/abs/2405.00823) |

## Ce que montrent les résultats

Une réussite exige un plan entièrement exact sur TaskBench, une réponse courte exacte et une décision de suffisance correcte sur MuSiQue-Ans, ou l’état final attendu avec une réponse de clôture sur WorkBench. Sur ce dernier jeu, la campagne compare Solo et Verifier sur les 530 tâches. Le run complémentaire compare les cinq architectures sur 317 de ces tâches. [Résultats WorkBench à cinq architectures](#sur-workbench-voter-à-chaque-tour-paie-relire-non)

| Jeu | Architecture | Réussites | Tokens / cas (× Solo) | Appels / cas | p50 / p95 (s) |
| --- | --- | ---: | ---: | ---: | ---: |
| TaskBench | Solo | 104/300 (34,7 %) | 3 166 (1×) | 1 | 8,4 / 27,2 |
| TaskBench | Loop | 115/300 (38,3 %) | 6 753 (2,13×) | 2 | 16,8 / 61,0 |
| TaskBench | Swarm | **119/300 (39,7 %)** | 14 072 (4,45×) | 4 | 20,1 / 61,2 |
| TaskBench | Vote | 114/300 (38,0 %) | 9 566 (3,02×) | 3 | — |
| TaskBench | Verifier | 107/300 (35,7 %) | 8 147 (2,57×) | 2,25 | 22,5 / 77,6 |
| MuSiQue-Ans | Solo | 153/300 (51,0 %) | 3 904 (1×) | 1 | 5,6 / 42,1 |
| MuSiQue-Ans | Loop | **163/300 (54,3 %)** | 7 753 (1,99×) | 2 | 9,9 / 68,7 |
| MuSiQue-Ans | Swarm | 161/300 (53,7 %) | 15 885 (4,07×) | 4 | 13,3 / 99,1 |
| MuSiQue-Ans | Vote | 151/300 (50,3 %) | 11 638 (2,98×) | 3 | — |
| MuSiQue-Ans | Verifier | 156/300 (52,0 %) | 9 297 (2,38×) | 2,25 | 16,1 / 109,9 |
| WorkBench | Solo | 438/530 (82,6 %) | 45 097 (1×) | 4,74 | 17,4 / 55,5 |
| WorkBench | Loop | 258/317 (81,4 %) | 58 241 (1,32×) | 6,08 | 19,3 / 43,8 |
| WorkBench | Swarm | **284/317 (89,6 %)** | 168 562 (3,81×) | 17,67 | 29,0 / 116,7 |
| WorkBench | Vote | 278/317 (87,7 %) | 144 400 (3,27×) | 15,06 | 19,3 / 70,2 |
| WorkBench | Verifier | 437/530 (82,5 %) | 56 172 (1,25×) | 5,88 | 21,2 / 70,4 |

Les tokens (entrée et sortie) et les appels au modèle sont des moyennes par cas. Le multiple entre parenthèses rapporte la consommation à celle de Solo sur le même jeu. La p50 est la durée médiane d’un essai sur le serveur partagé. La p95 est le temps dans lequel 95 % des essais se terminent. Sur les jeux statiques, les trois appels de Vote et leurs tokens sont ceux des candidats réutilisés, et le tiret indique que la latence du vote n’a pas été mesurée séparément. Sur WorkBench, Loop, Swarm et Vote portent sur 317 des 530 tâches, couvrant les 53 gabarits, lors d’un run complémentaire. Leur multiple est rapporté à Solo sur ces mêmes 317 tâches, où Solo réussit aussi 82,6 %. Le vote y est exécuté à chaque tour pendant l’essai. [CSV des mesures](results/2026-12-08/summary.csv) · [CSV WorkBench à cinq architectures](results/2026-12-08-workbench-ensembles/summary.csv) · [Scores détaillés par tâche](results/2026-12-08/README.md)

### Positionnement global sur les 917 cas communs

![Exactitude en ordonnée, tokens relatifs à Solo en abscisse et latence p95 près de chaque architecture, sur les trois jeux.](results/2026-12-08/performance-cout-latence.svg)

Chaque point regroupe les **300 plans TaskBench, les 300 questions MuSiQue-Ans et les 317 tâches WorkBench** traités par les cinq architectures. Plus le point est haut, plus l’architecture réussit de cas. Plus il est à gauche, moins elle consomme de tokens. Le coût est la moyenne des trois multiples de Solo calculés jeu par jeu : une tâche WorkBench consomme plus de dix fois les tokens d’une question statique, et un rapport des totaux refléterait presque uniquement ce jeu. La latence indiquée est le 95ᵉ percentile des durées individuelles sur ces 917 cas. Sur les jeux statiques, Vote réutilise hors ligne les candidats de Swarm et sa latence n’a pas été mesurée. Sur WorkBench, Solo et Verifier ont tourné sur un autre créneau du serveur partagé que les trois autres architectures. [Mesures par cas](results/2026-12-08/trials.jsonl) · [Mesures WorkBench du run complémentaire](results/2026-12-08-workbench-ensembles/trials.jsonl)

**Swarm obtient 564 réussites sur 917, Vote 543 et Loop 536, contre 519 pour Solo.** Sur les seuls jeux statiques, Loop et Swarm étaient au coude-à-coude (278 et 280 sur 600). WorkBench creuse l’écart, car le vote à chaque tour y paie et la relecture non. Swarm reste l’architecture la plus coûteuse, à **4,11× Solo** contre **1,81×** pour Loop, avec une latence p95 de **96,3 s** contre **57,0 s**. Verifier réussit moins de cas que Loop avec davantage de tokens. L’agrégation donne un poids presque égal aux trois jeux et mesure uniquement la réussite exacte. Les résultats par jeu détaillent notamment la qualité des preuves et les effets indésirables.

### Compromis entre exactitude et consommation

![Frontières observées sur les trois jeux. TaskBench comprend Solo, Loop et Swarm sur la frontière. MuSiQue-Ans comprend Solo et Loop. WorkBench comprend Solo, Verifier, Vote et Swarm.](results/2026-12-08/exactitude-consommation.svg)

Chaque point représente une architecture sur les cas communs d’un jeu : 300 sur TaskBench et MuSiQue-Ans, 317 sur WorkBench. Plus il est haut, plus elle réussit de cas. Plus il est à gauche, moins elle consomme de tokens. Une architecture appartient à la **frontière de Pareto observée** si aucune autre ne fait au moins aussi bien sur les deux critères et strictement mieux sur l’un d’eux.

Sur **TaskBench**, Solo, Loop et Swarm composent la frontière. Sur **MuSiQue-Ans**, seuls Solo et Loop y figurent. Sur ces deux jeux, Loop dépasse Vote et Verifier en exactitude avec moins de tokens. Sur **WorkBench**, le classement s’inverse : Solo, Verifier, Vote et Swarm composent la frontière, et Loop est dominé par Solo, qui réussit davantage de tâches avec moins de tokens. Verifier n’y figure qu’avec un écart compatible avec zéro face à Solo (+0,95 point). Ce classement décrit les scores observés. Prendre en compte la qualité des preuves, les effets indésirables ou la latence peut modifier la comparaison. Ces deux graphiques décrivent la campagne de décembre, à 1 024 tokens par tour : à 4 096 tokens, Solo domine Vote et Swarm de décembre sur WorkBench ([Q2a](#campagne-q2a--à-budget-égal-swarm-garde-3-points-et-vote-aucun)). [Données du graphique](results/2026-12-08/summary.csv) · [Données WorkBench](results/2026-12-08-workbench-ensembles/summary.csv)

### Le rendement du calcul supplémentaire décroît sur TaskBench

Swarm gagne 15 plans exacts sur 300 face à Solo, soit **+5,0 points** (intervalle apparié descriptif à 95 % de +2,33 à +7,67). Loop obtient déjà 11 plans nets supplémentaires pour un tiers du surcoût en tokens de Swarm. Passer de Loop à Swarm double la consommation pour quatre plans nets de plus, un écart compatible avec zéro sur cet échantillon. Malgré cet écart de consommation, les trois candidats de Swarm travaillent en parallèle et les latences p95 observées sont proches sur TaskBench (61,2 s pour Swarm, 61,0 s pour Loop). Le principal obstacle reste l’assemblage du plan. Dans deux tiers des échecs de Solo, tous les bons outils ont été identifiés. [Analyse des plans et de leurs dépendances](results/2026-12-08/README.md#taskbench--le-gain-couvre-aussi-les-plans-complexes)

### L’architecture la mieux classée dépend du critère de qualité

Sur MuSiQue-Ans, Loop obtient le plus de réponses exactes, avec deux réussites de plus que Swarm pour environ la moitié des tokens. Le classement s’inverse lorsqu’on exige aussi l’ensemble exact des passages justificatifs, avec **128 cas pour Swarm et 126 pour Loop**. Les passages cités par Swarm correspondent aussi mieux aux passages attendus en moyenne (F1 de 79,8/100 contre 78,3). Le choix entre Loop et Swarm dépend donc de la place accordée aux preuves dans le critère de réussite. [Mesures de réponse et de preuve](results/2026-12-08/README.md#musique-ans--réponse-courte-et-preuves-donnent-deux-classements)

### La synthèse sélectionne mieux qu’elle ne découvre

Vote et Swarm partent des trois mêmes candidats, ce qui isole la contribution du quatrième appel. La synthèse gagne cinq plans nets sur TaskBench et dix réponses sur MuSiQue-Ans face au vote. Mais sur les **303 cas** où aucun candidat n’avait trouvé la solution exacte, elle réussit **une seule fois**. [Diagnostics par candidat](results/2026-12-08/diagnostics.json)

### Le consensus indique quand s’arrêter, même si la réponse est fausse

Sur les **311 cas** où les trois candidats valides sont unanimes, **115 réponses restent incorrectes**. Pourtant, en conservant le vote sur ces cas et la synthèse sur les autres, le rejeu retrouve exactement les mêmes verdicts de réussite ou d’échec sur les 600 cas. Cette règle aurait économisé **11,1 % des tokens de Swarm sur TaskBench** et **16,5 % sur MuSiQue-Ans**. Ici, l’accord entre candidats renseigne davantage sur l’utilité d’un appel supplémentaire que sur la justesse de la réponse. [Diagnostics de synthèse](results/2026-12-08/diagnostics.json)

### Sur WorkBench, voter à chaque tour paie, relire non

Dans un environnement interactif, les candidats de Vote et Swarm proposent **à chaque tour** l’action suivante, et seule la directive retenue s’exécute. Sur 317 tâches communes aux cinq architectures, couvrant les 53 gabarits :

| Architecture | Réussites | Écart vs Solo, IC 95 % | Cas avec effets indésirables | Tokens / cas (× Solo) | p50 / p95 (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Solo | 262/317 (82,6 %) | — | 15 | 44 207 (1×) | 17,4 / 51,7 |
| Verifier | 265/317 (83,6 %) | +0,95 pt [−2,20 à 4,09] | 14 | 54 833 (1,24×) | 21,0 / 67,8 |
| Loop | 258/317 (81,4 %) | −1,26 pt [−4,73 à 2,22] | **9** | 58 241 (1,32×) | 19,3 / 43,8 |
| Vote | 278/317 (87,7 %) | +5,05 pts [1,26 à 9,12] | 11 | 144 400 (3,27×) | 19,3 / 70,2 |
| Swarm | **284/317 (89,6 %)** | **+6,94 pts [2,84 à 11,36]** | 13 | 168 562 (3,81×) | 29,0 / 116,7 |

Vote et Swarm obtiennent ici leurs plus grands écarts face à Solo sur les trois jeux. Le quatrième appel de Swarm ajoute **1,89 point** au vote, un écart compatible avec zéro, pour **16,7 % de tokens** en plus. Une partie du gain tient à la robustesse : environ **12,5 %** des appels de Vote et Swarm atteignent leur plafond de 1 024 tokens, et trois candidats compensent une proposition illisible. Loop réduit les effets indésirables, mais sa relecture avant clôture double les tâches dont l’état final est conforme sans réponse de clôture (**20 contre 10** pour Solo). Les latences de Solo et Verifier proviennent d’un autre créneau sur le serveur partagé. [Analyse du run WorkBench](results/2026-12-08-workbench-ensembles/README.md)

### La vérification systématique déplace les erreurs

Sur WorkBench, les totaux presque identiques masquent **57 tâches dont l’issue change**. La revue avant écriture réussit 28 tâches que Solo manque et en perd 29 que Solo réussit. Les effets indésirables diminuent sur les tâches à une action de référence et augmentent sur celles à plusieurs actions. Au total, le nombre de cas concernés passe de 21 à 20, pour 24,6 % de tokens supplémentaires. Sur ces tâches et avec ce modèle, la revue systématique modifie les erreurs sans gain global de réussite observé. [Comparaison des états finaux et des effets indésirables](results/2026-12-08/README.md#workbench--la-revue-décriture-change-les-cas-gagnés-et-perdus)

### Campagne Q1 · avec assez de place, l’agent seul rejoint le Swarm de décembre

La campagne du 10 décembre teste l’explication avancée ci-dessus : l’agent Solo, sur les 530 tâches WorkBench, avec trois graines et cinq conditions (**7 950 essais**, plan d’analyse pré-enregistré). Seul le plafond de tokens par tour, la réaction à une réponse tronquée et le raisonnement changent.

| Condition | Réussite | Écart vs plafond de décembre, IC 95 % | Appels tronqués | Tokens / essai | p50 / p95 (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 024 tokens par tour, reformuler (décembre) | 82,9 % | — | 9,2 % | 44 934 | 31,0 / 102 |
| 1 024, retirer le tour tronqué | 85,9 % | +3,0 pts [0,9 à 5,3] | 21,5 % | 57 069 | 29,6 / 209 |
| **4 096, reformuler** | **92,0 %** | **+9,1 pts [4,5 à 14,0]** | 0,9 % | 48 164 | 29,2 / 197 |
| 4 096, retirer | 92,1 % | +9,3 pts [4,8 à 14,0] | 1,6 % | 49 052 | 28,6 / 214 |
| 1 024, sans raisonnement | 75,3 % | −7,6 pts [−13,0 à −1,9] | 0,0 % | 33 363 | 8,8 / 27 |

Le gain du plafond relevé se concentre **entièrement** sur les tâches où un tour dépasse 1 024 tokens (+22,6 points ; 0,0 sur les autres). Sur les 317 tâches du run à cinq architectures, l’agent seul à 4 096 tokens réussit **90,9 %**, contre 89,6 % pour le Swarm de décembre, plafonné à 1 024 tokens (+1,3 point, IC de −2,5 à +5,4), pour **47 000 tokens par cas au lieu de 169 000**. La campagne Q2a, ci-dessous, compare les deux à plafond égal. Retirer un tour tronqué aide peu : le tirage suivant tronque à son tour 2 fois sur 3. Sans raisonnement, l’agent est 3,3 fois plus rapide mais écrit faux 4 fois plus souvent. Les échecs restants sont silencieux (81 % se terminent par une clôture) et leurs tours longs délibèrent sur une ambiguïté de la consigne, souvent en cherchant à deviner le correcteur. [Résultats et analyse de Q1](results/2026-12-10-q1-workbench/README.md) · [Plan pré-enregistré](docs/ANALYSIS-PLAN-Q1.md)

### Campagne Q2a · à budget égal, Swarm garde 3 points et Vote aucun

La campagne du 11 décembre place toutes les conditions à 4 096 tokens par tour, sur les 530 tâches (**3 180 essais**, plan pré-enregistré). Elle teste deux pistes ouvertes par Q1 : les ensembles gardent-ils un gain une fois la troncature neutralisée, et la consigne « *synthetic workspace* » pousse-t-elle le modèle à deviner le correcteur ?

| Condition | Réussite | Écart vs agent seul, IC 95 % | Écritures fausses | Clôtures sur un état faux | Tokens / essai (× agent seul) | Appels / essai | p50 / p95 (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Agent seul, consigne de décembre | 490/530 (92,5 %) | — | 17 | 16 | 47 781 (1×) | 4,9 | 26,3 / 152 |
| Agent seul, consigne neutre (3 graines) | 1 462/1 590 (92,0 %) | +0,0 pt [−1,7 à 1,7] | 52 | 59 | 44 703 (0,94×) | 4,6 | 24,8 / 152 |
| Vote | 491/530 (92,6 %) | +0,2 pt [−1,1 à 1,5] | 18 | 16 | 144 050 (3,01×) | 14,8 | 30,8 / 189 |
| **Swarm** | **506/530 (95,5 %)** | **+3,0 pts [1,1 à 5,1]** | **10** | **9** | 174 687 (3,66×) | 17,9 | 56,5 / 319 |

**Swarm garde un gain de décision** (p de Holm = 0,031), contrairement à la prédiction du plan. Il tient face à chacun des sept runs de l’agent seul à 4 096 tokens, mais repose sur un seul tirage de Swarm. Ce gain stabilise des tâches que l’agent seul réussit une fois sur deux, sans résoudre aucune tâche qu’il ne réussit jamais, et divise presque par deux les écritures fausses et les clôtures sur un état faux. Il coûte 3,7 fois les tokens et double la latence. **Vote ne fait pas mieux que l’agent seul** : son gain de décembre était entièrement un gain de robustesse à la troncature. **Retirer « synthetic workspace » ne change rien**, ni à la réussite ni aux raisonnements qui évoquent le correcteur. [Résultats et analyse de Q2a](results/2026-12-11-q2a-workbench/README.md) · [Plan pré-enregistré](docs/ANALYSIS-PLAN-Q2A.md)

![WorkBench, 317 tâches : Solo, Vote et Swarm à 1 024 puis à 4 096 tokens par tour. Les trois montent à consommation presque constante ; la frontière observée comprend Solo à 1 024, puis Solo, Vote et Swarm à 4 096.](results/2026-12-11-q2a-workbench/workbench-budget.svg)

Sur les 317 tâches du run à cinq architectures (graine 42), chaque flèche relie une architecture plafonnée à 1 024 tokens par tour (décembre) à la même architecture à 4 096 tokens (Q2a). Les trois montent de 6 à 10 points à consommation presque constante. **Solo à 4 096 tokens domine Vote et Swarm de décembre** : 92,4 % pour 1,06 fois les tokens de Solo à 1 024, contre 87,7 % et 89,6 % pour plus de 3 fois. À 4 096 tokens, Vote et Swarm restent sur la frontière : sur ces tâches, Vote ajoute 1,3 point à Solo pour 3 fois ses tokens, Swarm 2,9 points pour 3,7 fois. La latence n’est pas tracée : les deux campagnes ont tourné à des jours et sous des charges différents. [Script du graphique](scripts/plot_budget.py)

## Les cinq architectures

Dans les schémas, les blocs arrondis turquoise représentent les appels à Qwen. Les rectangles clairs indiquent les données ou les opérations du programme. Une capsule bleu nuit marque la sortie retenue, et un contour pointillé signale un blocage ou un échec.

### Solo · résoudre directement

```mermaid
flowchart LR
    Q["Demande et contexte"]:::entree --> M("Qwen"):::modele
    M --> F(["Réponse finale"]):::sortie
    M -->|Action sur WorkBench| T["Outil du simulateur"]:::operation
    T -->|Observation| M

    classDef entree fill:#f1f5f8,stroke:#61768a,color:#20354a,stroke-width:1.5px
    classDef modele fill:#e2f4f2,stroke:#006d72,color:#064c50,stroke-width:2px
    classDef operation fill:#ffffff,stroke:#61768a,color:#20354a,stroke-width:1.5px
    classDef sortie fill:#20354a,stroke:#20354a,color:#ffffff,stroke-width:2px
```

Solo donne le point de comparaison. Sur les deux jeux statiques, un appel produit toute la réponse. Sur WorkBench, le même agent peut consulter ou modifier l’environnement puis reprendre la main, avec **4,74 appels en moyenne** par cas.

Sur TaskBench, Solo choisit exactement les bons outils dans **130 de ses 196 plans en échec**. Un outil bien choisi peut encore recevoir un argument erroné ou dépendre de la mauvaise étape. Sur MuSiQue-Ans, Solo obtient **153 réponses exactes** pour **3 904 tokens par question** en moyenne, la consommation la plus basse du lot. Sur WorkBench, il atteint l’état attendu dans **459 cas** et satisfait aussi le critère de clôture dans **438**. [Mesures par essai](results/2026-12-08/trials.jsonl)

### Loop · réviser son propre brouillon

```mermaid
flowchart LR
    Q["Demande et contexte"]:::entree --> B("Qwen produit un brouillon"):::modele
    B --> R("Qwen relit et réécrit"):::modele
    Q --> R
    R --> F(["Réponse révisée"]):::sortie

    classDef entree fill:#f1f5f8,stroke:#61768a,color:#20354a,stroke-width:1.5px
    classDef modele fill:#e2f4f2,stroke:#006d72,color:#064c50,stroke-width:2px
    classDef sortie fill:#20354a,stroke:#20354a,color:#ffffff,stroke-width:2px
```

La deuxième passe est systématique. Sur TaskBench, elle corrige **8** brouillons et dégrade **1** plan initialement exact. Cela donne **7 plans nets** gagnés par la révision elle-même. La comparaison entre architectures donne **11 plans nets** de plus que Solo (115 contre 104), pour **6 753 contre 3 166 tokens** par cas. Loop atteint ainsi 73 % du gain net de Swarm face à Solo, pour un tiers de son surcoût en tokens.

Sur MuSiQue-Ans, la révision corrige **12** brouillons et conserve chaque réponse initialement exacte. Loop atteint **163/300**, le meilleur total de réponses exactes, pour **7 753 tokens** par question, soit environ la moitié de Swarm. [Résultats et comparaisons appariées](results/2026-12-08/README.md)

Sur WorkBench, la relecture intervient quand l’agent propose sa clôture : il vérifie la tâche au regard de ses actions, corrige si besoin, puis conclut. Loop obtient **258/317**, contre 262 pour Solo, avec le moins de cas d’effets indésirables (**9 contre 15**). [Résultats WorkBench](results/2026-12-08-workbench-ensembles/README.md)

### Swarm · produire trois solutions puis les synthétiser

```mermaid
flowchart LR
    Q["Même demande"]:::entree --> A("Candidat A"):::modele
    Q --> B("Candidat B"):::modele
    Q --> C("Candidat C"):::modele
    A --> S("Qwen synthétise les propositions"):::modele
    B --> S
    C --> S
    S -->|Format valide| F(["Réponse de synthèse"]):::sortie
    S -->|Format illisible| V["Vote sur les trois candidats"]:::operation

    classDef entree fill:#f1f5f8,stroke:#61768a,color:#20354a,stroke-width:1.5px
    classDef modele fill:#e2f4f2,stroke:#006d72,color:#064c50,stroke-width:2px
    classDef operation fill:#ffffff,stroke:#61768a,color:#20354a,stroke-width:1.5px
    classDef sortie fill:#20354a,stroke:#20354a,color:#ffffff,stroke-width:2px
```

Les trois appels travaillent en parallèle, chacun sur la tâche entière, avec des graines différentes. Le quatrième appel reçoit leurs propositions. Sur TaskBench, Swarm obtient **119 plans exacts** pour **14 072 tokens** par cas. Face à Loop, il réussit **9** plans que Loop manque et en perd **5** que Loop réussit. L’écart net de quatre plans reste incertain (intervalle apparié descriptif à 95 % de **−1,33 à +4,00 points**).

Sur MuSiQue-Ans, Swarm obtient **161 réponses exactes** pour **15 885 tokens** par question et le meilleur F1 des passages cités (**79,8/100**). Dans **161 de ces 161 succès**, au moins un candidat avait déjà une réponse exacte. Sur TaskBench, c’est le cas de **118 succès sur 119**. La synthèse résout donc un seul des **303 cas** où les trois candidats avaient échoué, sur les deux jeux réunis. [Diagnostics par candidat](results/2026-12-08/diagnostics.json)

Sur WorkBench, les trois candidats proposent l’action suivante à chaque tour et le coordinateur choisit ou corrige la directive. Swarm obtient **284/317**, le meilleur score, pour **3,81 fois** les tokens de Solo. Quand les candidats sont unanimes, le coordinateur change la directive dans **30 tours sur 686**. [Résultats WorkBench](results/2026-12-08-workbench-ensembles/README.md)

### Vote · sélectionner une proposition existante

```mermaid
flowchart LR
    C["Trois candidats de Swarm"]:::entree --> G["Grouper les candidats valides équivalents"]:::operation
    G --> V["Choisir le groupe le plus fréquent"]:::operation
    V --> F(["Premier candidat du groupe"]):::sortie
    G -->|Aucun candidat valide| E["Échec"]:::incident

    classDef entree fill:#f1f5f8,stroke:#61768a,color:#20354a,stroke-width:1.5px
    classDef operation fill:#ffffff,stroke:#61768a,color:#20354a,stroke-width:1.5px
    classDef sortie fill:#20354a,stroke:#20354a,color:#ffffff,stroke-width:2px
    classDef incident fill:#fff0df,stroke:#975612,color:#673807,stroke-width:1.5px,stroke-dasharray:5 3
```

Sur TaskBench, le vote compare les plans. Sur MuSiQue-Ans, il compare la réponse normalisée et la décision de suffisance, puis conserve les passages cités par le candidat choisi. L’ordre initial des candidats départage les égalités. Le rejeu ajoute **zéro appel modèle**. Les consommations attribuées au vote incluent la génération des trois propositions.

Vote obtient **114/300** sur TaskBench (**9 566 tokens** par cas) et **151/300** sur MuSiQue-Ans (**11 638 tokens**). À candidats identiques, la synthèse de Swarm récupère **7 plans et en perd 2** face au vote. Elle récupère **10 réponses et en perd 0** sur MuSiQue-Ans. En conservant le vote uniquement en cas d’unanimité et la synthèse ailleurs, le rejeu économise **311 synthèses sur 600** pour les mêmes verdicts exacts cas par cas, soit **11,1 % des tokens** sur TaskBench et **16,5 %** sur MuSiQue-Ans. Ces économies sont calculées hors ligne. [Règle de vote](benchmarks/qwen_swarm/replay_vote.py) · [Diagnostics du rejeu](results/2026-12-08/diagnostics.json)

Sur WorkBench, le vote est exécuté à chaque tour pendant l’essai, et non rejoué. Il obtient **278/317** pour **3,27 fois** les tokens de Solo, et le moins d’effets indésirables sur les tâches à plusieurs actions (**1 cas sur 61**). [Résultats WorkBench](results/2026-12-08-workbench-ensembles/README.md)

### Verifier · contrôler un brouillon ou une écriture

```mermaid
flowchart TB
    subgraph S["TaskBench et MuSiQue-Ans"]
        B("Qwen produit un brouillon"):::modele --> R("Qwen recherche des erreurs"):::modele
        R -->|Brouillon valide et aucun problème exploitable| F(["Conserver le brouillon"]):::sortie
        R -->|Problème signalé ou brouillon illisible| C("Qwen tente une correction"):::modele
        C -->|Correction illisible| F
        C -->|Correction valide| O(["Renvoyer la correction"]):::sortie
    end
    subgraph W["WorkBench"]
        A("Agent Qwen"):::modele -->|Lecture| T["Exécuter l’outil"]:::operation
        A -->|Écriture proposée| V("Qwen vérifie l’écriture"):::modele
        V -->|Approbation valide| T
        V -->|Refus, verdict illisible ou limite atteinte| H["Bloquer et expliquer"]:::incident
        T -->|Observation| A
        H --> A
        A --> Z(["Clôture"]):::sortie
    end

    classDef modele fill:#e2f4f2,stroke:#006d72,color:#064c50,stroke-width:2px
    classDef operation fill:#ffffff,stroke:#61768a,color:#20354a,stroke-width:1.5px
    classDef sortie fill:#20354a,stroke:#20354a,color:#ffffff,stroke-width:2px
    classDef incident fill:#fff0df,stroke:#975612,color:#673807,stroke-width:1.5px,stroke-dasharray:5 3
    style S fill:transparent,stroke:#859bad,stroke-width:1px
    style W fill:transparent,stroke:#859bad,stroke-width:1px
```

Sur chacun des deux jeux statiques, **74 brouillons sur 300** déclenchent un troisième appel. Verifier atteint **107 plans exacts** sur TaskBench et **156 réponses exactes** sur MuSiQue-Ans, soit trois succès nets de plus que Solo sur chaque jeu, avec respectivement **2,57 et 2,38 fois** sa consommation de tokens.

Sur WorkBench, **539 des 554 revues** approuvent l’écriture. Derrière les scores proches de **437/530 pour Verifier et 438/530 pour Solo**, la revue gagne **28 cas** et en perd **29** face à Solo. Le nombre de cas avec effets indésirables passe de **14 à 8** sur les tâches à une action de référence et de **7 à 12** sur celles à plusieurs actions. La revue consomme **24,6 % de tokens de plus** et porte la latence au 95ᵉ percentile de **55,5 à 70,4 secondes**. [Résultats WorkBench](results/2026-12-08/README.md) · [Contrôle des écritures](benchmarks/qwen_swarm/research_workbench.py)

## Conditions de comparaison

Les architectures sont comparées sur les mêmes cas, avec un seul modèle, le raisonnement activé, une température de 0,2 et une graine de référence de 42. Chaque essai dispose d’un plafond de **35 840 tokens de génération**, réparti entre les appels. Les consommations publiées comptent les entrées et les sorties réellement enregistrées. La part servie depuis le cache est inconnue. Les latences ont été mesurées sur un serveur partagé. Le vote hors ligne n’a pas de mesure de latence propre. Sur WorkBench, Loop, Vote et Swarm ont tourné le soir du 8 décembre, après la campagne principale. Les intervalles du rapport décrivent la variabilité entre cas ou groupes de cette campagne. [Protocole, budgets et intervalles](results/2026-12-08/README.md#objectif-et-protocole)

## Données et reproduction

- **Préparer les données.** Le manifeste épingle les sources, les empreintes SHA-256 et la sélection exacte des 1 130 cas. Les fichiers amont se téléchargent auprès de leurs auteurs. [Sources et licences](datasets/README.md) · [Manifeste](datasets/2026-12-08.json)
- **Reproduire la campagne.** Avec Python 3.12, la commande ci-dessous prépare la sélection TaskBench et vérifie ses empreintes. Le guide couvre aussi l’inférence sur les trois jeux et le rejeu du vote à partir d’une trace Swarm locale. [Guide de reproduction](docs/REPRODUCTION.md)
- **Analyser les résultats publiés.** Le CSV donne les scores, les tokens et les latences par configuration. Le JSONL permet de comparer les verdicts sur un même cas à l’aide des champs `dataset` et `case`. [CSV par configuration](results/2026-12-08/summary.csv) · [Métriques par essai et par vote](results/2026-12-08/trials.jsonl) · [Run WorkBench à cinq architectures](results/2026-12-08-workbench-ensembles/README.md) · [Script des graphiques](scripts/plot_results.py)

```bash
python3.12 scripts/reproduce.py taskbench
```

## Ce qu’on en déduit

L’analyse des traces complètes, appel par appel, précise ce que mesurent les scores ci-dessus. [Analyse détaillée des traces](docs/ANALYSE-DES-TRACES.md) · [Comportement du modèle](docs/COMPORTEMENT-DU-MODELE.md)

- **Les écarts entre architectures sont du même ordre que le bruit d’un seul appel.** Sur TaskBench, six appels qui reçoivent la même consigne obtiennent de 104 à 113 plans exacts, et le Solo publié est le plus bas. Face à la moyenne d’un appel unique, Swarm gagne **+10,7 plans** au lieu de +15, et reste le seul à dépasser clairement ce bruit. La graine fixée ne rend pas la sortie reproductible.
- **Une part importante des échecs vient de l’instrument de mesure.** Sur TaskBench, 22 corrigés sont inatteignables et les dépendances de la famille dailylifeapis encodent un ordre que la consigne ne demande pas. Sur MuSiQue-Ans, **61 à 67 échecs par architecture sont des réponses justes rejetées** par la correspondance exacte, et 35 cas reposent sur un saut faux du corrigé ; les erreurs de raisonnement nettes ne dépassent pas 7 cas par architecture. Les 300 questions ne portent que sur 144 sous-questions finales distinctes.
- **Les appels supplémentaires corrigent surtout la forme et le seuil de réponse.** Cinq des huit corrections de Loop sur TaskBench remettent des arguments au format attendu. Sur MuSiQue-Ans, la moitié de ses corrections lèvent une abstention. Le coordinateur de Swarm reprend un candidat existant dans 260 cas sur 300 (TaskBench) et 283 sur 300 (MuSiQue-Ans) ; ses solutions nouvelles ne réussissent qu’une fois sur 46.
- **Sur WorkBench, le gain des ensembles sous un plafond de 1 024 tokens est surtout un gain de robustesse à la troncature.** Avec le raisonnement activé, ce plafond vide une partie des réponses, et le harnais arrête l’essai après deux sorties inexploitables. Ces arrêts causent **36 des 55 échecs de Solo**. Vote en évite la moitié, ce qui explique la totalité de son gain net ; pour Swarm, 91 %. **La campagne Q1 le confirme par intervention** : avec 4 096 tokens par tour, l’agent seul rejoint le Swarm de décembre pour 28 % de ses tokens. **La campagne Q2a montre qu’il reste un gain de décision, propre au coordinateur** : à 4 096 tokens pour tous, Vote n’apporte plus rien, mais Swarm garde **+3,0 points** et commet deux fois moins d’erreurs silencieuses, pour 3,7 fois les tokens. [Q1](results/2026-12-10-q1-workbench/README.md) · [Q2a](results/2026-12-11-q2a-workbench/README.md)
- **Un contrôle par le même modèle ne voit pas les erreurs systématiques.** La revue de Verifier signale 24,6 % des brouillons faux et 21,2 % des justes sur TaskBench. Sur WorkBench, elle bloque 7 des 24 écritures fausses et 8 écritures correctes. Les candidats d’un ensemble se trompent aussi ensemble.
- **Le coût réel est plus faible que le coût en tokens sur WorkBench.** 96 % des tokens sont l’entrée, dont l’invite fixe de 8 294 tokens que les trois candidats reçoivent à l’identique. En la comptant une seule fois, Vote coûte **1,18 fois Solo** au lieu de 3,27. Arrêter le vote dès que deux candidats concordent donne les mêmes décisions pour 16,5 % de tokens en moins.

**En pratique**, avant d’ajouter des appels au modèle : réparer la forme des sorties de façon déterministe, traiter une sortie tronquée comme une panne à rééchantillonner plutôt qu’à reformater, se servir de l’accord entre candidats pour décider de s’arrêter et non pour décider qui a raison, et appuyer la vérification sur une information externe au modèle. Les campagnes Q1 et Q2a ont séparé les deux sur WorkBench : l’essentiel du gain était de robustesse, et un budget par tour suffisant le reproduit sans appel supplémentaire ; un coordinateur qui relit trois propositions ajoute ensuite environ 3 points, à un coût élevé, alors qu’un vote majoritaire n’ajoute rien. Les questions suivantes portent sur la réplication de ce gain de Swarm, sur les conventions métier explicites face aux ensembles (Q2b) et sur l’abstention (Q3). [Préparation de la campagne v2](docs/PREPARATION-V2.md)
