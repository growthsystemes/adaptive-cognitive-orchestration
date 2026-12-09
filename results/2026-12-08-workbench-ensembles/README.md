# WorkBench · les cinq architectures sur 317 tâches communes

Run complémentaire du 8 décembre 2026 au soir. Il ajoute **Loop, Vote et Swarm** sur WorkBench, où la campagne principale ne comparait que Solo et Verifier. Pour les données tabulaires, voir le [CSV des configurations](summary.csv), les [métriques par essai](trials.jsonl) et les [diagnostics par tour](diagnostics.json).

## Conclusions

- **Le vote par tour améliore la réussite sur WorkBench.** Face à Solo, Swarm gagne **+6,94 points** (IC 95 % de +2,84 à +11,36) et Vote **+5,05 points** (de +1,26 à +9,12). Ce sont leurs plus grands écarts face à Solo sur les trois jeux, devant TaskBench (+5,00 et +3,33 points).
- **La synthèse ajoute peu au vote.** Swarm dépasse Vote de 1,89 point, un écart compatible avec zéro, pour **16,7 % de tokens** en plus et un p95 qui passe de **70,2 à 116,7 s**. Quand les trois candidats sont unanimes, le coordinateur change la directive dans **30 tours sur 686**.
- **Loop n’apporte pas de gain sur WorkBench.** La relecture avant clôture réduit les effets indésirables (**9 cas contre 15** pour Solo), mais elle double les échecs où l’état final est atteint sans réponse de clôture (**20 contre 10**).
- **Le gain se paie en tokens.** Vote consomme **3,27 fois** les tokens de Solo et Swarm **3,81 fois**, car chaque candidat relit tout l’historique à chaque tour.

## Résultats par configuration

La réussite exige l’état final attendu et une réponse de clôture. Les 317 tâches sont les mêmes pour les cinq configurations. Solo et Verifier proviennent de la [campagne du 8 décembre](../2026-12-08/README.md), restreinte à ces tâches.

| Configuration | Réussites | État conforme | Clôture présente | Cas avec effets indésirables | Tokens / essai (× Solo) | Appels / essai | p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Solo | 262/317 · 82,6 % | 272/317 | 280/317 | 15/317 | 44 207 · 1× | 4,67 | 17,4 / 51,7 s |
| Verifier | 265/317 · 83,6 % | 275/317 | 283/317 | 14/317 | 54 833 · 1,24× | 5,75 | 21,0 / 67,8 s |
| Loop | 258/317 · 81,4 % | 278/317 | 272/317 | **9/317** | 58 241 · 1,32× | 6,08 | 19,3 / 43,8 s |
| Vote | 278/317 · 87,7 % | 286/317 | 298/317 | 11/317 | 144 400 · 3,27× | 15,06 | 19,3 / 70,2 s |
| **Swarm** | **284/317 · 89,6 %** | **287/317** | **300/317** | 13/317 | 168 562 · 3,81× | 17,67 | 29,0 / 116,7 s |

Les tokens comptent l’entrée et la sortie. Les appels incluent tous les candidats et, pour Swarm, le coordinateur. Les latences de Solo et Verifier viennent d’un autre créneau sur le même serveur partagé : leur comparaison avec les trois autres configurations reste indicative.

### Écarts appariés

Les gains et pertes portent sur les mêmes tâches. Les intervalles descriptifs à 95 % viennent du bootstrap apparié par gabarit et strate du lanceur.

| Comparaison | Gains / pertes | Écart, IC 95 % |
| --- | ---: | ---: |
| Verifier vs Solo | 19 / 16 | +0,95 pt [−2,20 à 4,09] |
| Loop vs Solo | 15 / 19 | −1,26 pt [−4,73 à 2,22] |
| Vote vs Solo | 28 / 12 | **+5,05 pts [1,26 à 9,12]** |
| Swarm vs Solo | 28 / 6 | **+6,94 pts [2,84 à 11,36]** |
| Vote vs Loop | 27 / 7 | +6,31 pts [2,53 à 10,38] |
| Swarm vs Loop | 31 / 5 | +8,20 pts [4,11 à 12,58] |
| Swarm vs Vote | 14 / 8 | +1,89 pt [−0,94 à 4,42] |

Chaque réussite nette de Swarm face à Solo coûte environ **1,8 million de tokens**, contre environ **2,0 millions** pour Vote.

### Par gabarit d’actions

| Actions de référence | Tâches | Solo | Verifier | Loop | Vote | Swarm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Aucune (lecture seule) | 56 | 47 | 48 | 45 | 50 | **53** |
| Une | 200 | 175 | 181 | 174 | 180 | **187** |
| Plusieurs | 61 | 40 | 36 | 39 | **48** | 44 |

Les effets indésirables sur les tâches à plusieurs actions concernent **1 cas pour Vote**, 2 pour Loop, 5 pour Solo et Swarm, et 8 pour Verifier. Sur les tâches à une action, ils concernent 6 à 10 cas selon la configuration.

