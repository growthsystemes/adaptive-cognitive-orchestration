# Adaptive Cognitive Orchestration

**Quand un agent doit-il dépenser un appel de plus, et à quoi doit servir cet appel ?** Le projet étudie l’allocation du calcul à l’inférence. Un appel supplémentaire peut réviser une proposition, explorer une autre piste, vérifier une action ou départager des réponses. Le benchmark mesure ce que chacune de ces interventions apporte en qualité, en consommation de tokens et en latence.

La campagne de référence compare cinq configurations du même modèle, **Qwen4-35B-A3B**, sur **1 130 cas** issus de TaskBench, MuSiQue-Ans et WorkBench. Elle réunit **3 460 essais d’inférence** et **600 votes rejoués** sur les candidats déjà enregistrés. La nature du problème et la façon de répartir le calcul changent le classement des architectures.

[Rapport détaillé et configurations](results/2026-12-08/README.md) · [Résultats CSV](results/2026-12-08/summary.csv) · [Datasets et sélections](datasets/README.md) · [Reproduire](docs/REPRODUCTION.md)

## Résultats en une vue

| Benchmark | Solo | Loop | Swarm | Vote | Verifier |
| --- | ---: | ---: | ---: | ---: | ---: |
| TaskBench · plan exact | 104/300 | 115/300 | **119/300** | 114/300 | 107/300 |
| MuSiQue-Ans · réponse exacte | 153/300 | **163/300** | 161/300 | 151/300 | 156/300 |
| WorkBench · état correct et clôture | **438/530** | — | — | — | 437/530 |

