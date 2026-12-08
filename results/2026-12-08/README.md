# Qwen4 Swarm · quand la collaboration vaut-elle son coût ?

Analyse de la campagne sur TaskBench, MuSiQue-Ans et WorkBench du 7 au 8 décembre 2026. Pour les données tabulaires, voir le [CSV des configurations](summary.csv), les [métriques par essai](trials.jsonl) et les [diagnostics de synthèse](diagnostics.json).

## Conclusions

- **TaskBench** — Swarm apporte **+5,0 points** de plans exacts face à Solo. Le gain tient sur les **220 groupes nouveaux** (+4,55 points) et s’accompagne d’un meilleur score sur les arguments et les dépendances. Face à Solo, **Loop gagne 11 cas nets et Swarm en gagne 15**. Loop consomme **48 %** des tokens de Swarm. L’écart apparié entre Loop et Swarm reste incertain.
- **MuSiQue-Ans** — Loop donne le meilleur total de réponses exactes, **163/300**, avec près de la moitié des tokens de Swarm. Swarm obtient le meilleur **Support F1**, **79,8 contre 78,3 pour Loop et 75,5 pour Solo**. Le choix dépend de la valeur accordée à l’exactitude de la réponse courte et à la qualité des preuves.
- **WorkBench** — La revue systématique avant écriture laisse la réussite globale presque identique, **437/530 contre 438/530**, et ajoute **24,6 % de tokens**. Les cas à une action de référence affichent **8 effets indésirables contre 14**, tandis que ceux à plusieurs actions en affichent **12 contre 7**. Cette différence par type de tâche mérite une validation dédiée avant de définir quand activer la revue.
- **Routage** — En rejeu, déclencher la synthèse uniquement quand les trois candidats divergent au sens du vote, ou qu’un candidat est invalide, **préserve le verdict exact de tous les cas** des deux jeux statiques. Cela évite **311 appels de synthèse sur 600** et économise **11,1 % des tokens de Swarm sur TaskBench et 16,5 % sur MuSiQue-Ans**. Ce résultat porte sur les candidats déjà produits et demande une validation sur un nouveau lot.

## Résultats par benchmark et par configuration