Le gain se concentre sur les tâches `multi_domain`, qui combinent plusieurs applications : **83/113 pour Solo, 90 pour Vote et 92 pour Swarm**. Les tâches `project_management` donnent 21/24 dans les cinq configurations. [Détail par famille](diagnostics.json)

## Ce qui produit le gain

**Plusieurs propositions par tour rendent l’agent plus robuste aux sorties inexploitables.** Chaque appel est plafonné à 1 024 tokens de génération avec le raisonnement activé. **12,4 %** des appels de Vote et **12,6 %** de ceux de Swarm atteignent cette limite, et 11 à 13 % des propositions de candidats sont illisibles. Avec trois candidats, une proposition perdue est compensée par les autres. Les échecs où l’état est conforme mais la clôture absente tombent de **10 pour Solo à 3 pour Swarm**. Une partie du gain relève donc de cette robustesse plutôt que d’un meilleur raisonnement.

**Les candidats s’accordent sur environ la moitié des tours.** Vote est unanime sur **725 tours sur 1 591** et Swarm sur **686 sur 1 400**. Sur ces tours unanimes, le coordinateur de Swarm reprend la même directive **625 fois**, rend une sortie illisible **31 fois** (le vote s’applique alors) et propose une autre directive **30 fois**. Ces appels représentent **11,9 % des tokens** de Swarm. Les trajectoires divergent après une directive différente : l’effet d’un arrêt à l’unanimité ne peut pas être rejoué hors ligne sur WorkBench.

**Les configurations restent proches sur les tâches faciles.** **231 tâches** sont réussies par les cinq configurations, **298** par au moins une, et **19** par aucune.

## Fonctionnement sur WorkBench

- **Loop.** L’agent agit comme Solo. Lorsqu’il propose sa clôture pour la première fois, le harnais lui demande de vérifier la tâche au regard de ses actions, de corriger si besoin, puis de conclure.
- **Vote.** À chaque tour, trois candidats voient le même historique et proposent en parallèle un appel d’outil ou une clôture. La proposition valide la plus fréquente est exécutée. Un appel est identifié par l’outil et ses arguments. L’ordre des candidats départage les égalités.
- **Swarm.** Les trois mêmes candidats, puis un quatrième appel qui choisit ou corrige la directive. Si sa sortie est invalide, le vote s’applique.

Seule la directive retenue agit sur le simulateur. Chaque configuration suit sa propre trajectoire. Chaque appel est plafonné à 1 024 tokens et à un quart du budget restant pour le tour. [Implémentation](../../benchmarks/qwen_swarm/research_workbench.py)

## Protocole

| Paramètre | Valeur |
| --- | --- |
| Modèle | Qwen4-35B-A3B, raisonnement activé, température 0,2, graine 42 |
| Budget | 35 840 tokens de génération par essai, 20 tours d’agent clôture comprise |
| Sélection | 530 tâches `holdout` de la campagne principale, dans l’ordre stratifié par gabarit de `--case-limit 530` |
| Tâches évaluées | Les 317 premières de cet ordre, qui couvrent les 53 gabarits |
| Essais | 951, soit trois configurations par tâche dans un ordre tiré au hasard, sans erreur technique |
| Exécution | Du 8 décembre 2026 à 15 h 23 UTC au même jour à 23 h 21 UTC, arrêt à la limite de 8 heures |

Le sous-ensemble reste représentatif de la sélection complète : Solo y réussit **82,6 %** des tâches, comme sur les 530. Le code exécuté correspond aux empreintes du [manifeste du run](../../datasets/2026-12-08-workbench-ensembles.json), qui liste aussi les tâches évaluées.

La commande suivante exécute la même configuration sur un endpoint local. Elle requiert la préparation décrite dans le [guide de reproduction](../../docs/REPRODUCTION.md).

```bash
.venv/bin/python benchmarks/qwen_swarm/research.py workbench --cache .cache \
  --split holdout --sample-seed 42 --seeds 42 --thinking --budget 35840 \
  --workbench-max-agent-turns 20 --arms loop swarm vote --case-limit 530 \
  --url http://127.0.0.1:8000/v1 --out local-runs/workbench-ensembles.jsonl
```

## Sources et calculs

- [`summary.csv`](summary.csv) contient une ligne par configuration sur les 317 tâches, Solo et Verifier compris. `source_run` indique le run d’origine. Les durées sont en millisecondes.
- [`trials.jsonl`](trials.jsonl) contient les 951 essais du run, au format de la campagne principale. `agent_turns`, `truncated_calls`, `invalid_candidates` et `unanimous_turns` décrivent le déroulement par tour.
- [`diagnostics.json`](diagnostics.json) donne les comparaisons appariées, les résultats par gabarit d’actions et par famille, la décomposition des échecs et l’analyse des tours unanimes.
