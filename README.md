# Adaptive Cognitive Orchestration

**Que gagne-t-on à faire plusieurs appels au même modèle pour résoudre une tâche ?** Ce benchmark compare cinq architectures d’orchestration de **Qwen4-35B-A3B**.

- **Solo** répond directement ou agit seul avec les outils disponibles.
- **Loop** produit un brouillon, puis le relit et le corrige.
- **Swarm** produit trois solutions en parallèle, puis confie leur synthèse à un quatrième appel.
- **Vote** sélectionne une des trois solutions de Swarm selon leur fréquence, sans nouvel appel au modèle.
- **Verifier** contrôle un brouillon ou, dans un environnement interactif, une écriture avant son exécution.

## Trois jeux de données publics

La campagne du 8 décembre 2026 réunit **1 130 cas, 3 460 essais d’inférence et 600 votes rejoués hors ligne**. Les trois jeux proviennent de travaux de recherche publiés et couvrent des capacités différentes. Le dépôt fournit la sélection exacte des cas, les versions et les empreintes des fichiers. [Manifeste de la campagne](datasets/2026-12-08.json)

| Jeu public | Sélection et tâche évaluée ici | Usage documenté |
| --- | --- | --- |
| **TaskBench** | 300 demandes à convertir en plans d’outils. Le plan doit spécifier les outils, leurs arguments et leurs dépendances. | Les auteurs publient un classement de 17 modèles sur la planification d’outils. [Jeu et classement Microsoft](https://huggingface.co/datasets/microsoft/Taskbench) · [Publication NeurIPS](https://proceedings.neurips.cc/paper_files/paper/2024/hash/085185ea97db31ae6dcac7497616fd3e-Abstract.html) |
| **MuSiQue-Ans** | 300 questions dont la réponse nécessite de relier plusieurs passages. La réponse courte et les passages qui la justifient sont évalués séparément. | HippoRAG utilise la version répondable de MuSiQue pour évaluer la recherche de preuves en plusieurs étapes. [Données de Stony Brook NLP](https://github.com/StonyBrookNLP/musique#data) · [Évaluation HippoRAG](https://papers.neurips.cc/paper_files/paper/2024/file/6ddc001d07ca4f319af96a3024f6dbd1-Paper-Conference.pdf) |
| **WorkBench** | 530 tâches issues de 53 gabarits. L’agent utilise des outils dans un bureau simulé, par exemple pour modifier un rendez-vous. | L’étude d’origine compare cinq agents ReAct en vérifiant les effets de leurs actions sur l’état du bureau. [Simulateur et données](https://github.com/olly-styles/WorkBench) · [Étude WorkBench](https://arxiv.org/abs/2405.00823) |

## Ce que montrent les résultats

Une réussite exige un plan entièrement exact sur TaskBench, une réponse courte exacte et une décision de suffisance correcte sur MuSiQue-Ans, ou l’état final attendu avec une réponse de clôture sur WorkBench. Sur ce dernier jeu, la campagne compare uniquement Solo et Verifier.

| Jeu | Architecture | Réussites | Tokens / cas | Appels / cas | Latence p50 (s) | Latence p95 (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| TaskBench | Solo | 104/300 (34,7 %) | 3 166 | 1 | 8,4 | 27,2 |
| TaskBench | Loop | 115/300 (38,3 %) | 6 753 | 2 | 16,8 | 61,0 |
| TaskBench | Swarm | **119/300 (39,7 %)** | 14 072 | 4 | 20,1 | 61,2 |
| TaskBench | Vote | 114/300 (38,0 %) | 9 566 | 3 | — | — |
| TaskBench | Verifier | 107/300 (35,7 %) | 8 147 | 2,25 | 22,5 | 77,6 |
| MuSiQue-Ans | Solo | 153/300 (51,0 %) | 3 904 | 1 | 5,6 | 42,1 |
| MuSiQue-Ans | Loop | **163/300 (54,3 %)** | 7 753 | 2 | 9,9 | 68,7 |
| MuSiQue-Ans | Swarm | 161/300 (53,7 %) | 15 885 | 4 | 13,3 | 99,1 |
| MuSiQue-Ans | Vote | 151/300 (50,3 %) | 11 638 | 3 | — | — |
| MuSiQue-Ans | Verifier | 156/300 (52,0 %) | 9 297 | 2,25 | 16,1 | 109,9 |
| WorkBench | Solo | **438/530 (82,6 %)** | 45 097 | 4,74 | 17,4 | 55,5 |
| WorkBench | Verifier | 437/530 (82,5 %) | 56 172 | 5,88 | 21,2 | 70,4 |

Les tokens (entrée et sortie) et les appels au modèle sont des moyennes par cas. La p50 est la durée médiane d’un essai sur le serveur partagé. La p95 est le temps dans lequel 95 % des essais se terminent. Pour Vote, les trois appels et leurs tokens sont ceux des candidats réutilisés. Le tiret indique que la latence du vote n’a pas été mesurée séparément. [CSV des mesures](results/2026-12-08/summary.csv) · [Scores détaillés par tâche](results/2026-12-08/README.md)

**Planifier des appels d’outils.** Swarm gagne 15 plans exacts sur 300 face à Solo, soit **+5,0 points** (intervalle apparié descriptif à 95 % de +2,33 à +7,67). Loop obtient déjà 11 plans nets supplémentaires pour un tiers du surcoût en tokens de Swarm. Passer de Loop à Swarm double la consommation pour quatre plans nets de plus, un écart compatible avec zéro sur cet échantillon. Malgré cet écart de consommation, les trois candidats de Swarm travaillent en parallèle et les latences p95 observées sont proches sur TaskBench (61,2 s pour Swarm, 61,0 s pour Loop). Le principal obstacle reste l’assemblage du plan. Dans deux tiers des échecs de Solo, tous les bons outils ont été identifiés. [Analyse des plans et de leurs dépendances](results/2026-12-08/README.md#taskbench--le-gain-couvre-aussi-les-plans-complexes)

**Répondre et justifier sa réponse.** Sur MuSiQue-Ans, Loop obtient le plus de réponses exactes, avec deux réussites de plus que Swarm pour environ la moitié des tokens. Le classement s’inverse lorsqu’on exige aussi l’ensemble exact des passages justificatifs, avec **128 cas pour Swarm et 126 pour Loop**. Les passages cités par Swarm correspondent aussi mieux aux passages attendus en moyenne (F1 de 79,8/100 contre 78,3). Le choix entre Loop et Swarm dépend donc de la place accordée aux preuves dans le critère de réussite. [Mesures de réponse et de preuve](results/2026-12-08/README.md#musique-ans--réponse-courte-et-preuves-donnent-deux-classements)

**Comprendre l’apport de la synthèse.** Vote et Swarm partent des trois mêmes candidats, ce qui isole la contribution du quatrième appel. La synthèse gagne cinq plans nets sur TaskBench et dix réponses sur MuSiQue-Ans face au vote. Mais sur les **303 cas** où aucun candidat n’avait trouvé la solution exacte, elle réussit **une seule fois**. En cas d’unanimité, garder directement la proposition choisie par le vote aurait évité 311 synthèses sur 600, sans changer un seul verdict exact en rejeu. Les trois candidats étaient pourtant unanimes *et dans l’erreur* sur 115 de ces cas. Sur ce lot, l’unanimité prédit donc la stabilité du verdict après synthèse, y compris lorsque la réponse est fausse. [Diagnostics de synthèse](results/2026-12-08/diagnostics.json)

**Vérifier avant d’agir.** Sur WorkBench, les totaux presque identiques masquent **57 tâches dont l’issue change**. La revue avant écriture réussit 28 tâches que Solo manque et en perd 29 que Solo réussit. Les effets indésirables diminuent sur les tâches à une action de référence et augmentent sur celles à plusieurs actions. Au total, le nombre de cas concernés passe de 21 à 20, pour 24,6 % de tokens supplémentaires. Sur ces tâches et avec ce modèle, la revue systématique modifie les erreurs sans gain global de réussite observé. [Comparaison des états finaux et des effets indésirables](results/2026-12-08/README.md#workbench--la-revue-décriture-change-les-cas-gagnés-et-perdus)

## Les cinq architectures

### Solo · résoudre directement

```mermaid
flowchart LR
    Q["Demande et contexte"] --> M["Qwen"]
    M --> F["Réponse finale"]
    M -->|Action sur WorkBench| T["Outil du simulateur"]
    T -->|Observation| M
```

Solo donne le point de comparaison. Sur les deux jeux statiques, un appel produit toute la réponse. Sur WorkBench, le même agent peut consulter ou modifier l’environnement puis reprendre la main, avec **4,74 appels en moyenne** par cas.

Sur TaskBench, Solo choisit exactement les bons outils dans **130 de ses 196 plans en échec**. Un outil bien choisi peut encore recevoir un argument erroné ou dépendre de la mauvaise étape. Sur MuSiQue-Ans, Solo obtient **153 réponses exactes** pour **3 904 tokens par question** en moyenne, la consommation la plus basse du lot. Sur WorkBench, il atteint l’état attendu dans **459 cas** et satisfait aussi le critère de clôture dans **438**. [Mesures par essai](results/2026-12-08/trials.jsonl)

### Loop · réviser son propre brouillon

```mermaid
flowchart LR
    Q["Demande et contexte"] --> B["Qwen produit un brouillon"]
    B --> R["Qwen relit et réécrit"]
    Q --> R
    R --> F["Réponse révisée"]
```

La deuxième passe est systématique. Sur TaskBench, elle corrige **8** brouillons et dégrade **1** plan initialement exact. Cela donne **7 plans nets** gagnés par la révision elle-même. La comparaison entre architectures donne **11 plans nets** de plus que Solo (115 contre 104), pour **6 753 contre 3 166 tokens** par cas. Loop atteint ainsi 73 % du gain net de Swarm face à Solo, pour un tiers de son surcoût en tokens.

Sur MuSiQue-Ans, la révision corrige **12** brouillons et conserve chaque réponse initialement exacte. Loop atteint **163/300**, le meilleur total de réponses exactes, pour **7 753 tokens** par question, soit environ la moitié de Swarm. [Résultats et comparaisons appariées](results/2026-12-08/README.md)

### Swarm · produire trois solutions puis les synthétiser

```mermaid
flowchart LR
    Q["Même demande"] --> A["Candidat A"]
    Q --> B["Candidat B"]
    Q --> C["Candidat C"]
    A --> S["Qwen synthétise avec la demande et son contexte"]
    B --> S
    C --> S
    S -->|Format valide| F["Réponse de synthèse"]
    S -->|Format illisible| V["Vote sur les trois candidats"]
```

Les trois appels travaillent en parallèle, chacun sur la tâche entière, avec des graines différentes. Le quatrième appel reçoit leurs propositions. Sur TaskBench, Swarm obtient **119 plans exacts** pour **14 072 tokens** par cas. Face à Loop, il réussit **9** plans que Loop manque et en perd **5** que Loop réussit. L’écart net de quatre plans reste incertain (intervalle apparié descriptif à 95 % de **−1,33 à +4,00 points**).

Sur MuSiQue-Ans, Swarm obtient **161 réponses exactes** pour **15 885 tokens** par question et le meilleur F1 des passages cités (**79,8/100**). Dans **161 de ces 161 succès**, au moins un candidat avait déjà une réponse exacte. Sur TaskBench, c’est le cas de **118 succès sur 119**. La synthèse résout donc un seul des **303 cas** où les trois candidats avaient échoué, sur les deux jeux réunis. [Diagnostics par candidat](results/2026-12-08/diagnostics.json)

### Vote · sélectionner une proposition existante

```mermaid
flowchart LR
    C["Trois candidats enregistrés par Swarm"] --> G["Grouper les propositions valides équivalentes"]
    G --> V["Choisir le groupe le plus fréquent"]
    V --> F["Renvoyer le premier candidat de ce groupe"]
    G -->|Aucun candidat valide| E["Échec"]
```

Sur TaskBench, le vote compare les plans. Sur MuSiQue-Ans, il compare la réponse normalisée et la décision de suffisance, puis conserve les passages cités par le candidat choisi. L’ordre initial des candidats départage les égalités. Le rejeu ajoute **zéro appel modèle**. Les consommations attribuées au vote incluent la génération des trois propositions.

Vote obtient **114/300** sur TaskBench (**9 566 tokens** par cas) et **151/300** sur MuSiQue-Ans (**11 638 tokens**). À candidats identiques, la synthèse de Swarm récupère **7 plans et en perd 2** face au vote. Elle récupère **10 réponses et en perd 0** sur MuSiQue-Ans. En conservant le vote uniquement en cas d’unanimité et la synthèse ailleurs, le rejeu économise **311 synthèses sur 600** pour les mêmes verdicts exacts cas par cas, soit **11,1 % des tokens** sur TaskBench et **16,5 %** sur MuSiQue-Ans. Ces économies sont calculées hors ligne. [Règle de vote](benchmarks/qwen_swarm/replay_vote.py) · [Diagnostics du rejeu](results/2026-12-08/diagnostics.json)

### Verifier · contrôler un brouillon ou une écriture

```mermaid
flowchart TB
    subgraph S["TaskBench et MuSiQue-Ans"]
        B["Qwen produit un brouillon"] --> R["Qwen recherche des erreurs"]
        R -->|Brouillon valide et aucun problème exploitable| F["Conserver le brouillon"]
        R -->|Problème signalé ou brouillon illisible| C["Qwen tente une correction"]
        C -->|Correction illisible| F
        C -->|Correction valide| O["Renvoyer la correction"]
    end
    subgraph W["WorkBench"]
        A["Agent"] -->|Lecture| T["Exécuter l’outil"]
        A -->|Écriture proposée| V["Contrôle avant exécution"]
        V -->|Approbation valide| T
        V -->|Refus, verdict illisible ou limite atteinte| H["Bloquer et expliquer"]
        T -->|Observation| A
        H --> A
        A --> Z["Clôture"]
    end
```

Sur chacun des deux jeux statiques, **74 brouillons sur 300** déclenchent un troisième appel. Verifier atteint **107 plans exacts** sur TaskBench et **156 réponses exactes** sur MuSiQue-Ans, soit trois succès nets de plus que Solo sur chaque jeu, avec respectivement **2,57 et 2,38 fois** sa consommation de tokens.

Sur WorkBench, **539 des 554 revues** approuvent l’écriture. Derrière les scores proches de **437/530 pour Verifier et 438/530 pour Solo**, la revue gagne **28 cas** et en perd **29** face à Solo. Le nombre de cas avec effets indésirables passe de **14 à 8** sur les tâches à une action de référence et de **7 à 12** sur celles à plusieurs actions. La revue consomme **24,6 % de tokens de plus** et porte la latence au 95ᵉ percentile de **55,5 à 70,4 secondes**. [Résultats WorkBench](results/2026-12-08/README.md) · [Contrôle des écritures](benchmarks/qwen_swarm/research_workbench.py)

## Conditions de comparaison

Les architectures sont comparées sur les mêmes cas, avec un seul modèle, le raisonnement activé, une température de 0,2 et une graine de référence de 42. Chaque essai dispose d’un plafond de **35 840 tokens de génération**, réparti entre les appels. Les consommations publiées comptent les entrées et les sorties réellement enregistrées. La part servie depuis le cache est inconnue. Les latences ont été mesurées sur un serveur partagé. Le vote hors ligne n’a pas de mesure de latence propre. Les intervalles du rapport décrivent la variabilité entre cas ou groupes de cette campagne. [Protocole, budgets et intervalles](results/2026-12-08/README.md#objectif-et-protocole)

## Données et reproduction

- **Préparer les données.** Le manifeste épingle les sources, les empreintes SHA-256 et la sélection exacte des 1 130 cas. Les fichiers amont se téléchargent auprès de leurs auteurs. [Sources et licences](datasets/README.md) · [Manifeste](datasets/2026-12-08.json)
- **Reproduire la campagne.** Avec Python 3.12, la commande ci-dessous prépare la sélection TaskBench et vérifie ses empreintes. Le guide couvre aussi l’inférence sur les trois jeux et le rejeu du vote à partir d’une trace Swarm locale. [Guide de reproduction](docs/REPRODUCTION.md)
- **Analyser les résultats publiés.** Le CSV donne les scores, les tokens et les latences par configuration. Le JSONL permet de comparer les verdicts sur un même cas à l’aide des champs `dataset` et `case`. [CSV par configuration](results/2026-12-08/summary.csv) · [Métriques par essai et par vote](results/2026-12-08/trials.jsonl)

```bash
python3.12 scripts/reproduce.py taskbench
```
