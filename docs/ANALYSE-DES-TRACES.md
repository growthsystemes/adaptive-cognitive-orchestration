# Ce que révèlent les traces · analyse approfondie des trois jeux

Les résultats publiés comparent des scores. Cette analyse ouvre les **traces complètes** des deux runs : les 3 460 essais de la campagne du 8 décembre et les 951 essais WorkBench du soir. Elle lit le texte de chaque appel au modèle, les plans et réponses intermédiaires, les raisons d’arrêt de la génération, les décisions du coordinateur et les corrigés des jeux. L’objectif est de comprendre **d’où viennent les écarts** entre architectures, et ce qu’ils permettent réellement de conclure.

[Retour à l’étude](../README.md) · [Résultats de la campagne](../results/2026-12-08/README.md) · [Run WorkBench à cinq architectures](../results/2026-12-08-workbench-ensembles/README.md)

## Méthode et niveau de preuve

- **Sources.** Traces finales `taskbench-002.jsonl`, `musique-ans-002.jsonl`, `workbench-002.jsonl` et rejeux du vote de la campagne, essais individuels du run WorkBench du soir. Les corrigés viennent des fichiers amont épinglés dans le [manifeste](../datasets/2026-12-08.json). Les verdicts recalculés avec la fonction de score du dépôt redonnent exactement les verdicts publiés, sur les 1 500 verdicts TaskBench comme sur les totaux MuSiQue-Ans et WorkBench.
- **Ce que les traces contiennent.** La réponse de chaque appel, ses tokens et sa raison d’arrêt (`stop` ou `length`). Le texte du raisonnement (thinking) n’est **pas** conservé : sa longueur se déduit des tokens de sortie.
- **Trois niveaux de confiance.** *Élevée* : comptage déterministe sur les traces. *Moyenne* : classement heuristique, relisible. *Basse* : jugement manuel sur un échantillon. Les jugements manuels (réponse juste mais rejetée, corrigé discutable) sont signalés comme tels.
- **Limites communes.** Une seule graine de référence, un seul modèle, un serveur partagé. Les traces brutes ne sont pas publiées dans ce dépôt ; elles se régénèrent en suivant le [guide de reproduction](REPRODUCTION.md).

## Synthèse

1. **Les écarts entre architectures sont du même ordre que le bruit d’un seul appel.** Sur TaskBench, six appels qui reçoivent exactement la même consigne obtiennent de 104 à 113 plans exacts, et le Solo publié est le plus bas. La graine fixée ne rend pas la sortie reproductible.
2. **Une part importante des échecs vient de l’instrument de mesure, pas du modèle.** Corrigés incohérents ou inatteignables sur TaskBench, réponses justes rejetées par la correspondance exacte sur MuSiQue-Ans, arrêt du harnais après deux sorties tronquées sur WorkBench. Ces défauts pèsent plus que l’écart entre deux architectures.
3. **Les appels supplémentaires corrigent surtout la forme et le seuil de réponse, rarement le raisonnement.** La relecture de Loop remet des arguments au bon format ou lève une abstention. Le coordinateur de Swarm sélectionne un candidat existant et n’invente presque jamais une solution juste.
4. **Les candidats d’un ensemble sont fortement corrélés.** Ils réussissent ou échouent ensemble, ce qui limite ce qu’un vote ou une synthèse peut apporter.
5. **Sur WorkBench, le gain de Vote et Swarm est un gain de robustesse à la troncature.** Il vient en totalité, ou presque, d’essais que Solo perd parce que deux sorties tronquées d’affilée arrêtent l’essai. Sur les décisions elles-mêmes, aucune architecture ne fait mieux que Solo.
6. **Un contrôle par le même modèle ne voit pas les erreurs systématiques.** La revue de Verifier signale presque autant de brouillons justes que de brouillons faux.
7. **L’accord entre candidats est un bon signal de routage et un mauvais signal de vérité.** Il permet d’économiser des appels sans changer les verdicts, mais des dizaines de réponses unanimes restent fausses.

## 1. Le bruit d’un appel unique