Les configurations orchestrent le même modèle Qwen de différentes façons. Les tableaux comparent les résultats de chaque configuration. [Voir le fonctionnement détaillé de Solo, Loop, Swarm, Vote et Verifier](#fonctionnement-des-configurations).

Les **tokens** et les **appels modèle** sont des moyennes par essai. Les tokens incluent l’entrée et la sortie. Leur multiple de Solo donne un coût relatif dans chaque benchmark. Le coût en euros reste à établir. Les temps **p50 / p95** indiquent la durée médiane et celle sous laquelle se terminent 95 % des essais sur le serveur partagé. Le vote compte le coût des trois candidats qu’il réutilise. Sa latence n’a pas été mesurée séparément. Les F1 sont exprimés sur 100 et mesurent la qualité de chaque composante.

### TaskBench · Swarm gagne sur les plans exacts

Un plan exact réunit les bons outils, leurs dépendances et leurs arguments.

| Configuration | Plans exacts | F1 outils / dépendances / arguments | Tokens / essai (× Solo) | Appels / essai | p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Solo | 104/300 · 34,7 % | 94,6 / 68,4 / 68,0 | 3 166 · 1× | 1 | 8,4 / 27,2 s |
| Loop | 115/300 · 38,3 % | 93,6 / 69,5 / 70,3 | 6 753 · 2,13× | 2 | 16,8 / 61,0 s |
| **Swarm** | **119/300 · 39,7 %** | **95,2 / 70,3 / 72,0** | 14 072 · 4,45× | 4 | 20,1 / 61,2 s |
| Verifier | 107/300 · 35,7 % | 92,3 / 65,9 / 68,2 | 8 147 · 2,57× | 2,25 | 22,5 / 77,6 s |
| Vote | 114/300 · 38,0 % | 94,5 / 70,1 / 69,1 | 9 566 · 3,02× | 3 | — |

**Loop offre le meilleur compromis parmi les configurations qui améliorent le score.** Il obtient 11 plans exacts de plus que Solo. Swarm en obtient 15 de plus, avec **2,08 fois les tokens de Loop**. L’écart de quatre plans entre Loop et Swarm reste incertain sur ce lot. [Métriques TaskBench et vote](trials.jsonl).

### MuSiQue-Ans · Loop gagne en exactitude, Swarm en qualité des preuves

Le verdict exact porte sur la réponse courte et la décision de suffisance. Le F1 réponse tient compte des correspondances partielles. Le F1 preuves évalue les passages cités.

| Configuration | Réponses exactes | F1 réponse / preuves | Tokens / essai (× Solo) | Appels / essai | p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Solo | 153/300 · 51,0 % | 63,5 / 75,5 | 3 904 · 1× | 1 | 5,6 / 42,1 s |
| **Loop** | **163/300 · 54,3 %** | 64,8 / 78,3 | 7 753 · 1,99× | 2 | 9,9 / 68,7 s |
| **Swarm** | 161/300 · 53,7 % | **65,9 / 79,8** | 15 885 · 4,07× | 4 | 13,3 / 99,1 s |
| Verifier | 156/300 · 52,0 % | 62,0 / 76,2 | 9 297 · 2,38× | 2,25 | 16,1 / 109,9 s |
| Vote | 151/300 · 50,3 % | 62,3 / 75,7 | 11 638 · 2,98× | 3 | — |

**Loop fournit le plus de réponses exactes**, avec près de la moitié des tokens de Swarm. Si le verdict exige aussi tous les bons passages, Swarm obtient **128/300** contre **126/300** pour Loop. [Métriques MuSiQue-Ans et vote](trials.jsonl).

### WorkBench · Solo arrive en tête et coûte moins cher

La réussite exige à la fois l’état final attendu et une réponse de clôture. Les deux configurations testées sont Solo et Verifier.

| Configuration | Réussites | État conforme | Clôture présente | Cas avec effets indésirables | Tokens / essai (× Solo) | Appels / essai | p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Solo** | **438/530 · 82,6 %** | **459/530** | 464/530 | 21/530 | 45 097 · 1× | 4,74 | 17,4 / 55,5 s |
| Verifier | 437/530 · 82,5 % | 453/530 | **465/530** | **20/530** | 56 172 · 1,25× | 5,88 | 21,2 / 70,4 s |

La revue avant écriture ajoute **24,6 % de tokens** et fait passer le p95 de **55,5 à 70,4 s**, pour une réussite de moins et un cas d’effet indésirable de moins. Les effets diminuent sur les cas à une action de référence (**14 → 8**) et augmentent sur ceux à plusieurs actions (**7 → 12**). [Métriques WorkBench](trials.jsonl).

### Écarts appariés par rapport à Solo

Les gains et pertes portent sur les **mêmes cas**, face à Solo. Les intervalles descriptifs à 95 % viennent du bootstrap apparié par groupe et strate du lanceur.

| Benchmark | Configuration | Gains / pertes | Écart vs Solo, IC 95 % |
| --- | --- | ---: | ---: |
| TaskBench | Loop | 16 / 5 | +3,67 pts [0,67 à 6,67] |
| TaskBench | Swarm | 17 / 2 | **+5,00 pts [2,33 à 7,67]** |
| TaskBench | Verifier | 12 / 9 | +1,00 pt [−2,00 à 3,67] |
| TaskBench | Vote | 16 / 6 | +3,33 pts [0,33 à 6,33] |
| MuSiQue-Ans | Loop | 18 / 8 | **+3,33 pts [0,00 à 6,67]** |
| MuSiQue-Ans | Swarm | 17 / 9 | +2,67 pts [−0,67 à 6,00] |
| MuSiQue-Ans | Verifier | 14 / 11 | +1,00 pt [−2,33 à 4,33] |
| MuSiQue-Ans | Vote | 12 / 14 | −0,67 pt [−4,00 à 2,67] |
| WorkBench | Verifier | 28 / 29 | −0,19 pt [−2,45 à 1,89] |

## Fonctionnement des configurations

Une configuration définit les consignes envoyées à Qwen, l’ordre des appels et la manière de choisir la réponse finale. Sur **TaskBench** et **MuSiQue-Ans**, un essai produit un plan ou une réponse structurée. Sur **WorkBench**, l’agent agit à plusieurs tours dans un espace de travail simulé. Un tour d’agent est un appel à Qwen. Un appel d’outil exécute l’action proposée dans le simulateur et renvoie une observation que Qwen peut utiliser au tour suivant.

### Solo · un agent de bout en bout

- **TaskBench et MuSiQue-Ans — un appel.** Qwen reçoit la demande et le contexte du jeu. Il renvoie le plan d’outils sur TaskBench ou la réponse courte et les passages qui l’étayent sur MuSiQue-Ans. Cet appel dispose de tout le plafond de génération de l’essai, **35 840 tokens**. Le harnais évalue directement sa sortie.
- **WorkBench — un agent qui peut agir plusieurs fois.** Qwen reçoit la demande, le catalogue d’outils et l’historique des actions. À chaque tour, il propose un appel d’outil ou clôture la tâche. Le harnais valide les arguments, exécute l’action et ajoute le résultat à l’historique. Une lecture du calendrier peut ainsi précéder une modification, puis une réponse finale. Le plafond est de **20 tours**, clôture comprise, et de **1 024 tokens de génération par tour**. La moyenne observée est de **4,74 appels modèle**. [Boucle d’exécution WorkBench](../../benchmarks/qwen_swarm/research_workbench.py)

### Loop · un brouillon suivi d’une auto-révision

1. Qwen reçoit la demande et produit un **premier brouillon complet**.
2. Qwen reçoit à nouveau la demande, le texte du brouillon et une consigne de relecture et de correction. Il renvoie une **réponse complète révisée**, que le harnais utilise comme résultat de Loop.

La seconde passe a lieu sur chaque essai, quel que soit le résultat du brouillon. Chaque appel reçoit jusqu’à **17 920 tokens de génération**. Une seconde passe inexploitable compte comme un échec du bras. Loop a été testé sur **TaskBench et MuSiQue-Ans**. [Logique de la seconde passe](../../benchmarks/qwen_swarm/topologies.py)

### Swarm · trois résolutions parallèles puis une synthèse

1. Trois appels Qwen reçoivent **la même demande complète**, avec des graines différentes. Chaque candidat produit sa propre réponse ou son propre plan sans connaître les propositions des autres.
2. Un quatrième appel Qwen, le **coordinateur**, reçoit la demande, les éléments de preuve disponibles et le texte des trois propositions. Il doit les vérifier et produire une solution complète en corrigeant les erreurs qu’il repère.
3. Le harnais retient la synthèse si son format est exploitable. Lorsque le parseur rejette sa sortie, le harnais revient au **Vote** décrit ci-dessous. Une sortie exploitable peut encore être incorrecte au score du benchmark.

Les trois candidats démarrent en parallèle. Le coordinateur intervient ensuite. Chaque appel reçoit jusqu’à **8 960 tokens de génération**, soit **quatre appels** par essai. Le Swarm mesuré ici est une agrégation de solutions complètes. La variante historique `graph-swarm`, qui distribue les composantes d’un plan entre spécialistes, relève d’une expérience distincte. Swarm a été testé sur **TaskBench et MuSiQue-Ans**. [Implémentation de l’architecture](../../benchmarks/qwen_swarm/research.py).

### Vote · sélectionner une des trois réponses déjà produites

Le vote rejoue **les trois candidats exacts du bras Swarm**. Le harnais écarte les sorties inexploitables, puis regroupe les réponses équivalentes. Sur TaskBench, il compare les outils, les arguments et les dépendances en normalisant les identifiants locaux du plan. Sur MuSiQue-Ans, il compare la réponse courte normalisée et la décision de suffisance. Les passages cités restent ceux du candidat retenu.

Le groupe le plus fréquent l’emporte. En cas d’égalité, l’ordre des candidats départage les réponses. Le premier candidat valide du groupe gagnant fournit la réponse complète. Le vote fonctionne donc aussi quand les trois réponses diffèrent. Si toutes les sorties sont inexploitables, le vote échoue.

Le calcul du vote est déterministe et ajoute **zéro appel modèle**. Son coût dans les tableaux inclut **les trois appels candidats**, avec **8 960 tokens de génération au plus par candidat**. Le rejeu permet d’isoler, à candidats identiques, ce que change le quatrième appel de Swarm. [Code de rejeu](../../benchmarks/qwen_swarm/replay_vote.py).

### Verifier · revue ciblée d’un brouillon ou d’une écriture

**Sur TaskBench et MuSiQue-Ans**, le premier appel produit un brouillon. Le deuxième reçoit la demande, le contexte et le brouillon, puis renvoie une liste structurée de problèmes concrets. Si le brouillon est exploitable et que la revue est vide ou illisible, le harnais le conserve. Si la revue signale un problème ou que le brouillon est inexploitable, un troisième appel tente une correction. Si celle-ci est illisible, le harnais revient au brouillon. Les plafonds de génération sont de **11 946 tokens pour le brouillon**, puis **11 947 pour la revue** et **11 947 pour une éventuelle correction**. Les deux jeux comptent chacun 74 appels de correction sur 300 essais, soit **2,25 appels modèle par essai**. [Implémentation de l’architecture](../../benchmarks/qwen_swarm/research.py).

**Sur WorkBench**, le même agent exécuteur que dans Solo propose les actions. Une proposition qui utilise un outil classé comme écriture déclenche un appel Qwen de contrôle **avant l’exécution**. Le contrôleur voit la demande, le catalogue, l’historique complet et la modification proposée. Il vérifie l’action, sa cible et ses arguments. Une approbation au format attendu laisse l’outil s’exécuter. Un refus, un verdict illisible ou une limite atteinte bloque l’écriture et le harnais renvoie le motif à l’agent. Celui-ci peut chercher une observation ou reformuler l’action. Les lectures continuent directement. Le plafond de **20 tours d’agent** s’accompagne de **huit revues au plus**, chacune plafonnée à **2 048 tokens de génération** et imputée au budget global. La moyenne observée est de **5,88 appels modèle**, tours d’agent et revues compris. [Contrôle des écritures dans WorkBench](../../benchmarks/qwen_swarm/research_workbench.py)

## Objectif et protocole

Le programme de recherche demande **quand Qwen gagne à collaborer avec lui-même, sous quelle forme et pour quel budget**, puis si un routeur peut exploiter les différences entre architectures. Cette campagne étend le premier lot réservé Solo–Verifier à des tâches publiques plus nombreuses. Elle ajoute Loop et Swarm sur les deux jeux statiques, et compare sur **les mêmes trois candidats** la valeur du vote déterministe et d’un quatrième appel de synthèse. WorkBench teste une intervention différente, la validation des écritures avant leur exécution. [Objectifs et programme de recherche](../../README.md#programme-de-recherche) · [Protocole des jeux publics](../../docs/REPRODUCTION.md) · [Analyse du premier lot réservé](prior-campaigns.json)

| Jeu | Verdict exact | Cas et groupes | Cas déjà évalués / nouveaux |
| --- | --- | ---: | ---: |
| TaskBench | Outils, arêtes et arguments exacts selon le score local | 300 cas, 300 groupes | 80 / 220 |
| MuSiQue-Ans | Réponse courte exacte et suffisance correcte. Les preuves sont évaluées en parallèle. | 300 cas, 300 groupes | 80 / 220 |
| WorkBench | État attendu selon l’évaluateur du jeu et réponse de clôture présente | 530 cas, 53 gabarits | 40 / 490, dont 130 sur 13 gabarits nouveaux |

Le modèle est **Qwen/Qwen4-35B-A3B en direct**, avec thinking activé, température 0,2 et une graine de référence, 42. Chaque bras dispose d’un plafond global de **35 840 tokens de génération**. La répartition entre rôles suit les règles décrites pour chaque configuration. Les entrées s’ajoutent aux sorties dans les mesures de consommation. Les traces ne renseignent pas la part des entrées servies depuis le cache. Le protocole compare des stratégies sous un **plafond commun** avec des consommations et des allocations différentes. [Plan exact](../../datasets/2026-12-08.json) · [Code des architectures statiques](../../benchmarks/qwen_swarm/research.py) · [Code WorkBench](../../benchmarks/qwen_swarm/research_workbench.py)

La campagne a duré **7 h 35 min 32 s**, de 19 h 04 à 2 h 39, heure de Paris. Les traces finales contiennent **3 460 essais**, **11 175 appels modèle enregistrés** et **74,37 millions de tokens**. Un timeout de Solo sur MuSiQue a été rejoué. Les 3 459 autres essais ont été repris à l’identique. WorkBench représente à lui seul **72 % des tokens**. [Résultats agrégés](summary.csv)

## TaskBench · le gain couvre aussi les plans complexes

Sur les **220 groupes nouveaux**, Solo délivre **80** plans exacts, Loop **86**, Swarm **90**, Verifier **80** et le vote **87**. Swarm récupère 12 cas et en perd 2 face à Solo, soit **+4,55 points** (IC descriptif **[1,36 à 7,73]**). Les 80 cas déjà évalués contribuent pour cinq des quinze succès nets supplémentaires. Le signal de Swarm reste observable sur les cas nouveaux.

| Structure du plan | Solo | Loop | Vote | Swarm |
| --- | ---: | ---: | ---: | ---: |
| Un outil | 74/100 | 79/100 | 77/100 | 80/100 |
| Chaîne | 25/100 | 28/100 | 28/100 | 29/100 |
| Graphe à dépendances (DAG) | 5/100 | 8/100 | 9/100 | 10/100 |

Le gain de Swarm se retrouve dans les trois familles. Les DAG passent de 5 à 10 réussites sur 100 et restent la famille la plus difficile. La marge de Swarm se situe surtout dans la **composition du plan**. Solo atteint **94,6** en Node F1, **68,4** en Edge F1 et **68,0** en Parameter F1. Swarm atteint **95,2**, **70,3** et **72,0**. Sur **130 échecs de Solo**, les outils sélectionnés sont pourtant tous exacts. Augmenter la diversité des candidats aide sur certains plans, et les arêtes et arguments restent les cibles principales pour faire monter le score exact.

L’auto-revue de **Loop** transforme huit de ses propres brouillons en plans exacts et en dégrade un. **Verifier** en récupère quatre et en dégrade deux, après 300 revues et 74 révisions. Le bras Swarm dépasse Loop de quatre cas, avec **9 gains et 5 pertes**, soit +1,33 point (IC descriptif **[−1,33 à 4,00]**). Il consomme **2,08 fois** les tokens de Loop. Pour un choix sous contrainte de calcul, Loop est le point de comparaison qui rend un passage systématique à Swarm difficile à justifier.

À candidats identiques, la **synthèse** ajoute cinq plans nets au **vote**, avec sept gains et deux pertes (IC descriptif **[−0,33 à 3,67]**), pour **47 % de tokens supplémentaires**. Parmi les 300 cas, **123** disposent d’au moins un candidat exact. Le résultat Swarm en conserve **118** et gagne **un** cas où aucun candidat n’était exact. Le premier candidat seul obtient déjà **113/300**. Ce diagnostic suggère d’améliorer la génération et les contrôles de plan autant que le choix final. Le premier candidat utilise sa propre graine et allocation de génération. [Métriques des essais et du vote](trials.jsonl)

Le pilote qualité testait aussi **Graph Swarm**, qui répartit les outils, les dépendances et les arguments entre spécialistes. Son planneur seul donnait **20/50** plans exacts, puis le passage entre rôles faisait tomber le score à **12/50**. Le Swarm de cette nuit utilise trois résolutions complètes indépendantes et une synthèse. Le gain mesuré oriente donc la comparaison vers la diversité de plans complets et la préservation des bonnes propositions. La spécialisation par composante du graphe reste à valider avec ses contrats corrigés. [Diagnostic du pilote qualité](prior-campaigns.json)

## MuSiQue-Ans · réponse courte et preuves donnent deux classements

Sur les **220 groupes nouveaux**, Solo obtient **111** réponses exactes, Loop **118** et Swarm **117**. Les intervalles sur ces écarts à Solo couvrent zéro (**−0,91 à +7,27 points** pour Loop, **−1,36 à +6,82** pour Swarm). La profondeur seule donne peu de prise pour choisir une architecture. Swarm gagne six cas face à Solo sur les chaînes à quatre sauts (**37/60 contre 31/60**) et garde le même total sur les DAG à quatre sauts (**21/60 chacun**).

| Diagnostic sur les mêmes 300 questions | Solo | Loop | Swarm | Verifier | Vote |
| --- | ---: | ---: | ---: | ---: | ---: |
| Réponse exacte et ensemble de preuves exact | 113 | 126 | **128** | 121 | 124 |
| Exact après extraction exploratoire du préfixe | 163 | **169** | **169** | 160 | 160 |

Le verdict principal combine la réponse courte et la décision de suffisance. L’intersection réponse et preuves exactes ajoute une exigence utile pour un agent qui doit justifier ses réponses. Même avec l’ensemble de preuves exact, **45 réponses Solo** et **55 réponses Swarm** échouent au verdict principal. Les autres sources d’échec incluent la formulation, la décision de suffisance et l’inférence à partir des passages. Ce découpage ne permet pas de les départager. Le diagnostic de préfixe, qui coupe certaines notes après un séparateur, ramène l’avantage de Loop sur Solo de dix à six cas et départage beaucoup moins Loop et Swarm. La coupe peut retirer un qualificatif valide. Le score officiel reste celui de la réponse normalisée entière. Ce lot `MuSiQue-Ans` contient des questions répondables. La mesure de suffisance sur le lot équivaut à reconnaître qu’une réponse est possible. [Règles de score et diagnostic de format](../../benchmarks/qwen_swarm/research_scores.py) · [Métriques MuSiQue](trials.jsonl)

L’ablation à candidats partagés donne un résultat plus clair que le classement global. **La synthèse récupère dix réponses par rapport au vote, sans perte**, soit **+3,33 points [1,33 à 5,33]**. Elle améliore aussi le Support F1 de **4,15 points**. Toutefois, sur **174** cas disposant d’au moins un candidat exact, elle en conserve **161** et n’en résout aucun au-delà de cet ensemble. Sur ce lot, sa valeur mesurée vient de la sélection ou de la reformulation de réponses déjà disponibles. Loop corrige **12** de ses propres brouillons et n’en dégrade aucun. Pour l’objectif de réponse exacte, il fournit deux succès de plus que Swarm avec **49 % des tokens**. Pour un produit qui valorise la preuve, l’écart de Support F1 et le verdict conjoint méritent de figurer dans le critère de décision. [Agrégats du vote et écarts appariés](summary.csv)

## WorkBench · la revue d’écriture change les cas gagnés et perdus

| Mesure | Solo | Verifier |
| --- | ---: | ---: |
| Exact · zéro action de référence | 77/93 | 79/93 |
| Exact · une action de référence | 288/330 | 290/330 |
| Exact · au moins deux actions de référence | 73/107 | 68/107 |
| Exact · tâches multi-domaines | 138/190 | 135/190 |

Le gain de **+3/40** du premier lot réservé motivait l’extension. Les 40 mêmes cas donnent ici **32/40 dans chaque bras**, avec trois gains et trois pertes. Les **360 nouvelles instances de gabarits déjà vus** passent de **310 à 305**. Sur les **130 cas issus de 13 nouveaux gabarits**, Verifier passe de **96 à 100** (+3,08 points, IC descriptif **[0,00 à 6,15]**). Les résultats par sous-lot varient. Pour comparer à l’historique, le plafond a aussi changé, de 20 appels au total à 20 tours d’agent plus une enveloppe séparée de revues. [Premier lot réservé](prior-campaigns.json) · [Plan et gabarits](../../datasets/2026-12-08.json)

Le contrôle a émis **554 revues sur 392 cas**, avec **539 approbations**, **11 refus explicites** et **4 verdicts illisibles** bloqués par le harnais. La limite de vérification a bloqué **15 propositions sur quatre cas**, tous en échec. La comparaison appariée des effets indésirables montre **13 cas améliorés et 12 dégradés**, soit une baisse nette d’un cas. Les effets ont diminué sur les tâches à une action de référence (**14 → 8**) et augmenté sur celles à plusieurs actions (**7 → 12**). Ce découpage utilise le corrigé et sert à diagnostiquer après coup. Pour juger la revue comme mesure de sûreté, il faudrait annoter séparément les écritures incorrectes évitées, les écritures valides bloquées et les états partiels. Le score WorkBench combine état et clôture, et ce run ne fournit pas de référence textuelle pour juger la qualité des réponses en lecture. [Métriques WorkBench](trials.jsonl) · [Fonction de score et limites](../../benchmarks/qwen_swarm/research_workbench.py)

Le surcoût provient surtout des **5,21 millions de tokens d’entrée** des revues, qui reçoivent le contexte complet. Ils représentent environ **89 % de l’écart total de tokens** face à Solo. Une revue ciblée sur la preuve et l’objet modifié est donc une hypothèse de réduction de coût testable. Le pilote de développement a identifié un cas complexe récupéré avec la revue groupée de suppressions, tandis que le score moyen du bras Transactional restait inférieur à Solo. La priorité expérimentale est de mesurer ces contrôles sur des perturbations précises, avec les mêmes outils et limites d’exécution. [Pilote qualité du 7 décembre](prior-campaigns.json)

## Routage · économiser la synthèse avant de chercher un meilleur choix global

Le rejeu applique une règle observable après les trois premières réponses. **En cas d’unanimité des trois candidats valides selon la clé du vote, retourner le vote. Dans tous les autres cas, conserver la synthèse enregistrée.** Sur TaskBench, la clé représente le graphe d’invocation. Sur MuSiQue, elle représente la réponse normalisée et la décision de suffisance. Elle ne contient pas les preuves. Les tokens des trois candidats sont comptés dans tous les cas. Le coût du coordinateur s’ajoute quand la règle l’appelle.

| Jeu | Unanimité sur 300 cas | Synthèses conservées | Exact en rejeu / Swarm systématique | Tokens / essai en rejeu / Swarm systématique |
| --- | ---: | ---: | ---: | ---: |
| TaskBench | 111 | 189 | 119/300 · 119/300 | 12 517 · 14 072 (**−11,1 %**) |
| MuSiQue-Ans | 200 | 100 | 161/300 · 161/300 | 13 259 · 15 885 (**−16,5 %**) |

Une majorité de deux voix fournit un signal plus fragile. Avec une règle qui synthétise uniquement en l’absence de deux votes concordants, TaskBench passe à **118/300** et MuSiQue à **152/300**. Sur MuSiQue, **neuf des dix** récupérations de la synthèse se trouvent précisément sur des cas avec deux votes concordants. L’unanimité elle-même ne garantit pas la vérité. Sur les cas unanimes, **48 plans TaskBench et 67 réponses MuSiQue** restent incorrects. Elle permet ici d’identifier des cas où la synthèse ne change pas le verdict exact. Sur MuSiQue, le Support F1 global du rejeu reste proche de celui de la synthèse systématique, **79,9 contre 79,8**. Les économies sont recalculées hors ligne, avec les latences et le comportement sous charge à mesurer en exécution réelle. [Code de rejeu du vote](../../benchmarks/qwen_swarm/replay_vote.py) · [Diagnostics de synthèse](diagnostics.json)

Le **routeur avant le premier appel** pose une autre question. L’oracle rétrospectif entre les bras essayés atteint **125/300** sur TaskBench, **178/300** sur MuSiQue et **466/530** sur WorkBench. Cela représente au maximum **6, 15 et 28** succès de plus que le meilleur bras fixe du lot. L’oracle connaît le corrigé et indique seulement la marge disponible parmi ces réponses. Le routage réel doit choisir à partir de signaux disponibles au moment de la décision, tels que la validité d’un graphe exposé, un désaccord entre candidats ou le risque observable d’une écriture. [Métriques par essai](trials.jsonl) · [Protocole de routage](../../README.md#programme-de-recherche)

## Ce que la campagne permet de décider

1. **Pour les plans d’outils**, comparer Loop et Swarm à consommation effective comparable sur un nouveau lot. Prévoir un contrôle à brouillon partagé pour isoler l’effet de la révision, et un contrôle qui garde les mêmes candidats pour tester le vote, la synthèse conditionnelle et la validation déterministe des arêtes ou arguments. Reporter exactitude, tokens et latence par famille. Le gain d’exactitude de Swarm est observé sur ce lot, et l’intérêt du calcul supplémentaire face à Loop dépend du prix d’un plan erroné.
2. **Pour la recherche de preuves**, garder une mesure de réponse courte et une mesure conjointe réponse–preuves. Figer les règles de normalisation et valider sur plusieurs graines. Loop est la référence coût–exactitude à battre. Swarm doit justifier son surcoût par la qualité des preuves ou par la réduction du nombre de synthèses.
3. **Pour les écritures**, retenir Solo comme référence et évaluer la revue ciblée sur des gabarits réservés à plusieurs actions, à tours et budget comparables. Mesurer les écritures incorrectes évitées, les refus injustifiés et les clôtures. Le benchmark élargi réduit fortement le signal de gain moyen du premier lot.
4. **Pour le programme de recherche**, figer les règles de routage sur le développement, puis les évaluer sur des groupes nouveaux et plusieurs graines. Distinguer une escalade après lecture du brouillon ou des candidats d’un choix avant le premier appel. Les comparaisons avec Hermes et avec d’autres modèles restent à mener dans un protocole apparié.

## Sources et calculs

L’export public contient les identifiants de cas, leurs métriques et les agrégats. La sélection, les sources et leurs empreintes sont dans le [manifeste](../../datasets/2026-12-08.json). Les traces d’inférence complètes peuvent être régénérées en suivant le [guide de reproduction](../../docs/REPRODUCTION.md). La version d’origine du code est identifiée par les empreintes `code` du manifeste.

Les chiffres principaux viennent des lignes `summary` des traces finales `*-002.jsonl` et du bilan agrégé (`summary.csv`). Les découpages nouveaux/connus joignent `trial.case` et `trial.group` aux cohortes du [plan](../../datasets/2026-12-08.json). Les mesures par complexité reposent sur `family` et `annotations.reference_actions`. Les comptes de revue emploient `steps.role`, `write_review` et `verification_limit` et vérifient la validité du verdict de revue selon le parseur utilisé à l’exécution. Les comparaisons ajoutées sur les cohortes et entre Swarm et Loop réutilisent le [bootstrap apparié du harnais](../../benchmarks/qwen_swarm/benchmark.py), avec 2 000 rééchantillonnages stratifiés par famille et groupés par cas ou gabarit. Les résultats du déclenchement conditionnel, des sous-groupes et du diagnostic de format sont exploratoires. Les intervalles décrivent l’incertitude d’échantillonnage sur la campagne à une graine. Les différences de protocole et de population limitent les comparaisons directes avec les pilotes antérieurs.
