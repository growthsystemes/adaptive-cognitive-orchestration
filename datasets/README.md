# Datasets

Le [manifeste du 8 décembre 2026](2026-12-08.json) fournit, pour chaque jeu, la liste de fichiers sources et leurs SHA-256, l’ordre des cas évalués, les identifiants de groupe et la configuration du benchmark. Les données amont restent hébergées par leurs auteurs et sont mises en cache localement lors de la reproduction.

## Sources et licences

| Jeu | Révision du benchmark | Sélection évaluée | Source et licence déclarée |
| --- | --- | --- | --- |
| TaskBench | `d12764a8fa650f49f50507a02c3e707c71c67621` | 300 cas, répartis entre tâches à un outil, chaînes et DAG | [Microsoft TaskBench, MIT](https://huggingface.co/datasets/microsoft/Taskbench) |
| MuSiQue-Ans | Archive `musique_v1.0.zip` vérifiée par SHA-256 | 300 questions répondables, réparties par nombre de sauts et type de graphe | [Stony Brook NLP, CC BY 4.0](https://github.com/StonyBrookNLP/musique#data) |
| WorkBench | `49c7dfd00c03d384ec59ea57374f50b766aa5613` | 530 tâches provenant de 53 gabarits | [WorkBench v2 et licence MIT](https://github.com/olly-styles/WorkBench/blob/49c7dfd00c03d384ec59ea57374f50b766aa5613/LICENSE) |

Les sélections `holdout` du harnais sont déterminées par groupe et graine. Sur TaskBench et MuSiQue, 80 cas par jeu avaient déjà été évalués dans une campagne réservée antérieure, et 220 groupes sont nouveaux dans cette comparaison. Sur WorkBench, 40 cas étaient déjà évalués, 360 nouvelles instances appartiennent à des gabarits déjà vus et 130 cas couvrent 13 nouveaux gabarits. Le manifeste rend ces cohortes identifiables pour les comparaisons séparées.

Le [manifeste du run WorkBench complémentaire](2026-12-08-workbench-ensembles.json) reprend la sélection WorkBench dans l’ordre stratifié de `--case-limit 530`. Il liste les 317 tâches évaluées avant la limite de 8 heures et les empreintes du code exécuté.

Le dépôt contient les identifiants et les mesures produites par le benchmark. Les textes, corrigés, environnements et fichiers amont sont récupérés à la source. Pour créditer les jeux, utiliser les références indiquées dans leurs dépôts et fiches respectifs.