**Six tirages de la même consigne donnent de 104 à 113 plans exacts sur TaskBench** *(confiance élevée)*. Solo, le brouillon de Loop et le brouillon de Verifier reçoivent la même consigne avec la graine 42. Les trois candidats de Swarm la reçoivent avec trois autres graines. Ils obtiennent respectivement 104, 108 et 105, puis 113, 110 et 110 plans exacts, soit **108,3 en moyenne**. Deux de ces appels se contredisent sur 14 à 24 cas. À graine égale, Solo et le brouillon de Loop ne produisent un texte identique que **6 fois sur 300**, et le même plan 148 fois : le serveur d’inférence n’est pas déterministe.

Rapportés à la moyenne d’un appel unique plutôt qu’au Solo publié, les gains deviennent **+10,7 plans pour Swarm**, +6,7 pour Loop, +5,7 pour Vote et −1,3 pour Verifier, au lieu de +15, +11, +10 et +3. Quatre des onze plans nets de Loop viennent déjà de son brouillon, donc du tirage et non de la relecture. **Seul Swarm dépasse clairement le meilleur des six appels uniques** (119 contre 113).

Sur MuSiQue-Ans, les trois candidats pris seuls obtiennent 155, 153 et 152 réponses exactes, au niveau de Solo (153). Le brouillon de Loop en obtient 151 : sur ce jeu, tout le gain de Loop vient bien du second appel.

**Conséquence.** Les intervalles publiés rééchantillonnent les cas, pas les tirages. Ils ignorent cette variance. Départager deux architectures proches, comme Loop et Swarm, demande plusieurs exécutions indépendantes.

## 2. TaskBench · planifier des appels d’outils

### Les échecs ont le même profil pour toutes les architectures *(confiance élevée)*

| Architecture | Échecs | Plan illisible | Outils faux | Outils justes, dépendances fausses | Seuls les arguments faux |
| --- | ---: | ---: | ---: | ---: | ---: |
| Solo | 196 | 0 | 66 | 78 | 52 |
| Loop | 185 | 4 | 60 | 75 | 46 |
| Swarm | 181 | 0 | 58 | 74 | 49 |
| Vote | 186 | 0 | 62 | 74 | 50 |
| Verifier | 193 | 7 | 64 | 77 | 45 |

Chaque échec est classé dans la catégorie la plus en amont. Dans les échecs de Solo, une étiquette pouvant en cumuler plusieurs, on compte 143 dépendances fausses (122 manquantes, 87 en trop, 12 inversées) et 165 arguments faux. Parmi ces derniers, 93 portent sur une référence à la sortie d’une autre étape et 110 sur une valeur littérale. **Aucune architecture ne fait disparaître une famille d’erreurs** : elles déplacent quelques cas à la marge.

### Une partie des corrigés est discutable ou inatteignable *(confiance élevée sur les comptes)*

- **Sur la famille dailylifeapis, aucune des 9 053 dépendances du corrigé ne transmet de donnée.** Elles imposent un ordre d’exécution, alors que la consigne définit une dépendance comme le passage d’une sortie à l’étape suivante. Sur les chaînes et graphes de cette famille, Solo réussit **4 cas sur 68** et le meilleur bras 8.
- **22 cas sont inatteignables par construction.** Leur corrigé contient une référence à une étape sans la dépendance correspondante, alors que le parseur rejette ce cas. Aucun bras n’en réussit un.
- **123 des 750 valeurs littérales du corrigé** n’apparaissent pas dans la demande, par exemple une note entièrement rédigée que l’utilisateur n’a jamais donnée.
- **174 cas ne sont réussis par aucune des dix tentatives enregistrées.** Le corrigé y présente au moins une de ces particularités dans 107 cas, contre 15 des 126 cas réussis au moins une fois. Sur un échantillon de dix de ces cas relus à la main, aucun ne montre une erreur nette du modèle *(confiance basse)*.

Avec un score qui ignore les dépendances de dailylifeapis, Solo passe de 104 à 122, Loop à 134 et Swarm à 136. **Le classement ne change pas, mais les niveaux absolus sont fortement sous-estimés.**

### Ce que fait la relecture de Loop *(confiance élevée)*

