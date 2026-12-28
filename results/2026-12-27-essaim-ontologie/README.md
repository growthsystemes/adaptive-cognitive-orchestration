# Construire une ontologie à plusieurs · Ce que l’Architecte apporte

**Essaims d’agents · Volet II · 27–28 décembre 2026 · Qwen4-35B-A3B**

Faut-il confier une ontologie à un seul agent, répartir les fichiers entre plusieurs agents ou faire construire plusieurs modèles complets et choisir le meilleur ? Nous comparons neuf méthodes sur vingt lacs de données. Le premier bloc de dix lacs inédits sert à trancher. Le second permet d’explorer les écarts sur des lacs déjà étudiés.

**Décision proposée · Conserver l’agent seul par défaut.** Sur les dix lacs inédits, l’Architecte obtient 0,536 contre 0,522 pour l’agent seul. Son gain moyen de **0,013** reste sous le seuil de 0,050. L’intervalle à 95 % va de −0,040 à +0,067. L’Architecte prend davantage de temps et de calcul sur chacun des dix lacs.

**Pour améliorer la qualité**, les relectures de l’agent seul sont la piste la plus régulière. Elles progressent sur neuf lacs. Leur coût incite à tester une relecture courte centrée sur les mesures métier et les contraintes. **Pour réduire l’attente quand on accepte plusieurs agents**, quatre essais indépendants donnent en 18 minutes un score proche de celui des relectures en 113 minutes. Il reste à démontrer leur équivalence.

L’essaim de quatre agents qui se partagent les sources arrive en tête en moyenne. Son avantage sur quatre essais indépendants tient à **0,010**, avec cinq victoires et cinq défaites. Ces données ne justifient pas encore de généraliser cette coordination.

[Données par lac et par mode](observations.csv) · [Brouillons et étapes](etapes.csv) · [Vérifier les calculs](verifier.py) · [Retour aux autres études](../../README.md)

