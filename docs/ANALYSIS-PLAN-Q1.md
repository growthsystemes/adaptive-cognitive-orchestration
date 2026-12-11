# Plan d’analyse de la campagne Q1 (WorkBench)

Rédigé le 10 décembre 2026, pendant la campagne et **avant toute lecture de ses résultats**. Le commit qui introduit ce fichier date le plan. Toute analyse qui n’y figure pas sera présentée comme exploratoire.

## Question

Sur WorkBench, les échecs de l’agent Solo de décembre viennent-ils d’un manque de raisonnement ou d’un manque de place pour raisonner ? Autrement dit : relever le plafond de tokens par tour, ou retirer un tour tronqué, fait-il mieux que les ensembles étudiés en décembre, pour quel coût ?

## Données

Cinq conditions, 530 tâches du holdout (53 gabarits × 10), graines 42, 1051 et 2077 : 7 950 essais.

| Condition | Plafond par tour | Après une réponse tronquée et inutilisable | Raisonnement |
| --- | ---: | --- | --- |
| C0 | 1 024 | reformuler (comme en décembre) | oui |
| C1 | 1 024 | retirer le tour (2 fois au plus) | oui |
| C2 | 4 096 | reformuler | oui |
| C3 | 4 096 | retirer le tour | oui |
| C4 | 1 024 | reformuler | non |

**Unité d’analyse.** Une paire est un couple (tâche, graine) observé dans deux conditions. Le pilote a montré que, sous charge, la même graine ne reproduit pas la même réponse (2 à 5 premiers tours identiques sur 53) : les deux essais d’une paire sont des tirages indépendants sur la même tâche, pas des trajectoires couplées. L’appariement neutralise la difficulté de la tâche, pas l’aléa du tirage.

**Dépendance.** Les dix tâches d’un gabarit se ressemblent. L’inférence se fait au niveau du gabarit (53 grappes), stratifiée par domaine, comme dans l’étude de décembre (`bench.paired_results(cluster="group")`).

## Contrôles avant analyse

L’analyse ne démarre que si :

1. les 7 950 essais sont présents, sans doublon, et les en-têtes des tranches fusionnées sont identiques ;
2. moins de 1 % des essais portent une erreur de transport, et aucune condition n’en concentre plus de la moitié ;
3. tous les champs `aco-trace/2` sont remplis et une seule empreinte de serveur apparaît sur toute la campagne ;
4. C0, graine 42, ne s’écarte pas du Solo de décembre au-delà de l’intervalle de confiance de leur différence (contrôle de reproduction, pas un test d’hypothèse).

Un essai en erreur de transport compte comme un échec dans l’analyse principale, puis est exclu dans une analyse de sensibilité.

Les hypothèses s’appuient sur le pilote, dont les 53 tâches font partie des 530. Chaque contraste est donc aussi rapporté sans ces 53 tâches ; seule cette version est indépendante du pilote.

## Hypothèses confirmatoires

Quatre contrastes appariés sur le taux de réussite, en points de pourcentage, avec intervalle bootstrap à 95 % par gabarit et p-valeur par inversion de signe au niveau du gabarit (20 000 tirages, bilatérale). Correction de Holm sur les quatre p-valeurs, seuil 0,05.

| | Contraste | Prédiction |
| --- | --- | --- |
| H1 (principale) | C2 − C0 | positif : le plafond de 1 024 tokens coûte des réussites |
| H2 | C3 − C2 | nul : à 4 096, presque rien n’est tronqué, retirer n’a rien à réparer |
| H3 | C1 − C0 | plus faible que H1 : les retirages tronquent à leur tour |
| H4 | C4 − C0 | pas de prédiction de signe ; l’intervalle dira si couper le raisonnement est neutre |

## Mécanismes (descriptifs, définis à l’avance)

- **M1 · La troncature explique-t-elle le gain ?** Pour chaque tâche, on mesure dans C3 la part des tours qui dépassent 1 024 tokens générés. C3 ne sert ni à C0 ni à C2, donc cette mesure ne biaise pas leur comparaison. On compare C2 − C0 entre les tâches où cette part est nulle et les autres. Prédiction : le gain se concentre sur les secondes.
- **M2 · Longueur naturelle des tours.** Dans C2 et C3, distribution des tokens générés par tour (quantiles, part au-dessus de 1 024), par rang du tour et par domaine. On compare la part au-dessus de 1 024 au taux de troncature observé dans C0.
- **M3 · Corrélation des retirages.** Dans C1 et C3 : probabilité qu’un retirage soit tronqué sachant que le tirage précédent l’était, comparée au taux de troncature d’un premier tirage.
- **M4 · Nature des échecs.** Par condition : essais sans réponse finale, essais qui modifient le mauvais état, essais dont l’état final est faux malgré une clôture.
- **M5 · Fiabilité d’un tirage à l’autre.** Par tâche et condition : nombre de réussites sur 3 graines (0 à 3), pass@3 et pass^3, part de la variance due aux tâches.
- **M6 · Raisonnement.** C4 − C0 par domaine et selon que la tâche demande ou non une écriture.

## Analyses exploratoires (préparation de Q3)

- **E1 · Signaux de confiance.** Prédire la réussite d’un essai à partir de ce que la trace connaît : logprobs de la réponse finale (moyenne, minimum, marge entre les deux meilleurs tokens), tokens de raisonnement, nombre de tours, réparations, troncatures. Régression logistique, validation croisée en laissant un gabarit de côté, AUROC et courbe risque–couverture.
- **E2 · Cascade.** Répondre d’abord avec C4, puis prendre l’essai C2 de la même tâche et de la même graine quand la confiance est basse. Seuil choisi en validation croisée par gabarit. Coût et réussite comparés à C2 seul et à C0.
- **E3 · Coût par réussite.** Tokens générés, tokens d’entrée non servis par le cache et durée, par réussite et par condition.

## Ce que l’analyse ne prétendra pas

- Aucune conclusion hors de WorkBench ni hors de ce modèle.
- Pas de seuil de signification sur les mécanismes ni sur les analyses exploratoires.
- La part servie par le cache dépend des conditions qui tournaient en même temps ; elle n’est pas attribuée à une condition.

---

## Après la campagne (ajouté le 11 décembre 2026)

Le texte ci-dessus est inchangé depuis son commit du 10 décembre. La campagne s’est terminée le 11 décembre à 01 h 37 UTC. Le contrôle 3 a échoué sur 4 appels dont le modèle n’a produit aucun token de raisonnement (`reasoning_tokens = 0`), sans champ manquant : l’analyse a été lancée avec `--skip-gates`, et l’écart est décrit avec les résultats. Les analyses ajoutées après la lecture des résultats sont marquées comme exploratoires. [Résultats de Q1](../results/2026-12-10-q1-workbench/README.md)