Loop ne modifie le plan évalué que dans **50 cas sur 300**. Il en corrige 8, en dégrade 1 et en change 41 sans modifier le verdict. **Cinq des huit corrections transforment des arguments nommés en liste ordonnée**, le format demandé. Avec une comparaison des arguments qui ignore ce format, le bilan de Loop face à Solo passe de 16 gains et 5 pertes à 12 gains et 6 pertes. Une deuxième passe **ne répare jamais un brouillon illisible** (0 sur 4 pour Loop, 0 sur 7 pour Verifier) : le relecteur reproduit le format que le parseur a rejeté.

### Ce que fait le coordinateur de Swarm *(confiance élevée)*

- Les trois candidats ne produisent jamais le même texte, mais ils proposent **le même plan évalué dans 170 cas**. Le chiffre publié de 111 cas unanimes compare le graphe complet, identifiants locaux compris.
- **L’accord prédit la réussite sans la garantir** : Swarm réussit 96 des 170 cas unanimes (56 %), 14 des 60 cas à deux contre un (23 %) et 3 des 50 cas où tout diffère (6 %). **74 plans unanimes sont faux.**
- Le coordinateur reprend le plan d’un candidat dans **260 cas**. Ses 38 plans nouveaux ne réussissent **qu’une fois**, et n’introduisent jamais un outil absent des candidats.
- Sa valeur est celle d’un **arbitre** : dans les 27 cas non unanimes où un candidat est exact, il réussit 22 fois, contre 18 pour le vote. En deux contre un, il retient la minorité exacte 3 fois sur 3. Ses 5 pertes de candidats justes viennent de corrections excessives, par exemple la suppression de dépendances d’ordre.
- **Une meilleure clé de vote, sans appel supplémentaire.** Voter sur ce que le score mesure plutôt que sur le graphe complet ferait passer Vote de 114 à 117. Ne synthétiser qu’en l’absence d’unanimité sur cette clé garde 119 réussites sur 300 et économise **16,4 % des tokens de Swarm**, contre 11,1 % avec la règle publiée.

### Le plafond de génération ne joue presque aucun rôle *(confiance élevée)*

La médiane est d’environ 750 tokens de sortie par appel, et le plus long appel de Solo utilise 21 % de son plafond. Seuls **9 appels sur 2 774** sont tronqués, tous sur des cas ratés par toutes les architectures. Un candidat plafonné à 8 960 tokens réussit 37 % des cas, contre 34,7 % pour Solo à 35 840. **Un raisonnement long signale la difficulté et ne l’accompagne pas d’un meilleur résultat** : Solo réussit 45 cas sur 102 dans le tiers des appels les plus courts, contre 23 sur 99 dans le tiers le plus long.

### La revue de Verifier discrimine à peine *(confiance élevée)*

Lorsqu’elle est lisible, la revue signale un problème dans **24,6 % des brouillons faux et 21,2 % des brouillons justes**. La correction répare 4 brouillons et en dégrade 2.

## 3. MuSiQue-Ans · répondre à une question en plusieurs sauts

### La majorité des échecs relève du format ou du corrigé *(confiance élevée pour les classes de surface, moyenne pour l’adjudication manuelle)*

| Échecs sur 300 | Solo | Loop | Swarm | Vote | Verifier |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sortie illisible | 1 | 4 | 0 | 0 | 1 |
| Abstention sur une chaîne dont le corrigé est faux | 26 | 22 | 24 | 25 | 26 |
| Autre abstention | 28 | 22 | 20 | 30 | 27 |
| Réponse juste rejetée par la correspondance exacte | 65 | 61 | 67 | 64 | 61 |
| Réponse attestée par un passage, mais différente du corrigé | 23 | 21 | 23 | 23 | 23 |
| Erreur de raisonnement nette | 4 | 7 | 5 | 7 | 6 |
| **Total** | **147** | **137** | **139** | **149** | **144** |

