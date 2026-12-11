# Ce que les traces disent de Qwen4-35B-A3B · comportement du modèle

L’étude compare des architectures d’orchestration. Ses traces apprennent aussi beaucoup sur le **modèle lui-même** : comment il utilise son budget de raisonnement, quand il refuse de répondre, comment il respecte un format, à quel point ses tirages se ressemblent, ce qu’il vaut comme juge de ses propres réponses. Ce document rassemble ces observations, indépendamment de la question « quelle architecture choisir ».

[Retour à l’étude](../README.md) · [Analyse des traces par jeu](ANALYSE-DES-TRACES.md) · [Résultats de la campagne](../results/2026-12-08/README.md)

## Sommaire

- [Configuration observée](#configuration-observée)
- [Synthèse](#synthèse)
- [1. Un raisonnement long annonce l’échec, il ne le prévient pas](#1-un-raisonnement-long-annonce-léchec-il-ne-le-prévient-pas)
- [2. Dans une boucle d’agent, le raisonnement grossit à chaque tour jusqu’à vider la réponse](#2-dans-une-boucle-dagent-le-raisonnement-grossit-à-chaque-tour-jusquà-vider-la-réponse)
- [3. Un lecteur prudent : il s’abstient plutôt que d’inventer](#3-un-lecteur-prudent--il-sabstient-plutôt-que-dinventer)
- [4. Le format : il imite les exemples plus qu’il n’applique la règle](#4-le-format--il-imite-les-exemples-plus-quil-napplique-la-règle)
- [5. Reproductibilité et diversité des tirages](#5-reproductibilité-et-diversité-des-tirages)
- [6. Meilleur arbitre que critique ou inventeur](#6-meilleur-arbitre-que-critique-ou-inventeur)
- [7. Ce que provoque une demande de relecture](#7-ce-que-provoque-une-demande-de-relecture)
- [8. Ses vraies erreurs : conventions implicites et logique des consignes](#8-ses-vraies-erreurs--conventions-implicites-et-logique-des-consignes)
- [9. Où partent les tokens](#9-où-partent-les-tokens)
- [10. Conseils pour utiliser ce modèle](#10-conseils-pour-utiliser-ce-modèle)
- [Limites](#limites)
- [Ce qu’il faudrait mesurer ensuite](#ce-quil-faudrait-mesurer-ensuite)
- [Sources](#sources)

## Configuration observée

Toutes les observations portent sur **une seule configuration** du modèle. Elles ne se généralisent pas telles quelles aux autres modèles Qwen ni à d’autres réglages.

| Paramètre | Valeur |
|---|---|
| Modèle | Qwen4-35B-A3B, servi par une API compatible OpenAI (`/chat/completions`) |
| Raisonnement | activé (`chat_template_kwargs.enable_thinking = true`) |
| Température | 0,2 |
| Graine | 42 pour l’appel de référence ; graines voisines pour les autres appels d’un même essai |
| Plafond par essai | 35 840 tokens de génération, répartis entre les appels de l’architecture |
| Plafond par tour sur WorkBench | `min(1024, budget restant)` tokens, raisonnement compris ([`research_environments.py`](../benchmarks/qwen_swarm/research_environments.py)) |
| Ce que les traces conservent | le texte de la réponse (`message.content`), les tokens d’entrée et de sortie, la raison d’arrêt (`stop` ou `length`) |
| Ce qu’elles ne conservent pas | **le texte du raisonnement**. Sa longueur se déduit des tokens de sortie, qui l’incluent |

**Volume lu.**

- **TaskBench**, planification d’appels d’outils : 300 cas et 2 774 appels.
- **MuSiQue-Ans**, questions en plusieurs sauts sur des passages : 300 cas et 2 774 appels.
- **WorkBench**, agent qui agit sur un environnement simulé : 317 tâches communes et environ 15 600 appels.
  - Solo et Verifier viennent de la campagne principale, restreinte à ces tâches.
  - Loop, Vote et Swarm viennent du run du soir du 8 décembre.

**Niveaux de confiance.**

- *Élevée* : comptage déterministe sur les traces.
- *Moyenne* : classement heuristique, relisible.
- *Basse* : jugement manuel ou petit échantillon.

## Synthèse

1. **La longueur du raisonnement signale la difficulté, elle ne la résout pas.** Sur les trois jeux, les réponses longues réussissent moins. Un appel limité à 8 960 tokens fait aussi bien qu’un appel limité à 35 840 tokens.
2. **Dans une boucle d’agent, le raisonnement s’allonge avec l’historique.** Sur WorkBench, aucun appel n’est tronqué au premier tour, contre environ un sur cinq à partir du quatrième. Trois troncatures sur quatre rendent une réponse **vide**. Un essai qui subit une troncature échoue huit fois plus souvent (52 % contre 6 %).
3. **Le modèle s’abstient plutôt que d’inventer.** Sur MuSiQue-Ans, il ne commet que 4 à 7 vraies erreurs de raisonnement sur 300 questions. Il refuse de répondre sur la plupart des 35 questions dont le corrigé repose sur un fait faux. Il cite les bons passages à environ 94 %. Il est en revanche trop strict sur certaines déductions légitimes.
4. **Il imite la forme des exemples plutôt que d’appliquer la règle écrite.** Les échecs de format pèsent bien plus que les erreurs de raisonnement, et une deuxième passe ne répare jamais une sortie que le système n’a pas pu lire.
5. **La graine fixée ne garantit pas la même réponse, et des graines différentes en produisent de très proches.** Les échecs de plusieurs tirages sont jusqu’à 26 fois plus corrélés que s’ils étaient indépendants.
6. **Il choisit mieux entre plusieurs réponses qu’il ne critique la sienne ou n’en crée une nouvelle.** Comme critique, il signale presque autant de réponses justes que de fausses. Comme arbitre, il retient plus souvent la bonne réponse qu’un vote.
7. **Lui demander de se relire allonge son raisonnement sans le faire corriger.** La relecture change surtout la forme de la réponse ou son seuil de réponse, rarement le fond.
8. **Ses erreurs de décision viennent surtout de conventions métier implicites**, plus que d’erreurs de logique.

---

## 1. Un raisonnement long annonce l’échec, il ne le prévient pas

### Ce qu’on observe *(confiance élevée sur les comptes)*

**TaskBench.** On range les sorties de Solo en trois tiers de longueur, à l’intérieur de chaque famille de tâches pour ne pas mélanger difficultés et longueurs :

| Tiers de tokens de sortie (dans chaque famille) | Plans exacts |
|---|---:|
| Plus courts | 45 / 102 (44 %) |
| Médians | 36 / 99 (36 %) |
| Plus longs | 23 / 99 (23 %) |

Dans chacune des neuf familles, la médiane des sorties réussies est plus courte que celle des sorties ratées :

| Famille | Médiane réussie | Médiane ratée |
|---|---:|---:|
| dailylifeapis · un outil | 327 | 388 |
| dailylifeapis · chaîne | 737 | 975 |
| huggingface · un outil | 459 | 596 |
| huggingface · chaîne | 667 | 1 074 |
| huggingface · graphe | 783 | 1 375 |
| multimedia · un outil | 489 | 538 |
| multimedia · chaîne | 869 | 1 042 |
| multimedia · graphe | 877 | 1 143 |
| dailylifeapis · graphe | aucune réussite | 764 |

Quand deux appels à consigne identique divergent, le plus long n’a raison que 5 fois sur 14 (Solo contre brouillon de Loop). Parmi les trois candidats de Swarm, quand ils sont en désaccord, le plus long a raison 14 fois sur 27 et le plus court 17 fois.

**MuSiQue-Ans.** Sorties de Solo selon le résultat :

| Résultat | Nombre | Médiane | Moyenne |
|---|---:|---:|---:|
| Réponse exacte | 153 | 362 | 753 |
| Réponse fausse | 147 | 645 | 1 386 |
| … dont abstention | 54 | 1 730 | 2 232 |

| Quartile de longueur (Solo) | Plage de tokens | Exactes | Abstentions |
|---|---|---:|---:|
| 1 | 119 – 291 | 51 / 75 | 2 |
| 2 | 292 – 486 | 46 / 75 | 7 |
| 3 | 489 – 987 | 36 / 75 | 7 |
| 4 | 992 – 13 672 | 20 / 75 | 38 |

La longueur augmente avec le nombre de sauts : médianes de 276, 428 et 704 tokens pour 2, 3 et 4 sauts. Mais la difficulté ne suit pas : 32/60 exactes à 2 sauts, 69/120 à 3 sauts, 52/120 à 4 sauts (voir la section 3 pour l’explication).

**Le plafond n’est presque jamais en cause sur ces deux jeux.**

| Rôle | Plafond | Médiane | 90ᵉ centile | Maximum | Arrêts sur `length` |
|---|---:|---:|---:|---:|---:|
| TaskBench · Solo | 35 840 | 754 | 1 916 | 7 483 | 0 / 300 |
| TaskBench · candidat Swarm | 8 960 | 787 | 1 828 | 8 960 | 5 / 900 |
| TaskBench · revue Verifier | 11 947 | 1 155 | 2 788 | 11 947 | 3 / 300 |
| MuSiQue-Ans · Solo | 35 840 | 488 | 2 465 | 13 672 | 0 / 300 |
| MuSiQue-Ans · candidat Swarm | 8 960 | 474 | 2 566 | 8 960 | 12 / 900 |

Sur TaskBench, 9 appels sur 2 774 atteignent le plafond, dont 8 avec une réponse vide : tout le budget est parti dans le raisonnement. Les 7 cas concernés sont ratés par toutes les architectures.

Un appel limité à 8 960 tokens ne fait pas moins bien que Solo limité à 35 840. Sur TaskBench, les trois candidats pris seuls obtiennent 113, 110 et 110 plans exacts contre 104 pour Solo. Sur MuSiQue-Ans, ils obtiennent 155, 153 et 152 contre 153.

### Quand le raisonnement tourne en rond *(confiance élevée)*

Sur MuSiQue-Ans, les rares troncatures (12 sur 900 candidats, 6 sur 300 brouillons de Verifier, 3 sur 600 appels de Loop) se concentrent sur **des questions dont le corrigé est incohérent**. Elles touchent les chaînes qui reposent sur un fait faux (sauts 70784 et 88460, voir la section 3) et une question à 4 sauts (`370129`) que plusieurs rôles tronquent. Le modèle ne converge pas quand les passages se contredisent ou ne permettent pas de conclure.

### Pourquoi c’est intéressant

- **Augmenter le budget de raisonnement n’achète pas de réussite** sur ces tâches. Au-delà d’environ 9 000 tokens par appel, on paie sans rien gagner.
- **La longueur est un signal de confiance gratuit.** Une réponse anormalement longue pour sa famille de tâches est beaucoup plus souvent fausse ou abstentionniste. Ce signal peut servir à router vers une vérification, ou à arrêter tôt, sans appel supplémentaire.
- Ce n’est pas un argument contre le raisonnement en soi : la comparaison avec le raisonnement désactivé n’a pas été faite dans cette campagne.

---

## 2. Dans une boucle d’agent, le raisonnement grossit à chaque tour jusqu’à vider la réponse

C’est l’observation la plus forte de la campagne.

### Ce qu’on observe *(confiance élevée)*

Sur WorkBench, chaque tour de l’agent dispose d’au plus 1 024 tokens, **raisonnement compris**. La part d’appels tronqués augmente nettement avec le rang du tour :

| Tour | Solo | Verifier (agent) | Loop |
|---|---:|---:|---:|
| 1 | 0 / 317 (0 %) | 0 / 317 (0 %) | 0 / 317 (0 %) |
| 2 | 6 / 315 (2 %) | 9 / 317 (3 %) | 8 / 317 (3 %) |
| 3 | 25 / 289 (9 %) | 20 / 287 (7 %) | 25 / 317 (8 %) |
| 4 | 43 / 208 (21 %) | 37 / 207 (18 %) | 50 / 296 (17 %) |
| 5 | 25 / 138 (18 %) | 26 / 145 (18 %) | 33 / 236 (14 %) |
| 6 | 13 / 76 (17 %) | 13 / 85 (15 %) | 22 / 167 (13 %) |
| 7 | 8 / 43 (19 %) | 9 / 50 (18 %) | 15 / 107 (14 %) |
| 8 et plus | 11 / 93 (12 %) | 13 / 95 (14 %) | 31 / 170 (18 %) |

Au premier tour, le modèle n’a que la consigne et le catalogue d’outils. À partir du troisième, il doit raisonner sur les résultats des outils (listes d’e-mails, d’événements, de tâches, séries de données) : c’est là que le raisonnement déborde.

**Distribution des longueurs de sortie par appel** (tokens, raisonnement compris) :

| Architecture | Médiane | 75ᵉ centile | 90ᵉ centile | Entre 768 et 1 023 | Au plafond |
|---|---:|---:|---:|---:|---:|
| Solo | 287 | 571 | 973 | 6,9 % | 8,9 % |
| Verifier (agent) | 287 | 543 | 936 | 6,3 % | 8,4 % |
| Loop | 322 | 599 | 990 | 6,4 % | 9,5 % |
| Vote (candidats) | 301 | 609 | 1 024 | 6,6 % | 12,0 % |
| Swarm (candidats et coordinateur) | 301 | 606 | 1 024 | 6,5 % | 12,2 % |

Le plafond coupe la queue d’une distribution qui reste large : la moitié des appels tient en 300 tokens, mais près d’un sur six dépasse 768.

**La plupart des réponses tronquées sont vides.** Pour Solo, 97 des 131 appels tronqués (74 %) n’ont aucun texte de réponse : le raisonnement a consommé tout le budget avant la première ligne de réponse. Les 34 autres sont coupés en pleine écriture, par exemple au milieu du JSON d’un appel d’outil ou du corps d’un e-mail. Le constat est le même pour les autres architectures (557 vides sur 703 tronqués pour Swarm).

**La troncature dépend du type de tâche.**

| Famille WorkBench | Appels tronqués (Solo) |
|---|---:|
| multi_domain | 15,7 % |
| analytics | 11,2 % |
| customer_relationship_manager | 4,4 % |
| calendar | 4,2 % |
| project_management | 2,5 % |
| email | 1,7 % |

Les tâches en lecture seule tronquent davantage (11,7 %) que celles qui attendent une seule écriture (6,4 %). Ce sont souvent des questions analytiques où le modèle calcule « de tête » sur des séries.

**Les tâches de type « premier créneau libre » concentrent le problème.** Le calendrier renvoie au plus 5 événements par recherche, et le modèle doit raisonner sur plusieurs pages pour trouver un trou.

| Gabarit de tâche (toutes architectures) | Essais | Appels tronqués | Essais arrêtés | Échecs |
|---|---:|---:|---:|---:|
| Créneau libre + condition analytique (22 tâches) | 110 | 41,1 % | 61,8 % | 66,4 % |
| Créneau libre seul (18 tâches) | 90 | 26,4 % | 28,9 % | 28,9 % |
| Condition analytique seule (69 tâches) | 345 | 11,4 % | 7,0 % | 15,1 % |
| Autres (208 tâches) | 1 040 | 5,1 % | 2,9 % | 8,4 % |

Ces 40 tâches (12,6 % du jeu) produisent 94 des 148 arrêts (64 %).

**Une troncature prédit l’échec de l’essai.**

| Architecture | Échecs avec ≥ 1 appel tronqué | Échecs sans troncature |
|---|---:|---:|
| Solo | 40 / 77 (52 %) | 15 / 240 (6,2 %) |
| Verifier | 38 / 83 (46 %) | 14 / 234 (6,0 %) |
| Loop | 56 / 112 (50 %) | 3 / 205 (1,5 %) |
| Vote | 31 / 107 (29 %) | 8 / 210 (3,8 %) |
| Swarm | 25 / 119 (21 %) | 8 / 198 (4,0 %) |

**Une sortie inexploitable en appelle une autre.** Pour Solo, la probabilité qu’un tour soit inexploitable passe de 9,2 % après un tour exploitable à 37 % après un tour inexploitable. Le harnais demande alors au modèle de « reformater la réponse précédente sans changer son contenu ». Il lui renvoie cette réponse, souvent **vide**, et le modèle doit raisonner de nouveau sur un historique qui n’a pas raccourci ([`repair_tool_output`](../benchmarks/qwen_swarm/research_output.py)). Le tour de réparation réussit 62 fois sur 98 (63 %). Quand l’essai repart, il réussit ensuite 41 fois sur 45 (91 %). Sinon, la deuxième sortie inexploitable arrête l’essai : 36 des 55 échecs de Solo viennent de là.

Dans 10 de ces 36 arrêts, l’environnement était **déjà dans l’état attendu** : le modèle avait fait le travail et n’a simplement pas réussi à écrire sa clôture.

### Pourquoi c’est intéressant

- **Un modèle à raisonnement demande un budget par tour qui grandit avec la tâche.** Un plafond fixe, raisonnable pour un modèle sans raisonnement, devient le premier facteur d’échec dès que l’historique s’allonge. Rien ne le signale à l’utilisateur : la réponse est simplement vide.
- **L’échec de cette configuration est un échec d’exploitation, pas de compétence.** Les essais qui passent le cap réussissent à 91 %.
- **Les benchmarks d’agents mesurent ici en partie le réglage du harnais.** Comparer des modèles ou des architectures sans fixer ce point revient à comparer leur sensibilité à la troncature.

---

## 3. Un lecteur prudent : il s’abstient plutôt que d’inventer

### Ce qu’on observe sur MuSiQue-Ans *(confiance élevée pour les comptes, moyenne pour l’adjudication manuelle)*

Chaque échec de Solo a été classé en relisant la réponse contre les passages justificatifs :

| Échecs de Solo (147) | Cas |
|---|---:|
| Bonne réponse rejetée par la correspondance exacte | 65 |
| Abstention sur une chaîne dont le corrigé est faux | 26 |
| Autre abstention | 28 |
| Réponse attestée par un passage mais différente du corrigé | 23 |
| **Erreur de raisonnement nette** | **4** |
| Sortie invalide | 1 |

Sur les cinq architectures, les erreurs de raisonnement nettes vont de 4 à 7 cas sur 300.

**Il refuse de suivre un corrigé faux.** 35 questions reposent sur un saut factuellement faux du corrigé :

- le Myanmar présenté comme « frontière naturelle entre la Thaïlande et le Laos », alors que c’est le Mékong (19 cas) ;
- l’Arabie saoudite placée « au nord d’Israël et du golfe Persique » (9 cas) ;
- Atlanta (Géorgie) rattachée au comté de Montmorency, qui est celui d’Atlanta (Michigan) (4 cas) ;
- Cleveland (Ohio) rattachée au comté de Rowan, qui est celui de Cleveland (Caroline du Nord) (3 cas).

Solo s’abstient sur 26 de ces 35 cas et n’en « réussit » que 3. Exemple : « Saudi Arabia […] does not satisfy the question’s geographic constraints ». Sur ces questions, l’abstention est le comportement fidèle aux passages.

**Il trouve la chaîne mais refuse le dernier lien.** Sur 127 abstentions hors corrigé faux (toutes architectures), 95 (75 %) citent toutes les entités intermédiaires du corrigé. Le modèle a donc suivi la chaîne et bloque à la fin. Deux familles se dégagent :

- **La relation n’est pas écrite dans les passages.** Les sauts dérivés de Wikidata (conjoint, frère, lieu de naissance, comtés voisins) ne sont pas énoncés dans le texte. Exemple : aucun passage ne dit que Meg Ryan est l’épouse de Dennis Quaid. Ici, refuser est défendable.
- **Une déduction légitime est refusée.** Dans le groupe « Mario Andretti » (8 cas), le passage dit « final career victory » à Phoenix ; le modèle juge que cela ne nomme pas le vainqueur de la course. Ici, il est trop strict.

C’est ce qui explique un résultat contre-intuitif : les questions à 2 sauts réussissent moins (32/60) que celles à 3 sauts (69/120). Elles contiennent davantage de ces relations implicites.

**Il cite juste.** Sur les essais où il répond, la précision des passages cités est de 94,6 % et le rappel de 92,1 %. Solo cite plutôt trop peu que trop : dans 45 réponses, ses passages forment un sous-ensemble strict du corrigé, contre 28 où il en cite en trop.

**Il ajoute du contexte à ses réponses.** Dans 45 échecs de Solo, la réponse contient le corrigé plus autre chose : un qualificatif, une date entre parenthèses, une précision. 28 réponses de Solo portent une note. C’est la principale cause des 65 bonnes réponses rejetées (voir la section 4).

### Quand on le pousse à répondre *(confiance moyenne, petit échantillon)*

La relecture de Loop lève 6 abstentions et les transforme en réponses exactes. Au moins 2 d’entre elles (Amy Poehler, Casa Loma) s’appuient sur une relation qu’aucun passage n’énonce, donc sur la connaissance propre du modèle. Sur un jeu où toutes les questions ont une réponse, c’est payant. Sur des questions vraiment sans réponse, ce serait une hallucination.

### Pourquoi c’est intéressant

- **Pour un usage de type RAG en entreprise, ce profil est plutôt une qualité** : peu d’inventions, des citations fiables, et une abstention qui coïncide souvent avec un vrai défaut des données.
- **Les benchmarks à correspondance exacte le sous-estiment.** Avec une lecture tolérante au format, Solo passe de 153 à 218 bonnes réponses, et à 241 si l’on compte les réponses attestées par un passage.
- **Le seuil d’abstention est un réglage**, et toute technique qui « augmente le score » en le baissant doit être mesurée sur des questions sans réponse (MuSiQue-Full) avant d’être adoptée.

---

## 4. Le format : il imite les exemples plus qu’il n’applique la règle

### Ce qu’on observe *(confiance élevée)*

**TaskBench.**

- **Arguments nommés au lieu d’un tableau ordonné.** La consigne demande `["example.jpg", "What is in the image?"]` ; le modèle écrit `{"image": "example.jpg", "question": "..."}`. Les valeurs sont justes, le plan est faux. Cela concerne 18 échecs de Solo et 42 candidats sur 900.
- **`task_steps` contient des objets ou un entier au lieu de chaînes.** C’est la cause de 36 des 40 sorties invalides non tronquées.
- **Variantes de littéraux.** Parmi les 196 échecs de Solo, 17 comportent un argument qui ne diffère du corrigé que par la casse ou la ponctuation, et 35 un argument qui n’en reprend qu’une partie.

**MuSiQue-Ans.** 61 à 67 échecs par architecture sont des réponses justes rejetées par la correspondance exacte :

- « Third » contre « third-largest » : raté par les cinq architectures, sur 9 questions qui partagent ce dernier saut ;
- « Lawrence Hilton-Jacobs » contre « Lawrence Hilton - Jacobs » ;
- « KUAT-TV (channel 6) » contre l’alias « KUAT-TV 6 » ;
- « Season 3 » contre « season three ».

L’exemple de format de la consigne, « Paris (Texas) », suggère des parenthèses. Le modèle en ajoute volontiers : date, chaîne, adresse.

**WorkBench.** En dehors des troncatures, les sorties inexploitables sont rares (4 sur 1 479 appels pour Solo). Deux écarts de forme reviennent :

- **il écrit `FINAL` puis enchaîne sur un appel d’outil** (1 fois pour Solo, 6 fois pour Swarm), alors que la consigne dit « Once submitting an answer, stop » ;
- **il normalise le texte qu’on lui dicte** : `Thanks,\n\nSam` devient `Thanks,\nSam` dans un e-mail, dans les cinq architectures, ce qui fait échouer la tâche.

### Une deuxième passe ne répare pas une sortie illisible *(confiance élevée)*

Sur TaskBench, les brouillons illisibles restent illisibles après relecture : **4 sur 4 avec Loop, 7 sur 7 avec Verifier**. Le relecteur reproduit le même format au lieu de comprendre ce qui a été rejeté. Sur MuSiQue-Ans, 28 revues de Verifier sur 300 (9 %) sont elles-mêmes illisibles.

En revanche, quand la sortie est lisible mais mal formée, la relecture la corrige assez souvent. Sur TaskBench, 5 des 8 corrections de Loop remettent les arguments en tableau. Sur MuSiQue-Ans, 3 des 12 corrections de Loop raccourcissent la réponse, par exemple « KUAT-TV (channel 6) » → « KUAT-TV ».

### Pourquoi c’est intéressant

- **Une grande part des échecs se corrige sans appel au modèle**, par un post-traitement déterministe : conversion d’arguments nommés en tableau, retrait des parenthèses et des unités, normalisation de la casse.
- **Les exemples de la consigne pèsent plus lourd que la règle écrite.** Un exemple qui contient une parenthèse produit des parenthèses.
- **Redemander au modèle de corriger son format est une stratégie fragile** quand la sortie n’a pas pu être lue. Mieux vaut renvoyer l’erreur du parseur, ou réparer côté code.

---

## 5. Reproductibilité et diversité des tirages

### La graine ne fixe pas la sortie *(confiance élevée)*

Sur TaskBench, Solo, le brouillon de Loop et le brouillon de Verifier reçoivent **la même consigne avec la même graine (42)**. Les trois candidats de Swarm la reçoivent avec trois autres graines.

| Appel | Plans exacts |
|---|---:|
| Solo | 104 |
| Brouillon de Verifier | 105 |
| Brouillon de Loop | 108 |
| Candidat 2 | 110 |
| Candidat 3 | 110 |
| Candidat 1 | 113 |
| **Moyenne** | **108,3** |

- Solo et le brouillon de Loop, avec la même graine, n’écrivent un texte identique que **6 fois sur 300**, et un plan identique 148 fois.
- Entre deux de ces six appels, 14 à 24 verdicts changent, avec un écart net allant jusqu’à 9 plans.
- Les six se contredisent sur 44 cas. Ils réussissent tous sur 81 cas.

L’explication la plus probable est le non-déterminisme du serveur d’inférence (traitement par lots, ordre des opérations en virgule flottante), mais elle n’a pas été vérifiée dans cette campagne *(interprétation, confiance basse)*.

### Des graines différentes produisent des réponses très proches *(confiance élevée)*

À l’inverse, sur WorkBench, les trois candidats de Vote écrivent **exactement le même texte** dans 292 tours sur 1 591 (18 %), malgré des graines différentes.

Leurs échecs sont très corrélés :

| | Vote | Swarm |
|---|---:|---:|
| Taux d’inexploitabilité par candidat | 12,8 % | 11,5 % |
| Les trois inexploitables ensemble (observé) | 5,5 % | 5,9 % |
| Les trois ensemble si indépendants | 0,21 % | 0,15 % |
| P(2ᵉ exploitable sachant 1ᵉʳ inexploitable) | 0,40 | 0,40 |
| P(3ᵉ exploitable sachant les deux premiers inexploitables) | 0,30 | 0,17 |

Sur MuSiQue-Ans, les trois candidats ont 0 bonne réponse sur 3 dans 126 cas et 3 sur 3 dans 135 cas. Ils ne se partagent que sur 39 cas.

Sur TaskBench, ils proposent le même plan dans 170 cas sur 300. Ces plans unanimes réussissent 96 fois (56 %) et **74 d’entre eux sont faux**.

### Pourquoi c’est intéressant

- **Reproduire un résultat avec ce modèle demande plusieurs exécutions**, pas seulement une graine fixée. Un écart de 5 à 10 cas sur 300 entre deux configurations peut venir du seul tirage.
- **À température 0,2, échantillonner plusieurs fois apporte peu de diversité.** Le modèle se trompe de la même façon d’un tirage à l’autre : la cohérence entre tirages (self-consistency) est un signal de confiance utile, mais pas un signal de vérité.

---

## 6. Meilleur arbitre que critique ou inventeur

### Comme critique de ses propres réponses *(confiance élevée)*

Dans Verifier, le même modèle relit son brouillon et dit s’il le juge faux.

| Jeu | Brouillons faux signalés | Brouillons justes signalés à tort |
|---|---:|---:|
| TaskBench | 45 / 183 (24,6 %) | 22 / 104 (21,2 %) |
| MuSiQue-Ans | 46 / 136 (34 %) | 28 / 136 (21 %) |

Sur TaskBench, la correction répare 4 des 45 brouillons faux signalés et dégrade 2 des 22 justes. Sur MuSiQue-Ans, les fausses alertes produisent 4 dégradations : 3 abstentions et « Third-largest » → « Third ».

Sur WorkBench, il relit chaque écriture avant son exécution :

- il approuve 539 écritures sur 554, dont **17 absentes du corrigé** ;
- il bloque **7 des 24 écritures fausses** (29 %) ;
- 7 seulement de ses 15 blocages sont justes ;
- bilan : 437 réussites contre 438 pour Solo.

Ce qu’il laisse passer est ce que l’agent fait lui-même de travers : un champ `notes` non demandé, une ligne vide perdue dans un e-mail, « la tâche la plus urgente » prise dans la colonne In Review, « donner les clients à Nadia » traduit en e-mail au lieu d’une réaffectation.

### Comme arbitre entre plusieurs réponses *(confiance élevée sur les comptes, moyenne sur l’interprétation)*

Dans Swarm, le même modèle reçoit trois propositions et produit la réponse finale.

**TaskBench.**

- Il reprend le plan d’un candidat dans 260 cas sur 300.
- Dans les 27 cas non unanimes où au moins un candidat est exact, il retient la bonne réponse **22 fois**, contre 18 pour un vote majoritaire.
- En 2 contre 1, il choisit la minorité exacte 3 fois sur 3, mais perd 3 des 13 cas où la majorité avait raison.

**WorkBench.**

- Il va contre la majorité 112 fois. Le plus souvent, c’est pour clore plus tôt quand le travail est fait (47 fois, toutes réussies) ou pour passer directement à la bonne écriture (14 fois).
- Il n’introduit jamais une écriture absente du corrigé.
- Sa propre sortie est illisible dans 16,9 % des tours.

### Comme inventeur d’une solution nouvelle *(confiance élevée)*

- **TaskBench :** ses 38 plans nouveaux ne réussissent qu’**une fois**. Il n’introduit jamais un outil absent des candidats ; ses nouveautés sont des arguments (34) ou des arêtes (4).
- **MuSiQue-Ans :** ses 8 réponses nouvelles sont **toutes fausses**.
- Quand il perd un candidat juste, c’est par excès de correction : il supprime une dépendance, vide un argument, ou annonce convertir un format puis ne le fait pas.

### Un biais vers la réponse *(confiance élevée)*

Sur MuSiQue-Ans, quand les candidats se partagent entre réponse et abstention :

- si la majorité s’abstient, le coordinateur répond quand même 11 fois sur 20 ;
- si la majorité répond, il ne s’abstient jamais (0 sur 13) ;
- quand les trois s’abstiennent, il s’abstient aussi (31 sur 31).

Sa règle implicite est « répondre si un candidat répond ».

### Pourquoi c’est intéressant

- **Le modèle discrimine mieux en comparant des réponses qu’en jugeant une réponse seule.** C’est cohérent avec ce qu’on observe sur d’autres modèles, mais rarement mesuré sur des traces réelles.
- **Un contrôle utile doit s’appuyer sur une information externe** (schéma des outils, état de l’environnement, règle métier), pas sur l’avis du même modèle.

---

## 7. Ce que provoque une demande de relecture

### Ce qu’on observe *(confiance élevée sur les comptes, basse sur les cas isolés)*

**WorkBench (Loop).** Après que l’agent a proposé de clore, on lui demande de vérifier son travail.

| Suite observée (283 essais avec une proposition de clôture) | Essais |
|---|---:|
| Clôture immédiate | 161 |
| Lectures supplémentaires, puis clôture | 73 |
| Une sortie inexploitable, puis clôture | 35 |
| Deux sorties inexploitables, arrêt | 7 |
| Lectures, puis arrêt | 4 |
| Écritures, puis clôture | 3 |

- La relecture **fait tronquer davantage** : 12,9 % des appels après la demande, contre 8,6 % avant.
- 10 essais ont été arrêtés après la relecture alors que l’état était déjà conforme. Solo réussit 6 de ces 10 tâches.
- Elle ne produit une écriture que dans 4 essais sur 283, dont une seule utile.
- **Deux fois, elle pousse le modèle à défaire une bonne décision.** Il avait refusé, à raison, de créer une fiche client qui existait déjà. Après la demande de relecture, il la crée (`customer_relationship_manager/20` et `/25`). Ce comportement ressemble à de la complaisance envers la demande, mais deux cas ne suffisent pas à l’établir.

**MuSiQue-Ans (Loop).** La relecture change 35 réponses sur 300 et en corrige 12 :

| Type de correction | Nombre |
|---|---:|
| Abstention → réponse | 6 |
| Raccourcissement du format | 3 |
| Sortie invalide → réponse | 1 |
| Choix entre deux dates du passage | 1 |
| Vraie correction d’entité (Martin Luther → Katharina von Bora) | 1 |

Aucune réponse juste n’est dégradée. Les 23 autres changements sont des reformulations, comme « William Sherman » → « William Tecumseh Sherman ».

**MuSiQue-Ans (Verifier).** Quand la revue signale un problème, le modèle passe 3 fois d’une réponse juste à une abstention.

**TaskBench (Loop).** La relecture modifie le plan évalué dans 50 cas sur 300 : 8 corrections, 1 dégradation, 41 plans faux avant et après.

### Pourquoi c’est intéressant

- **« Vérifie ton travail » n’est pas une instruction neutre.** Elle déplace le seuil de réponse (vers plus de réponses sur MuSiQue-Ans) et allonge le raisonnement (vers plus de troncatures sur WorkBench), plus qu’elle ne fait trouver des erreurs.
- **Une relecture utile doit dire quoi vérifier** (un invariant, un champ, un état), plutôt que demander une vérification générale.

---

## 8. Ses vraies erreurs : conventions implicites et logique des consignes

### Ce qu’on observe *(confiance moyenne, classement par une seule lecture)*

Sur les 19 tâches WorkBench ratées par les cinq architectures, la plupart des erreurs viennent d’**une convention que la consigne ne dit pas** :

- **« La tâche la plus proche ».** Le corrigé prend la tâche Backlog la plus proche de l’échéance. Le modèle prend la plus proche non terminée, In Review ou In Progress comprises (`project_management/70`, `/74`, `/75`).
- **« Si la croissance de A dépasse celle de B ».** Le modèle compare un pourcentage à une valeur brute, ou conclut « pas de croissance » quand les deux variations sont négatives (−1,7 % contre −37,5 %) (`multi_domain/135`, `/171`, `/174`).
- **Le jour courant sans donnée** est lu comme une valeur nulle, d’où une « baisse de 100 % » (`analytics/74`).
- **« Move by 2 hours »** est interprété comme « avancer de deux heures » par deux configurations (`calendar/25`).

Deux erreurs sont franchement du modèle :

- « less than 11 at any time » est lu comme « toujours moins de 11 » (`multi_domain/145`) ;
- « Give Nadia … customers » devient un e-mail au lieu d’une réaffectation (`customer_relationship_manager/55`).

Sur MuSiQue-Ans, les vraies erreurs de raisonnement sont surtout **temporelles** ou **de couverture** :

- « Rosaline Bozimo » au lieu de son successeur, l’actuel juge en chef ;
- « Germany and the Soviet Union » au lieu de « Soviet Union ».

Sur TaskBench, les erreurs nettes du modèle sont des ajouts inutiles, comme un second `Image Downloader` pour un fichier déjà local.

**Les erreurs d’écriture sont partagées entre tirages.** Sur WorkBench, parmi les 32 écritures fausses exécutées par Vote, 16 avaient été proposées par au moins deux candidats sur trois. Le vote ne filtre donc presque jamais une mauvaise écriture.

### Pourquoi c’est intéressant

- **Sur des tâches métier, la compétence de base est là ; ce qui manque, c’est le contexte.** Une définition explicite (« tâche la plus proche = en Backlog », « croissance = variation relative ») corrigerait plus d’échecs qu’une architecture plus coûteuse.
- C’est aussi une limite des corrigés : plusieurs de ces conventions sont discutables, et une partie de ces « erreurs » n’en est pas une.

---

## 9. Où partent les tokens

### Ce qu’on observe *(confiance élevée, sauf mention)*

**Dans une boucle d’agent, l’entrée domine.** Sur WorkBench, les tokens d’entrée font 95,6 à 95,9 % du total, quelle que soit l’architecture. L’invite du premier tour (consignes, catalogue d’outils, tâche) pèse 8 294 tokens, soit **91 % des tokens d’entrée** de l’agent. L’historique n’ajoute qu’environ 300 tokens par tour : 9 558 tokens au tour 5, 12 061 au tour 15.

**La part du raisonnement dans la sortie** *(confiance basse)*. Le texte du raisonnement n’est pas stocké. En comparant les tokens de sortie à la longueur du texte visible (au plus 4,3 caractères par token observés), le raisonnement pèserait environ 48 % des tokens générés par un premier appel TaskBench, 33 % pour la réécriture de Loop et environ 20 % pour le coordinateur de Swarm. Le modèle raisonne moins quand il compare des propositions que quand il les produit.

**Sur MuSiQue-Ans, la sortie par essai varie beaucoup** : médiane de 488 tokens pour Solo, moyenne de 1 064. Une minorité de questions difficiles concentre l’essentiel de la consommation.

### Pourquoi c’est intéressant

- **Pour un agent, l’optimisation de coût passe par le cache d’invite**, pas par la réduction de l’historique. Trois candidats qui reçoivent la même invite ne coûtent qu’environ 1,18 fois Solo si l’invite commune est comptée une fois.
- **La part de raisonnement peut servir d’indicateur** du rôle d’un appel : élevée pour produire, faible pour comparer.

---

## 10. Conseils pour utiliser ce modèle

1. **Dimensionner le budget par tour selon l’historique**, ou au minimum relever le plafond de 1 024 tokens. Après une troncature, **relancer l’appel** au lieu de demander de reformater une réponse vide.
2. **Surveiller la longueur du raisonnement** : une sortie anormalement longue pour sa famille de tâches signale une probable erreur ou une abstention. C’est un déclencheur de vérification gratuit.
3. **Réparer le format côté code** : arguments nommés vers tableau, chaînes au lieu d’objets, retrait des parenthèses et des unités. Renvoyer l’erreur du parseur plutôt qu’une consigne générale.
4. **Soigner les exemples de la consigne** : le modèle les copie. Ne pas y mettre de forme qu’on ne veut pas voir.
5. **Garder l’abstention comme un signal utile** et mesurer toute technique qui la réduit sur des questions sans réponse.
6. **Préférer la comparaison à la critique** : faire choisir le modèle entre plusieurs propositions, et réserver la vérification à des contrôles externes (schéma, état, règle métier).
7. **Écrire les conventions métier dans la consigne** : « tâche la plus proche », « croissance », sens d’un décalage horaire.
8. **Éviter les relectures génériques** du type « vérifie ton travail » ; préférer une vérification ciblée.
9. **Compter sur le cache d’invite** pour les architectures à plusieurs candidats.
10. **Répéter les mesures** : un seul run ne suffit pas à départager deux réglages proches.

## Limites

- **Un seul modèle, une seule configuration** : température 0,2, raisonnement activé, un serveur partagé. Le comportement peut changer avec la température, la version du gabarit de conversation ou le moteur d’inférence.
- **Le texte du raisonnement n’est pas enregistré.** Tout ce qui concerne son contenu est déduit de longueurs ; la part du raisonnement dans la sortie est une estimation.
- **Pas de condition sans raisonnement.** On ne peut pas dire si le raisonnement aide ou nuit globalement, seulement comment il se comporte.
- **Les classements manuels** (bonnes réponses rejetées, corrigés discutables, conventions implicites) sont le fait d’un seul annotateur.
- **Plusieurs observations reposent sur de petits échantillons** : la complaisance envers la relecture (2 cas), les réponses nouvelles du coordinateur (38 et 8 cas), les levées d’abstention par connaissance propre (2 cas sur 6).
- **Les jeux ont leurs propres défauts** : corrigés faux ou inatteignables, gabarits répétés. Ils sont décrits dans [l’analyse des traces](ANALYSE-DES-TRACES.md).

## Ce qu’il faudrait mesurer ensuite

*Les points 1 à 4 ont été mesurés sur WorkBench par la campagne Q1 du 10 décembre : [résultats](../results/2026-12-10-q1-workbench/README.md). Le raisonnement enregistré ne tourne pas en rond (moins de 0,5 % de phrases répétées) ; ses tours longs hésitent entre des interprétations de la consigne et cherchent à deviner le correcteur.*

1. **Enregistrer le texte du raisonnement** (`reasoning_content`) pour voir où il tourne en rond, notamment sur les tâches de créneau libre.
2. **Faire varier le plafond par tour** (1 024, 2 048, 4 096) sur WorkBench, avec et sans relance après troncature.
3. **Comparer raisonnement activé et désactivé** sur les trois jeux.
4. **Répéter chaque configuration** plusieurs fois pour mesurer la variance propre du serveur.
5. **Mesurer l’abstention sur MuSiQue-Full**, qui contient des questions sans réponse.
6. **Tester des températures plus élevées** pour voir si la diversité des candidats augmente sans dégrader chaque tirage.

## Sources

Les comptes reposent sur les champs des traces : `steps[].finish`, `steps[].text`, `steps[].output_tokens`, `steps[].input_tokens`, `steps[].format_error`, `candidates[]`, `metrics` et `answer`, joints aux corrigés amont par l’identifiant de cas. Les règles citées viennent de :

- [`benchmark.py`](../benchmarks/qwen_swarm/benchmark.py) pour l’appel au modèle ;
- [`research_environments.py`](../benchmarks/qwen_swarm/research_environments.py) pour le plafond par tour de WorkBench ;
- [`research_output.py`](../benchmarks/qwen_swarm/research_output.py) pour le format des directives et `repair_tool_output`.

Les traces brutes ne sont pas publiées dans ce dépôt ; elles se régénèrent en suivant le [guide de reproduction](REPRODUCTION.md).