**[Télécharger le comparateur interactif](https://github.com/growthsystemes/adaptive-cognitive-orchestration/raw/refs/heads/main/results/2026-12-27-essaim-ontologie/comparateur.html)** et ouvrir le fichier HTML dans un navigateur. Il fonctionne hors ligne. Les tableaux complets sont également disponibles en bas de cette page.

## Protocole de la nuit

Un lac est un ensemble de fichiers. À partir de ces seuls fichiers, chaque mode construit les tables, les concepts et les liens d’une ontologie. La tâche T1 d’OntologyBench mesure leur correspondance avec une référence cachée. Une personne peut préférer une autre représentation. Le banc ne teste ni les réponses à des questions métier, ni le coût de maintenance du modèle.

Lors de la première campagne, le 26 décembre, chaque agent s’occupait de ses propres sources. L’équipe a livré dix ontologies sans déclarer de mesure métier. Le 27, nous avons ajouté une étape de révision du modèle entier et testé une autre organisation, l’Architecte. Celui-ci fixe un contrat commun, confie les sujets à des constructeurs, fait vérifier leurs propositions puis charge un agent d’intégrer les liens et les mesures.

Le protocole a fixé le critère avant le lancement. **Une seule comparaison décide**, H contre A sur dix lacs inédits. Il faut à la fois un gain moyen d’au moins 0,050 sur 1 et une borne basse de l’intervalle à 95 % strictement positive. La vitesse est mesurée séparément.

- **Bloc 1, décision.** Neuf lacs BI-Bench et un FDABench, de 14 à 24 fichiers. Une exécution par méthode et par lac, avec le tirage numéroté 2. Le numéro identifie la graine, sans répétition sur ces lacs.
- **Bloc 2, exploration.** Les dix lacs de la nuit précédente, dont six BI-Bench, trois KramaBench et un RelBench. On garde ses résultats à part. La famille, les formats, le volume, les limites d’exécution et la familiarité des lacs empêchent d’attribuer les différences à leur seule taille.
- **Calcul.** Chaque lac pèse autant. Les écarts comparent les deux méthodes sur le même lac. L’intervalle à 95 % provient de 10 000 rééchantillonnages des lacs avec remise. Le test bilatéral inverse les signes des dix écarts selon les 1 024 combinaisons possibles. Ces calculs décrivent la variabilité entre lacs. Ils ne mesurent pas la variabilité d’un second tirage sur le même lac.

## Qualité, durée et dépense sur les dix lacs inédits

Le score T1 va de 0 à 1. Les durées et dépenses sont des moyennes par lac. Les deux dernières colonnes donnent la médiane des rapports à A calculés lac par lac. Les temps couvrent l’exécution entière jusqu’à l’arrêt, hors attente dans la file et notation.

| Mode | T1 | Minutes | Unités | Durée / A | Dépense / A |
|---|---:|---:|---:|---:|---:|
| A · Seul, premier arrêt valide | 0,522 | 14,1 | 55 475 | 1 | 1 |
| B · Même agent avec relectures | 0,561 | 113,4 | 419 318 | 7,07 | 6,83 |
| C · Quatre essais indépendants et sélection | 0,562 | 18,0 | 230 213 | 1,27 | 4,33 |
| D · Quatre agents, répartition, relecture croisée et vote | **0,573** | 28,4 | 389 414 | 2,03 | 6,73 |
| E · C puis synthèse par un cinquième agent | 0,569 | 23,8 | 253 103 | 1,87 | 4,86 |
| G · Coordinateur, répartition et assemblage | 0,537 | 17,4 | 141 318 | 1,31 | 2,70 |
| H · Relevé, contrat, construction, vérification et intégration | 0,536 | 26,9 | 149 298 | 1,91 | 2,69 |
| I · Agent seul avec le relevé de H | 0,524 | **12,0** | **50 624** | 0,86 | 0,92 |

A est le premier arrêt de B. C est le candidat retenu avant la synthèse E. Ces observations partagent donc une partie de leur trajet. F, une équipe de deux utilisant les règles de D, est traité séparément sur les lacs disponibles.

La dépense pondère les tokens pour Qwen4 selon les débits du banc. Elle additionne la sortie, l’entrée hors cache divisée par 45 et l’entrée en cache divisée par 400. Elle ne donne ni une facture ni la consommation électrique. Les plafonds diffèrent selon les méthodes, de 600 000 unités pour B et I à 1 200 000 pour D, F, G et H, et 1 500 000 pour E dont 4 × 300 000 pour C. La comparaison suivante tient compte des dépenses observées.

### Le résultat principal résiste-t-il à un lac atypique ?

![L’Architecte gagne sur quatre lacs et perd sur six. Les écarts vont de −0,115 à +0,152.](ecarts.svg)

| Écart sur les mêmes dix lacs | Moyenne | Intervalle à 95 % | Gains / pertes | p bilatéral |
|---|---:|---:|---:|---:|
| **H − A · Organisation complète** | **+0,013** | **−0,040 à +0,067** | **4 / 6** | **0,648** |
| H − I · Équipe en plus du relevé | +0,011 | −0,067 à +0,104 | 4 / 6 | 0,836 |
| H − G · Organisation détaillée face au coordinateur | −0,001 | −0,053 à +0,051 | 4 / 6 | 0,979 |
| H − B · Organisation face aux relectures | −0,025 | −0,082 à +0,036 | 3 / 7 | 0,455 |
| I − A · Relevé seul | +0,002 | −0,091 à +0,079 | 6 / 4 | 0,955 |
| B − A · Relectures | +0,038 | +0,017 à +0,063 | 9 / 1 | 0,006 |
| D − B · Répartition face aux relectures | +0,012 | −0,051 à +0,062 | 6 / 4 | 0,736 |
| D − C · Répartition face à la sélection | +0,010 | −0,043 à +0,063 | 5 / 5 | 0,727 |
| E − C · Ajout de la synthèse | +0,007 | −0,031 à +0,042 | 5 / 2 | 0,531 |

**La médiane H − A est de −0,013.** En retirant tour à tour un lac, le gain moyen varie de −0,002 à +0,027. Même le retrait le plus favorable laisse H sous le seuil. L’intervalle complet autorise encore un bénéfice réel supérieur à 0,050. Dix lacs ne suffisent donc pas à exclure un tel bénéfice.

Seule la première ligne répond à l’hypothèse fixée. Les autres écarts sont exploratoires, sans correction pour la multiplicité. Trois égalités de E et C au millième sont omises du décompte gains / pertes. Les écarts utilisent les notes par lac avant arrondi des moyennes, ce qui explique les différences au millième.

### Que reste-t-il à dépense comparable ?

Pour chaque lac et chaque concurrent, on reprend la dernière version de B disponible sous la dépense du concurrent. B ne sauvegarde qu’aux changements. Le coût de cette version est donc souvent inférieur au plafond visé. Ce calcul compare des versions disponibles à une limite de dépense, sans interpoler entre deux versions.

| Mode comparé à B | T1 du mode | T1 de B à ce stade | Écart | Coût atteint par B¹ | Durée du mode / durée de B¹ |
|---|---:|---:|---:|---:|---:|
| C · Indépendants | 0,562 | 0,546 | +0,016 | 92 % | 0,31 |
| D · Essaim | 0,573 | 0,547 | +0,025 | 87 % | 0,32 |
| E · Synthèse | 0,569 | 0,547 | +0,022 | 92 % | 0,39 |
| H · Architecte | 0,536 | 0,539 | −0,0035 | 87 % | 0,78 |

¹ Médiane des rapports par lac. Les quatre séries ont dix versions au format valide. L’intervalle d’écart recouvre zéro pour chacune. H bat B sur trois lacs à ce stade. D en gagne sept, tout en prenant environ le tiers du temps de B, mais il prend deux fois le temps de A. La référence choisie change donc l’interprétation du gain de vitesse.

**Deux pièges de mesure.** Sur `138368400`, le dernier brouillon de B sous le coût de G a un YAML illisible. Revenir au dernier format valide fait passer G − B de +0,039 à −0,005 en moyenne. Pour I, six lacs n’ont encore aucune version de B au coût visé et un septième n’a pas de version valide. Le calcul automatique remplace les absences par zéro lorsqu’il connaît des versions ultérieures. Son apparent avantage de +0,323 pour I ne permet pas de juger la qualité à dépense comparable.

## Où l’Architecte gagne et où il perd

T1 fait la moyenne de trois couches. **S** décrit les tables et leurs calculs, **M** la correspondance entre données et concepts, **O** les relations, hiérarchies et contraintes. Chaque couche donne le même poids à ses critères applicables. Les moyennes par critère ci-dessous ne s’additionnent donc pas directement.

| Critère | Lacs | A | B | D | H |
|---|---:|---:|---:|---:|---:|
| S · Lecture des données | 9 | 0,819 | 0,824 | 0,916 | 0,892 |
| S · Niveau de détail des lignes | 10 | 0,830 | 0,830 | 0,846 | 0,872 |
| S · Jointures et cardinalités | 10 | 0,698 | 0,673 | 0,718 | 0,767 |
| S · Sens des attributs | 8 | 0,692 | 0,703 | 0,660 | 0,518 |
| S · Mesures métier | 9 | 0,358 | 0,628 | 0,590 | 0,434 |
| M · Colonnes reliées au bon concept | 10 | 0,557 | 0,561 | 0,601 | 0,560 |
| M · Concepts | 10 | 0,644 | 0,639 | 0,726 | 0,638 |
| M · Correspondances conditionnelles | 4 | 0 | 0 | 0 | 0 |
| O · Relations entre concepts | 10 | 0,477 | 0,467 | 0,468 | 0,438 |
| O · Hiérarchies | 9 | 0,362 | 0,411 | 0,438 | 0,296 |
| O · Contraintes | 10 | 0,203 | 0,361 | 0,273 | 0,389 |

**Une jointure correcte ne suffit pas à reconnaître la relation métier.** H progresse sur les jointures de tables (+0,069), mais recule sur les relations entre concepts (−0,038). Les contraintes représentent à elles seules environ +0,021 de T1 quand on restitue leur poids dans chaque lac. Le reste des critères en absorbe une partie. Les écarts H − A par couche sont de +0,025 pour S, −0,009 pour M et +0,025 pour O.

**L’Architecte propose beaucoup de mesures.** Sur les neuf lacs où ce critère s’applique, le correcteur en évalue en moyenne 13 pour H, dont 4,33 reconnues, contre 5,89 pour B, dont 4,11 reconnues. H retrouve un peu plus de la référence, avec une précision moyenne de 35 % contre 68 % pour B. Une mesure supplémentaire peut être utile sans figurer dans la référence. Le score T1 pénalise cette divergence.

### Trois cas vérifiés dans les modèles et les sorties du correcteur

- **Ventes, `138368400` · +0,152.** H rattache correctement 48 colonnes sur les 72 attendues, contre 26 pour A. Il retrouve trois relations sur sept avec quatre propositions, contre deux sur sept avec sept propositions pour A. Le score de contraintes passe de 0,207 à 0,735. Ces progrès compensent une lecture moins fidèle des données.
- **Comptabilité, `244046227` · −0,115.** H et A livrent chacun 21 tables. Le score de jointure de H atteint 0,726 contre 0,579. Pourtant, le correcteur ne reconnaît aucune des 24 relations de H et en reconnaît 13 des 35 de A. Les colonnes correctement rattachées passent de 136 à 63 sur 241. Les contrôles techniques ont laissé passer ce désaccord de modélisation.
- **Ventes par province, `310701654` · −0,102.** H conserve 20 tables comme la référence. A en crée sept, dont une table commune de ventes provinciales. H gagne sur la lecture (1,000 contre 0,300) et perd sur les concepts (0,286 contre 0,615). Les deux constructeurs de H se sont partagé 18 et 2 fichiers. Compter les fichiers donne ici une mauvaise indication du parallélisme réellement disponible.

## Ce que les étapes intermédiaires révèlent

### Le travail d’intégration de H

Sur huit lacs, deux constructeurs ont reçu du travail. Sur les deux autres, ils étaient trois. Le vérificateur a formulé 27 demandes de correction sur dix lacs. Aucun point ne restait marqué comme non vérifié ou indécis en fin d’exécution.

| Phase de H | Minutes moyennes | Dépense moyenne |
|---|---:|---:|
| Relevé et contrat | 1,1 | 4 844 |
| Construction parallèle | 10,9 | 82 935 |
| Vérification | 5,4 | 22 432 |
| Corrections | 2,0 | 8 581 |
| Fusion et intégration finale | 7,4 | 30 506 |

Les dix premières fusions, prises **après** les corrections, passent le contrôle de format. Leur score moyen est de 0,529. Après intégration, il atteint 0,536, avec sept progressions et trois reculs. Les 7,4 dernières minutes apportent donc +0,007 en moyenne. La couche O passe de 0,347 à 0,368, les deux autres varient de moins de 0,001. Cette comparaison ne mesure pas l’apport du vérificateur, qui intervient avant la première fusion.

### L’essaim D a-t-il corrigé le défaut de la première nuit ?

Les dix équipes terminent par vote. Elles comptent 203 sources terminées, autant de relectures et dix tâches sur le modèle entier. Chacune déclare désormais entre 3 et 15 mesures métier. Le défaut d’omission systématique observé le 26 a disparu dans cet échantillon. Les lacs et les limites ont changé en même temps que le programme. On ne peut pas attribuer l’écart de score entre les nuits à cette seule correction.

D gagne huit fois face à A. Ses deux pertes valent −0,018 et −0,204. Cette dernière, sur le lac comptable, explique une grande partie de l’incertitude autour de sa moyenne de +0,050 (intervalle de −0,016 à +0,100). La comparaison qui isole mieux le partage, D contre C, reste à cinq victoires sur dix. D dépense en moyenne 159 201 unités de plus que C pour +0,010.

### Quatre brouillons, puis un choix ou une synthèse

Les [40 brouillons de C et les versions avant intégration de H](etapes.csv) ont été notés séparément. Le sélecteur privilégie le format, la cohérence avec les données, puis la couverture des fichiers et des colonnes. Il n’a pas accès à la référence.

| Choix sur les mêmes dix groupes de quatre | T1 moyen |
|---|---:|
| Moyenne des quatre, espérance d’un choix uniforme | 0,533 |
| C · Sélection automatique | 0,562 |
| E · Synthèse à partir du candidat choisi | 0,569 |
| Meilleur des quatre observé après notation | 0,593 |

Le sélecteur trouve le meilleur candidat trois fois sur dix. L’écart de +0,030 entre C et le meilleur choix rétrospectif indique la marge disponible dans ces quatre brouillons. Il serait impossible d’utiliser le score de référence pour décider en production.

La synthèse ajoute en moyenne 22 891 unités et 5,9 minutes à C. Elle dépasse le meilleur des quatre sur un seul lac. Son gain médian sur C vaut +0,001. Sur `110371958`, elle apporte +0,129. Sur `244046227`, elle retire 0,125 alors que la sélection avait retenu le meilleur brouillon. Une prochaine expérience pourrait conserver le candidat initial et demander une justification vérifiable des changements avant de l’écraser.

### F · Deux agents sur les cinq lacs où la paire a pu partir

Sur ces seuls lacs, F obtient 0,514, A 0,554 et D 0,637. La paire gagne trois fois face à A mais perd 0,307 sur `113826403`. D et F prennent environ 26 et 27 minutes respectivement. F demande moins de calcul (215 350 unités contre 343 016 pour D). Les cinq lacs correspondent au calendrier d’un seul pod. Leur résultat ne permet pas de choisir le nombre optimal d’agents.

## Bloc 2 · Ce qui change sur les lacs déjà étudiés

| Mode | T1 | Minutes | Unités |
|---|---:|---:|---:|
| A · Seul | 0,3160 | 21,5 | 74 209 |
| B · Relectures | 0,3189 | 143,1 | 502 935 |
| G · Coordinateur | 0,3450 | 26,2 | 197 494 |
| H · Architecte | 0,3765 | 38,0 | 208 649 |
| I · Informé | 0,3319 | 16,9 | 67 956 |

H gagne six fois face à A. L’écart moyen de +0,0605 est compatible avec une légère perte comme avec une forte hausse (intervalle de −0,010 à +0,143, p = 0,195). La médiane est de +0,038. H prend 1,97 fois le temps et 3,08 fois le calcul de A en médiane.

**Le signal à vérifier sur de nouveaux lacs est H contre I.** H gagne huit fois face à l’agent qui reçoit le même relevé, avec un écart de +0,045 (intervalle de +0,014 à +0,078, p = 0,021). Ce résultat exploratoire concerne des lacs déjà utilisés et une comparaison parmi plusieurs. Sur le bloc inédit, H ne gagne que quatre fois face à I. Il reste à déterminer sur quels types de données l’équipe ajoute de la valeur au relevé.

**Deux lacs expliquent l’essentiel du gain apparent.** En retirant seulement `277309008`, H − A descend à +0,030. Si l’on retire aussi `wildfire`, il reste +0,008 sur huit lacs. Ce calcul de sensibilité ne change pas la population de l’étude.

- **`277309008`** contribue à lui seul pour +0,0335 à la moyenne H − A. Le contrôle de lecture retrouve 41 tables sur 42 pour H comme pour I, contre 4 pour A. Le relevé seul atteint déjà 0,604, face à 0,365 pour A et 0,700 pour H. La relecture B tombe à 0,159. Sa couche S reste à 0,477, alors que M et O passent toutes deux à zéro. Un contrôle limité à l’exécution des tables ne détecterait pas cette régression.
- **`365351831`** illustre la sensibilité à la représentation de référence. Sur ces fichiers annuels de recettes, dépenses et infrastructures, le contrôle de lecture accepte 2 tables sur 30 pour A et B. Tous deux obtiennent 0,006. H monte à 0,130 avec dix tables acceptées. G atteint 0,246. L’écart ne permet pas de déduire qu’une réponse métier de H serait meilleure dans les mêmes proportions.
- **`wildfire`** donne +0,208 pour H face à A, mais G passe devant H (0,337 contre 0,297). Le relevé automatique de H laisse de côté deux fichiers GeoPackage et un script sur ce lac. Sur `biomedical`, 27 entrées, dont des feuilles Excel, restent hors relevé après la limite de 200 secondes. Sur les lacs inédits, toutes les entrées sont couvertes. Les agents gardent accès aux sources brutes.

**Les relectures sont sensibles à une forte régression.** Sur ce bloc, B améliore huit lacs, en laisse un inchangé et en dégrade un. Sa progression moyenne se limite à +0,003 (intervalle de −0,051 à +0,042). Le recul de 0,206 sur `277309008` absorbe presque tous les gains. Cela justifie de mesurer la perte maximale en plus du gain moyen lors du prochain essai.

## Décisions et prochaine expérience

1. **Conserver A par défaut.** H ne passe pas le critère annoncé et ne réduit jamais le temps de A sur le bloc principal. Le relevé seul I est plus rapide sur neuf lacs et moins coûteux sur huit, mais son écart va de −0,354 à +0,232. Le proposer comme aide reste à tester.
2. **Tester d’abord la révision ciblée.** Geler la première version valide et autoriser une seule relecture des mesures et des contraintes. Comparer à A et à B sur de nouveaux lacs. Rejeter une révision qui casse une lecture, une clé ou une relation déjà vérifiée. Mesurer aussi les régressions sémantiques malgré la validité technique.
3. **Réserver la comparaison multi-agent à un besoin défini.** Si l’enjeu est d’obtenir la qualité de B plus vite, comparer C et D à B sous un plafond commun et avec une marge de perte acceptable fixée avant le prochain test. Les intervalles actuels ne permettent pas d’affirmer une équivalence. Si l’enjeu est la qualité, reconfirmer D face à C avant d’investir dans la coordination.
4. **Vérifier l’usage réel.** Geler les méthodes avant de découvrir de nouveaux lacs, stratifier par formats et familles, répéter les tirages et garder le lac comme unité statistique. Ajouter des questions métier dont les réponses sont vérifiables. Une hausse de T1 accompagnée d’une baisse des bonnes réponses ne justifierait pas de changer le produit.

## Couverture et incidents

Les deux tâches ont ouvert à 17 h 01 le 27 décembre, heure de Paris. La dernière relecture s’est terminée à 7 h 06 le 28. Les agents pouvaient finir une exécution en cours après 7 h. Les cinq paires restantes n’ont donc pas démarré.

| Bloc | Exécutions prévues | Terminées | Observations avec A et C dérivés |
|---|---:|---:|---:|
| 1 · Inédits | 70 | 65 | 85 |
| 2 · Réutilisés | 40 | 40 | 50 |
| Total | 110 | 105 | 135 |

- **Trois tentatives écartées.** Après remplacement du premier pod, B sur `229334275` et `rel-avito`, et E sur `310701654`, ont repris de zéro. Les traces partielles comptent 413 373 tokens générés, exclus des scores et des coûts comparés. La cause du remplacement reste inconnue.
- **Charge.** Les 105 exécutions retenues totalisent 23 513 appels et 20 922 685 tokens générés. Le compteur du premier pod observe 21 346 070 tokens serveur. Après ajout des tentatives interrompues, l’écart résiduel est de 0,047 %. Les sondes ont vu au maximum 12 requêtes en cours et aucune en attente. L’échantillonnage ne garantit pas l’absence de concurrence à tout instant.
- **Validité.** Aucune interruption de passerelle ni réponse tronquée dans les résumés, aucune erreur finale de format ni contradiction bloquante. Le contrôle des données laisse néanmoins 75 vérifications indéterminées dans 29 exécutions, dont 21 vérifications dans le bloc 1. Les 778 alertes de commandes incluent des chemins relatifs, des noms de fichiers et des URL présentes dans les données. Le filtrage des traces n’a pas mis en évidence de lecture de la référence. Il ne prouve pas l’isolation complète des quatre essais de C, qui partagent un conteneur.

## Scores par lac

### Bloc 1 · Lacs inédits

| Lac | A | B | C | D | E | F | G | H | I | H − A |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `103904845` | 0,241 | 0,293 | 0,262 | 0,361 | 0,294 | — | 0,264 | 0,284 | 0,473 | +0,043 |
| `110371958` | 0,519 | 0,583 | 0,461 | 0,555 | 0,590 | — | 0,679 | 0,661 | 0,590 | +0,142 |
| `113826403` | 0,699 | 0,685 | 0,693 | 0,772 | 0,709 | 0,392 | 0,700 | 0,775 | 0,714 | +0,076 |
| `138368400` | 0,442 | 0,458 | 0,569 | 0,493 | 0,569 | 0,492 | 0,428 | 0,594 | 0,485 | +0,152 |
| `244046227` | 0,520 | 0,541 | 0,441 | 0,316 | 0,316 | — | 0,335 | 0,405 | 0,504 | −0,115 |
| `254957695` | 0,816 | 0,819 | 0,844 | 0,798 | 0,846 | — | 0,814 | 0,803 | 0,462 | −0,013 |
| `280113507` | 0,421 | 0,453 | 0,549 | 0,527 | 0,548 | 0,370 | 0,553 | 0,408 | 0,446 | −0,013 |
| `310701654` | 0,359 | 0,391 | 0,367 | 0,508 | 0,383 | — | 0,316 | 0,257 | 0,291 | −0,102 |
| `554151827` | 0,647 | 0,775 | 0,716 | 0,743 | 0,716 | 0,748 | 0,691 | 0,630 | 0,730 | −0,017 |
| `soccer_2016` | 0,560 | 0,608 | 0,723 | 0,652 | 0,723 | 0,570 | 0,587 | 0,539 | 0,550 | −0,021 |

Le tiret indique une exécution non réalisée. Les cinq paires disponibles proviennent toutes du second pod.

### Bloc 2 · Lacs réutilisés

| Lac | A | B | G | H | I | H − A |
|---|---:|---:|---:|---:|---:|---:|
| `159612708` | 0,344 | 0,367 | 0,274 | 0,321 | 0,294 | −0,023 |
| `170685166` | 0,441 | 0,548 | 0,402 | 0,342 | 0,213 | −0,099 |
| `229334275` | 0,353 | 0,393 | 0,539 | 0,404 | 0,401 | +0,051 |
| `277309008` | 0,365 | 0,159 | 0,218 | 0,700 | 0,604 | +0,335 |
| `296511271` | 0,439 | 0,442 | 0,472 | 0,504 | 0,471 | +0,065 |
| `365351831` | 0,006 | 0,006 | 0,246 | 0,130 | 0,097 | +0,124 |
| `biomedical` | 0,221 | 0,233 | 0,173 | 0,166 | 0,173 | −0,055 |
| `environment` | 0,182 | 0,207 | 0,130 | 0,207 | 0,231 | +0,025 |
| `rel-avito` | 0,720 | 0,724 | 0,659 | 0,694 | 0,667 | −0,026 |
| `wildfire` | 0,089 | 0,110 | 0,337 | 0,297 | 0,168 | +0,208 |

## Comment vérifier les résultats

**Origine.** Graine de répartition 1227. Nous avons utilisé le [correcteur T1 d’OntologyBench](https://github.com/HKUST-KnowComp/OntologyBench/tree/6988e1e03417bf6290d4aa7c195387dc3e5504b5/harness). Le serveur expose `Qwen/Qwen4-35B-A3B` avec poids FP8, raisonnement activé, température 1, contexte renouvelé à 250 000 tokens et limite de 40 000 par réponse. Le temps maximal par exécution est de cinq heures.

**Reconstitution.** Les empreintes SHA-256 sont vérifiées après copie. Les modèles finaux proviennent de `work/out`. A et C sont retrouvés par leur empreinte dans `versions`, respectivement depuis `relay.solo` et `synthesis.independent`. Le script de notation archivé teste par erreur `method`, variable de la boucle suivante, pour décider si le parent de A est une relecture. La copie locale de préparation teste `arm == "relay"`. Elle ne crée aucun A à partir de I. Les modèles d’origine et le code du banc restent inchangés.

**Notation.** Le correcteur T1 local utilise les références et les lacs d’OntologyBench, sans juge génératif. Quand le correcteur ne retrouve aucun fichier dans la description d’une table, nous complétons sa liste à partir des chemins présents dans la requête. Cette règle s’applique aux seules copies destinées au correcteur, de la même façon pour tous les modes. Les scores ne se comparent donc pas directement aux classements externes. Le programme d’analyse est exécuté une fois par bloc. Les intervalles du tableau principal utilisent son ordre de calcul et sa graine 1. Avec les valeurs avant arrondi du fichier de notation, H − A vaut +0,0133 et le test bilatéral donne 0,645. La décision est inchangée.

**Contrôle du correcteur.** Nous avons renoté les 20 observations A et B du 26 décembre. Trois écarts sur `biomedical` et `wildfire` ont révélé un problème de chargement des extensions DuckDB. Après activation de `excel` et `sqlite_scanner` et nouvelle notation des deux lacs, les 20 notes de contrôle concordent au millième avec les archives. Aucun des 135 résultats finaux du 27 ne présente d’erreur du contrôle de lecture. L’erreur de syntaxe du brouillon de B décrite plus haut est conservée dans la série brute.

**Données jointes.** Le [CSV](observations.csv) contient une ligne par observation, avec le bloc, le lac, le mode, la version, le coût, la durée, le score, les trois couches et les onze critères. Les colonnes `B_brut_*` reprennent la dernière sauvegarde de B à la dépense du mode. Les colonnes `B_valide_*` exigent en plus zéro erreur de format. Les cases vides signalent une mesure inapplicable ou indisponible. Un zéro est une note réelle. Les temps sont en secondes et le séparateur décimal du CSV est le point.

Depuis ce dossier, exécuter `python3 verifier.py` avec Python 3.10 ou plus récent, sans dépendance externe. Le script recalcule les écarts sur les scores publiés et contrôle les brouillons sélectionnés. Les fichiers sources et les traces brutes des agents ne sont pas inclus.

Pour recalculer la décision, filtrer le bloc 1, soustraire la note A à la note H pour chaque lac, puis faire la moyenne des dix écarts. Aucun résultat du 26, du pilote ou de l’essai sur `rel-f1` n’entre dans cette moyenne.