- **61 à 67 échecs par architecture sont des réponses justes rejetées par le score**, soit 42 à 48 % des échecs. La normalisation supprime la ponctuation sans la remplacer par une espace : « third-largest » devient « thirdlargest », et « Third » comme « third largest » échouent. « KUAT-TV (channel 6) » échoue face à l’alias « KUAT-TV 6 ». Le diagnostic de préfixe publié ne récupère que 10 de ces cas pour Solo.
- **Les erreurs de raisonnement nettes ne représentent que 4 à 7 cas par architecture.**
- **35 cas (12 %) reposent sur un saut faux du corrigé.** Le Myanmar y est présenté comme la frontière naturelle entre la Thaïlande et le Laos (c’est le Mékong, 19 cas), l’Arabie saoudite comme une région au nord d’Israël (9 cas), et deux villes sont rattachées au comté d’un homonyme (7 cas). Le modèle s’y abstient 22 à 26 fois, ce qui est le comportement fidèle aux passages.
- En comptant les réponses justes comme réussies, on obtient **Solo 218, Loop 224, Swarm 228, Vote 215, Verifier 217**. L’avance de Loop sur Solo passe de 10 à 6 cas, et Swarm passe devant.

### Les 300 questions ne sont pas 300 observations indépendantes *(confiance élevée)*

Elles ne portent que sur **144 dernières sous-questions distinctes**. Une même sous-question revient jusqu’à 14 fois. **133 cas sont réussis par les cinq architectures, 122 ratés par toutes, et toutes les différences tiennent dans 45 cas.** Deux groupes de questions produisent à eux seuls tout le gain de Swarm sur les chaînes à quatre sauts. Regroupé par sous-question, le test de signe de Loop face à Solo passe de p = 0,076 à p = 0,17 : l’intervalle publié, qui traite chaque cas comme un groupe, est optimiste.

### Ce que changent les appels supplémentaires *(confiance élevée)*

- **Loop.** La relecture modifie 35 réponses. Ses 12 corrections comprennent **6 abstentions levées**, 3 raccourcissements de format, 1 sortie illisible récupérée, 1 choix entre deux dates citées et **1 seule vraie correction d’entité**. Au moins 2 abstentions levées s’appuient sur une relation qu’aucun passage n’énonce, donc sur les connaissances propres du modèle *(confiance moyenne)*.
- **Swarm.** Le coordinateur reprend exactement la réponse d’un candidat dans **283 cas sur 300**. Ses 8 réponses inventées sont toutes fausses. Ses 10 récupérations face au vote comprennent 6 cas où il retient le seul candidat qui répond contre une majorité qui s’abstient, 3 raccourcissements et 1 bonne entité minoritaire. Il ne s’abstient jamais quand le vote répond. Sa valeur tient surtout à une règle implicite : **répondre si un candidat répond**.
- **Vote.** Il fait moins bien que Solo (151 contre 153) à cause de la corrélation entre candidats : **16 cas ont deux bons candidats sur trois, 23 n’en ont qu’un**, et le vote perd ces 23 cas. Dans 13 d’entre eux, les abstentions l’emportent parce qu’elles partagent toutes la même clé, alors que les bonnes réponses se dispersent en plusieurs formulations.

### Les preuves : Swarm répond plus souvent, il ne cite pas mieux *(confiance élevée)*

Sur les seuls essais où l’architecture donne une réponse, le F1 des passages cités va de **92,5 (Solo) à 93,5 (Swarm)**. Le 79,8 publié pour Swarm vaut 93,5 × 256 réponses / 300, une abstention comptant zéro. L’écart publié sur la qualité des preuves mesure donc surtout le taux de réponse. Solo cite plus souvent un sous-ensemble strict des passages attendus (45 réponses contre 26 à 30 pour les autres).

### Budget et longueur *(confiance élevée)*

Solo utilise au plus 13 672 tokens sur 35 840. Les troncatures sont rares (12 candidats sur 900) et se concentrent sur les chaînes au corrigé faux, où le modèle tourne en rond. **Une réponse longue annonce un échec** : médiane de 362 tokens pour les réponses exactes de Solo, 1 730 pour ses abstentions. La revue de Verifier est illisible dans 9 % des cas et laisse alors passer le brouillon. Lisible, elle signale un problème dans 34 % des brouillons faux et 21 % des brouillons justes.

**À surveiller.** Loop et Swarm gagnent surtout en répondant là où Solo s’abstient. Sur ce lot, où toutes les questions ont une réponse, cela paie. Sur un jeu qui contient des questions réellement sans réponse, comme MuSiQue-Full, ou en production, ce même comportement pourrait produire des réponses non fondées. Il faut le mesurer avant de généraliser.