**Solo** résout directement. **Loop** reprend un brouillon et le révise. **Swarm** fait résoudre la même tâche par trois appels en parallèle avant une synthèse. **Vote** sélectionne parmi ces trois candidats. **Verifier** contrôle un brouillon sur les tâches statiques ou une écriture avant son exécution sur WorkBench. Les tirets indiquent les configurations hors du périmètre de la campagne. [Détail des appels et des budgets](results/2026-12-08/README.md#fonctionnement-des-configurations)

## Ce que les résultats montrent

### La seconde passe a le meilleur rendement marginal observé sur TaskBench

| Transition | Plans exacts supplémentaires sur 300 | Tokens supplémentaires par plan exact net |
| --- | ---: | ---: |
| Solo → Loop | +11 | ≈ 98 000 |
| Loop → Swarm | +4 | ≈ 549 000 |

Loop atteint **73 % du gain net de Swarm** face à Solo pour **33 % de son surcoût en tokens**. Le passage de Loop à Swarm coûte environ **5,6 fois plus de tokens par réussite nette supplémentaire** que le passage de Solo à Loop. Le ratio divise le surcoût total sur 300 cas par l’écart de réussites. Les quatre plans d’écart entre Loop et Swarm restent incertains (IC apparié descriptif de **−1,33 à +4,00 points**). Sur MuSiQue-Ans, Loop donne deux réponses exactes de plus que Swarm avec **7 753 contre 15 885 tokens par essai**. [Comparaisons appariées et coûts](results/2026-12-08/README.md#%C3%A9carts-appari%C3%A9s-par-rapport-%C3%A0-solo)

### La synthèse exploite surtout des solutions déjà trouvées

Sur TaskBench, **118 des 119 succès** de Swarm surviennent sur des cas où un candidat était déjà exact. Sur MuSiQue-Ans, c’est le cas de **161 succès sur 161**. Sur les **303 cas** où aucun candidat n’était exact, la synthèse réussit **un cas**. L’expérience mesure donc surtout le rendement de l’échantillonnage et de la sélection, avec un gain de recombinaison exact très rare sous ce protocole. Diversifier les méthodes des candidats est une hypothèse à tester. [Diagnostics par candidat](results/2026-12-08/diagnostics.json)

### La composition reste le point difficile sur TaskBench

Solo atteint **94,6 de F1** dans le choix des outils pour **34,7 %** de plans entièrement exacts. Sur **130 de ses 196 échecs**, le choix des outils est exact. Swarm améliore l’exactitude des DAG de **5/100 à 10/100**. Le pilote de spécialisation `graph-swarm` avait produit **20/50** plans exacts au stade du planneur et **12/50** en sortie. Ces résultats motivent des expériences sur les dépendances, les arguments et la préservation des plans lors du passage entre rôles. [Analyse de composition](results/2026-12-08/README.md#taskbench--le-gain-couvre-aussi-les-plans-complexes) · [Résultats du pilote](results/2026-12-08/prior-campaigns.json)

### Vérifier chaque écriture change le profil des erreurs sur WorkBench

Verifier approuve **539 des 554 revues** et ajoute **24,6 % de tokens**. La latence p95 passe de **55,5 à 70,4 s**. La réussite globale passe de **438 à 437 sur 530**. Les cas à une action de référence passent de **14 à 8 effets indésirables**. Ceux à plusieurs actions passent de **7 à 12**. La distinction invite à tester la revue d’une séquence complète, les contrôles ciblés et l’usage d’un contexte plus court. Les tokens d’entrée des appels de revue représentent **89 % du surcoût total**. [Détail WorkBench et limites du verdict](results/2026-12-08/README.md#workbench--la-revue-d%C3%A9criture-change-les-cas-gagn%C3%A9s-et-perdus)

### L’unanimité peut aider à décider quand s’arrêter

Les trois candidats sont unanimes sur **111 cas TaskBench** et **200 cas MuSiQue-Ans**. Leur choix est exact dans **56,8 %** et **66,5 %** de ces cas. En rejeu, retourner directement le vote lorsqu’ils sont unanimes évite **311 synthèses sur 600** (**51,8 %**) et économise **11,1 % des tokens TaskBench** et **16,5 % des tokens MuSiQue-Ans**, avec les mêmes verdicts exacts cas par cas. L’unanimité fournit ici un signal de rendement marginal du calcul. Sa fiabilité et ses économies restent à mesurer sur un lot nouveau en exécution réelle. [Rejeu de la synthèse conditionnelle](results/2026-12-08/diagnostics.json)

### Le meilleur choix dépend de la métrique produit

Sur MuSiQue-Ans, **Solo** minimise les tokens et **Loop** maximise l’exactitude de la réponse courte. **Swarm** atteint le meilleur F1 réponse (**65,9**), le meilleur F1 preuves (**79,8**) et le plus de cas où réponse et preuves sont toutes exactes (**128/300**). Sur **55 cas**, Swarm cite tous les bons passages et échoue au verdict de réponse. Le format, la sélection des preuves et leur exploitation méritent des mesures distinctes. [Métriques de réponse et de preuve](results/2026-12-08/README.md#musique-ans--r%C3%A9ponse-courte-et-preuves-donnent-deux-classements)

## Programme de recherche

Le projet explore une orchestration qui commence avec peu de calcul, observe la tâche et les résultats intermédiaires, puis décide s’il faut **réviser, diversifier, vérifier, synthétiser ou s’arrêter**. L’oracle qui choisit après coup un bras correct donne une borne de **+2,0 points sur TaskBench**, **+5,0 sur MuSiQue-Ans** et **+5,3 sur WorkBench** au-dessus du meilleur bras fixe. Un système déployable devrait prendre ses décisions à partir du brouillon, de la structure observable de la tâche ou des actions proposées.

| Priorité | Expériences à mener |
| --- | --- |
| P0 | Déclencher Loop selon le brouillon, valider la synthèse conditionnelle sur des cas nouveaux, comparer à consommation effective comparable. |
| P1 | Diversifier les stratégies des candidats, valider et réparer localement les DAG, comparer revue transactionnelle et revue ciblée à contexte minimal. |
| P2 | Tester des candidats issus de modèles différents et apprendre à estimer la valeur d’un appel supplémentaire. |

Les essais sont appariés par cas. La campagne utilise un seul modèle, une graine de référence et un plafond commun de génération. Le calcul effectivement consommé diffère entre configurations. La contribution propre de Loop doit se lire face à son propre brouillon (**+7 plans nets sur TaskBench**, **+12 réponses sur MuSiQue-Ans**), en plus de la comparaison avec Solo. Les sous-groupes et analyses de format sont exploratoires. Les tokens reflètent la consommation enregistrée, avec une part de cache inconnue. [Protocole, population et limites](results/2026-12-08/README.md#objectif-et-protocole)

## Reproduire et réutiliser

Le contrôle ci-dessous télécharge les fichiers amont, vérifie leurs empreintes et reconstitue la sélection exacte de TaskBench. Il fonctionne avec Python 3.12 et s’arrête après la préparation des données.

```bash
python3.12 scripts/reproduce.py taskbench
```

Le [guide de reproduction](docs/REPRODUCTION.md) couvre les trois jeux, les dépendances WorkBench, l’inférence et le vote hors ligne. Le [manifeste](datasets/2026-12-08.json) conserve les révisions, empreintes et identifiants de cas. Les [résultats par essai](results/2026-12-08/trials.jsonl) contiennent les verdicts, temps, tokens et métriques. Les datasets sont téléchargés auprès de leurs auteurs, sous [leurs licences respectives](datasets/README.md#sources-et-licences).
