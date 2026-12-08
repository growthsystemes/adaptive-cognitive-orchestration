# Adaptive Cognitive Orchestration

Ce benchmark compare **cinq architectures d’orchestration du même modèle, Qwen4-35B-A3B**. Que gagne-t-on à lui faire relire son brouillon, à lui demander trois solutions en parallèle, à voter, à synthétiser ou à vérifier une action avant son exécution ? La campagne du 8 décembre 2026 mesure l’exactitude, les tokens consommés et la latence sur **1 130 cas**. Elle comprend **3 460 essais d’inférence** et **600 votes hors ligne** sur des propositions déjà enregistrées.

| Tâche et critère de réussite | Solo | Loop | Swarm | Vote | Verifier |
| --- | ---: | ---: | ---: | ---: | ---: |
| TaskBench · plan d’outils exact, dépendances et arguments compris | 104/300 | 115/300 | **119/300** | 114/300 | 107/300 |
| MuSiQue-Ans · réponse courte exacte et décision de suffisance correcte | 153/300 | **163/300** | 161/300 | 151/300 | 156/300 |
| WorkBench · état final correct et réponse de clôture présente | **438/530** | — | — | — | 437/530 |

Seuls Solo et Verifier ont été exécutés dans le simulateur WorkBench. Sur MuSiQue-Ans, les passages cités sont évalués séparément. Si l’on exige à la fois la réponse exacte et le bon ensemble de passages, **Swarm arrive en tête avec 128/300**, devant Loop à 126/300. [Rapport détaillé](results/2026-12-08/README.md) · [CSV par configuration](results/2026-12-08/summary.csv)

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