## 4. WorkBench · agir dans un environnement simulé

### La cause dominante des échecs est un arrêt du harnais *(confiance élevée)*

Le harnais traite une sortie inexploitable en demandant au modèle de reformater sa réponse précédente. Si le tour suivant est encore inexploitable, l’essai s’arrête sans clôture. Or une sortie tronquée à 1 024 tokens a un texte **vide dans 74 % des cas** chez Solo : le raisonnement a consommé tout le plafond. Le harnais demande alors de « reformater » une réponse vide.

| Échecs sur 317 tâches | Solo | Verifier | Loop | Vote | Swarm |
| --- | ---: | ---: | ---: | ---: | ---: |
| Total | 55 | 52 | 59 | 39 | 33 |
| **Arrêt après deux sorties inexploitables** | **36** | **33** | **45** | **18** | **16** |
| … dont l’état était déjà conforme | 10 | 10 | 20 | 7 | 3 |
| Clôture volontaire avec un état faux | 18 | 18 | 14 | 20 | 16 |
| Plafond de tours ou de budget | 1 | 1 | 0 | 1 | 1 |

Dans ces arrêts, les appels des deux derniers tours sont tronqués dans tous les cas sauf un. Les boucles de lectures et les erreurs d’outil sont quasi absentes.

- **La troncature croît avec l’historique.** Chez Solo, 8,9 % des appels sont tronqués : 0 % au premier tour, puis 17 à 21 % à partir du quatrième, quand le modèle doit raisonner sur des observations. Un essai avec au moins une troncature échoue **dans 52 % des cas, contre 6,2 % sans troncature**.
- **40 tâches demandent « le premier créneau libre ».** Le calendrier renvoie cinq événements au plus par recherche, ce qui oblige à raisonner sur plusieurs pages. Ces tâches, 12,6 % du jeu, produisent **64 % des arrêts**.

### Le gain de Vote et Swarm est un gain de robustesse *(confiance élevée sur les comptes, moyenne sur la causalité)*

- Vote passe de 36 à 18 arrêts, mais ses autres échecs passent de 19 à 21 : **la totalité de son gain net** (+16) vient des arrêts évités. Pour Swarm, c’est 91 % du gain net (+22).
- **Sur les clôtures volontaires avec un état faux, aucune architecture ne fait mieux que Solo.** Les ensembles ne prennent pas de meilleures décisions ; ils tirent plusieurs fois au même état et survivent plus souvent à une sortie tronquée.
- **Les tirages sont corrélés.** Les trois candidats sont inexploitables ensemble dans 5,5 % des tours, environ 26 fois plus que s’ils étaient indépendants. Après un premier candidat inexploitable, le deuxième n’est exploitable que 40 % du temps. Dans 18 % des tours de Vote, les trois textes sont strictement identiques.
- **Le vote ne filtre presque jamais une mauvaise écriture.** Les candidats ne divergent sur les arguments d’une écriture que dans 8 tours : quand ils se trompent, ils se trompent ensemble.
- **La clé de vote inclut le texte de la clôture.** Deux clôtures formulées différemment ne s’additionnent donc jamais : 1 seul tour de clôture sur 247 est unanime. Sur le fond (même action, ou clôture dans les deux cas), l’accord est de **64 % des tours** pour Vote, contre 46 % publiés.
- **Le coordinateur de Swarm abrège plus qu’il ne corrige.** Il va contre la majorité 112 fois, le plus souvent pour clore dès que les écritures sont faites (47 fois, toutes réussies) ou pour passer directement à l’écriture attendue (14 fois). Il n’introduit jamais une écriture absente du corrigé. Swarm fait ainsi 4,42 tours par essai contre 5,02 pour Vote, donc moins d’occasions de tronquer. Il sauve aussi 16 des 83 tours où les trois candidats sont inexploitables. C’est l’explication la plus plausible de l’écart entre Swarm et Vote, qui reste compatible avec zéro *(confiance moyenne)*.

### Loop : la relecture déclenche des troncatures, presque jamais des corrections *(confiance élevée)*

Après la demande de relecture, 161 essais sur 283 clôturent immédiatement et 73 font des lectures avant de clôturer. **Seuls 4 essais écrivent après la relecture**, et une seule de ces écritures est utile. Le taux de troncature passe de 8,6 % avant la relecture à 12,9 % après. Les 20 cas « état conforme sans clôture » se partagent en **10 arrêts avant toute proposition de clôture, autant que Solo, et 10 arrêts provoqués par la relecture**. La baisse des effets indésirables (9 cas contre 15) ne s’explique pas par la relecture : Loop s’arrête plus souvent avant d’écrire.

### Verifier : la revue rate les erreurs qui comptent *(confiance élevée, 530 tâches)*

Sur 554 écritures revues, la revue en approuve 17 qui sont absentes du corrigé et bloque **7 des 24 écritures fausses** proposées. Elle bloque aussi 8 écritures correctes, dont 4 par un verdict illisible. Le bilan net est nul : 437 réussites contre 438 pour Solo. Les erreurs laissées passer sont celles que l’agent commet aussi : un champ non demandé, une ligne vide perdue dans un e-mail, une priorité mal interprétée.

### Les 19 tâches ratées par toutes les architectures *(confiance moyenne)*

Environ **8 relèvent d’une consigne ambiguë ou d’une convention implicite du corrigé** (par exemple, la tâche « la plus proche » prise uniquement dans le Backlog), **7 sont bloquées par la troncature** dans toutes les architectures, 2 viennent d’un évaluateur strict sur la forme (une ligne vide dans la signature d’un e-mail) et **2 seulement sont des erreurs nettes du modèle**.

## 5. Ce que coûtent vraiment les architectures

- **Sur WorkBench, 96 % des tokens sont des tokens d’entrée**, contre 65 à 76 % sur les jeux statiques. L’invite du premier tour (consignes, catalogue d’outils, tâche) pèse 8 294 tokens et représente **91 % de l’entrée** de l’agent ; l’historique n’ajoute qu’environ 300 tokens par tour. Les trois candidats reçoivent la même invite. **En ne comptant qu’une fois chaque invite distincte, Vote coûte 1,18 fois Solo et Swarm 2,00 fois**, au lieu de 3,27 et 3,81. Sur un serveur qui réutilise les préfixes déjà calculés, le coût réel se rapproche de ce chiffre. Les tokens générés restent multipliés par 3,4 et 4,0.
- **Coût par réussite supplémentaire face à Solo.** Environ 98 000 tokens pour Loop et 218 000 pour Swarm sur TaskBench, 115 000 pour Loop et 449 000 pour Swarm sur MuSiQue-Ans, 1,8 à 2,0 millions pour Swarm et Vote sur WorkBench.
- **Le routage par l’accord est le levier d’économie le plus sûr.** Sur TaskBench, synthétiser seulement en l’absence d’unanimité sur la clé évaluée économise 16,4 % des tokens de Swarm sans changer un seul verdict. Sur WorkBench, arrêter Vote dès que deux candidats concordent produit exactement les mêmes décisions pour **16,5 % de tokens en moins**. Ce dernier rejeu est exact, car les trajectoires ne changent pas.

## 6. Ce qui nuance les conclusions publiées

| Conclusion publiée | Ce que montrent les traces |
| --- | --- |
| Loop gagne 11 plans nets face à Solo sur TaskBench | 4 viennent du tirage du brouillon ; environ la moitié du reste est une correction de format des arguments. |
| Swarm gagne +5,0 points sur TaskBench | Face à la moyenne d’un appel unique, le gain est de +3,6 points (+10,7 plans) ; il reste le seul à dépasser clairement le bruit. |
| Swarm obtient le meilleur F1 des preuves sur MuSiQue-Ans | L’écart mesure surtout le taux de réponse : sur les réponses données, le F1 varie de 92,5 à 93,5. |
| Loop obtient le plus de réponses exactes sur MuSiQue-Ans | Avec les réponses justes rejetées par le score, Swarm passe devant (228 contre 224) ; les deux restent dans le bruit d’évaluation. |
| Unanimité sur 111 cas TaskBench et sur environ la moitié des tours WorkBench | Ces chiffres dépendent de la clé : 170 cas sur ce que le score mesure, 64 % des tours sur le fond de l’action. |
| Sur WorkBench, une partie du gain de Vote et Swarm tient à la robustesse | C’est la totalité du gain net de Vote et 91 % de celui de Swarm. |
| Loop réduit les effets indésirables sur WorkBench | La baisse est observée, mais elle ne vient pas de la relecture : Loop s’arrête plus souvent avant d’écrire. |
| Vote et Swarm consomment 3,27× et 3,81× Solo sur WorkBench | En comptant une seule fois les invites identiques, 1,18× et 2,00×. |
| L’arrêt à l’unanimité ne peut pas être rejoué sur WorkBench | C’est vrai pour le coordinateur, mais l’arrêt de Vote à deux voix concordantes se rejoue exactement. |

## 7. Ce qu’on en déduit

**Pour concevoir un agent avec ce modèle**

1. **Corriger la forme de façon déterministe avant d’ajouter des appels.** Remettre les arguments au format attendu, normaliser les réponses courtes et ne plus suggérer de parenthèses dans les exemples de format captent une bonne part de ce que Loop apporte, sans appel supplémentaire.
2. **Traiter la troncature comme une panne, pas comme une erreur de format.** Avec le raisonnement activé, un plafond de 1 024 tokens par tour est trop bas dès que l’historique s’allonge. Relever ce plafond, ou rééchantillonner après une sortie tronquée au lieu de demander de reformater une réponse vide, devrait récupérer une part importante du gain des ensembles. Une estimation fragile situe Solo autour de 272 à 275 réussites sur 317 avec un tirage de plus, contre 278 pour Vote, pour environ 1,05 fois son coût. **C’est l’expérience à faire en priorité.** *Faite le 10 décembre (Q1) : un plafond de 4 096 tokens donne +9,1 points et rejoint Swarm ; le retirage ne donne que +3,0 points, car le tirage suivant tronque 2 fois sur 3. [Résultats](../results/2026-12-10-q1-workbench/README.md)*
3. **Utiliser l’accord entre candidats pour décider de s’arrêter, pas pour décider qui a raison.** Voter sur ce que la tâche évalue, puis ne solliciter un coordinateur qu’en cas de désaccord.
4. **Ne pas attendre d’un relecteur du même modèle qu’il détecte ses propres erreurs systématiques.** Les erreurs qui comptent sont partagées par l’agent, ses candidats et son vérificateur. Un contrôle utile doit s’appuyer sur une information externe : invariants métier, schéma des outils, état réel de l’environnement.
5. **Mesurer le comportement d’abstention.** Les gains de Loop et Swarm sur MuSiQue-Ans viennent en partie de réponses données là où le modèle s’abstenait. Sur des questions sans réponse, ce gain peut devenir une erreur.

**Pour la prochaine campagne**

1. **Répéter chaque configuration plusieurs fois** et regrouper les cas qui partagent une sous-question ou un gabarit dans les intervalles de confiance.
2. **Corriger ou exclure les cas dont le corrigé est inatteignable ou faux**, et publier une variante de score tolérante au format à côté du score officiel.
3. **Neutraliser la règle d’arrêt après deux sorties inexploitables** sur WorkBench, puis comparer à nouveau les cinq architectures : c’est la seule façon de séparer un gain de raisonnement d’un gain de robustesse. *Fait pour l’agent seul (Q1) ; reste à comparer les ensembles au même budget.*
4. **Mesurer le coût en tokens distincts** ou avec le cache du serveur, en plus des tokens facturables.

## Sources et reproduction

Les comptes reposent sur les champs des traces : `steps[].finish`, `steps[].text`, `steps[].output_tokens`, `steps[].format_error`, `candidates[]`, `metrics` et `answer`, joints aux corrigés amont par l’identifiant de cas. Les règles du harnais citées viennent de [`research_output.py`](../benchmarks/qwen_swarm/research_output.py) (`repair_tool_output`), [`research_workbench.py`](../benchmarks/qwen_swarm/research_workbench.py) et [`research_scores.py`](../benchmarks/qwen_swarm/research_scores.py). Les jugements manuels (réponses justes rejetées, corrigés discutables, échantillons de cas jamais réussis) sont le fait d’un seul annotateur et restent à confirmer par une seconde lecture.
