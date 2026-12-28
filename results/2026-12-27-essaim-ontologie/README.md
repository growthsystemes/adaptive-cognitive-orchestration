# Construire une ontologie à plusieurs · Ce que l’Architecte apporte

**Essaims d’agents · Volet II · 27–28 décembre 2026 · Qwen4-35B-A3B**

Faut-il confier une ontologie à un seul agent, répartir les fichiers entre plusieurs agents ou faire construire plusieurs modèles complets et choisir le meilleur ? Nous comparons neuf méthodes sur vingt lacs de données. Le premier bloc de dix lacs inédits sert à trancher. Le second permet d’explorer les écarts sur des lacs déjà étudiés.

**Décision proposée · Conserver l’agent seul par défaut.** Sur les dix lacs inédits, l’Architecte obtient 0,536 contre 0,522 pour l’agent seul. Son gain moyen de **0,013** reste sous le seuil de 0,050. L’intervalle à 95 % va de −0,040 à +0,067. L’Architecte prend davantage de temps et de calcul sur chacun des dix lacs.

**Pour améliorer la qualité**, les relectures de l’agent seul sont la piste la plus régulière. Elles progressent sur neuf lacs. Une première relecture dégrade cinq lacs. Après trois passes, on observe déjà 54 % du gain final pour 25 % de la dépense supplémentaire. Ce seuil reste à tester sur de nouveaux lacs. **Pour réduire l’attente quand on accepte plusieurs agents**, quatre essais indépendants donnent en 18 minutes un score proche de celui des relectures en 113 minutes. Il reste à démontrer leur équivalence.

L’essaim de quatre agents qui se partagent les sources arrive en tête en moyenne. Son avantage sur quatre essais indépendants tient à **0,010**, avec cinq victoires et cinq défaites. Ces données ne justifient pas encore de généraliser cette coordination.

[Les neuf architectures](#les-neuf-architectures-en-détail) · [Analyse des traces](#ce-que-révèlent-les-traces) · [Chute du score expliquée](#comment-une-seule-correspondance-fait-tomber-deux-couches-à-zéro) · [Décisions](#décisions-et-prochaine-expérience) · [Scores par lac](#scores-par-lac)

[Données par lac et par mode](observations.csv) · [Brouillons et étapes](etapes.csv) · [Vérifier les calculs](verifier.py) · [Retour aux autres études](../../README.md)

**[Télécharger le comparateur interactif](https://github.com/growthsystemes/adaptive-cognitive-orchestration/raw/refs/heads/main/results/2026-12-27-essaim-ontologie/comparateur.html)** et ouvrir le fichier HTML dans un navigateur. Il fonctionne hors ligne. Les tableaux complets sont également disponibles en bas de cette page.

## Protocole de la nuit

Un lac est un ensemble de fichiers. À partir de ces seuls fichiers, chaque mode construit les tables, les concepts et les liens d’une ontologie. La tâche T1 d’OntologyBench mesure leur correspondance avec une référence cachée. Une personne peut préférer une autre représentation. Le banc ne teste ni les réponses à des questions métier, ni le coût de maintenance du modèle.

Lors de la première campagne, le 26 décembre, chaque agent s’occupait de ses propres sources. L’équipe a livré dix ontologies sans déclarer de mesure métier. Le 27, nous avons ajouté une étape de révision du modèle entier et testé une autre organisation, l’Architecte. Celui-ci fixe un contrat commun, confie les sujets à des constructeurs, fait vérifier leurs propositions puis charge un agent d’intégrer les liens et les mesures.

Le protocole a fixé le critère avant le lancement. **Une seule comparaison décide**, H contre A sur dix lacs inédits. Il faut à la fois un gain moyen d’au moins 0,050 sur 1 et une borne basse de l’intervalle à 95 % strictement positive. La vitesse est mesurée séparément.

- **Bloc 1, décision.** Neuf lacs BI-Bench et un FDABench, de 14 à 24 fichiers. Une exécution par méthode et par lac, avec le tirage numéroté 2. Le numéro identifie la graine, sans répétition sur ces lacs.
- **Bloc 2, exploration.** Les dix lacs de la nuit précédente, dont six BI-Bench, trois KramaBench et un RelBench. On garde ses résultats à part. La famille, les formats, le volume, les limites d’exécution et la familiarité des lacs empêchent d’attribuer les différences à leur seule taille.
- **Calcul.** Chaque lac pèse autant. Les écarts comparent les deux méthodes sur le même lac. L’intervalle à 95 % provient de 10 000 rééchantillonnages des lacs avec remise. Le test bilatéral inverse les signes des dix écarts selon les 1 024 combinaisons possibles. Ces calculs décrivent la variabilité entre lacs. Ils ne mesurent pas la variabilité d’un second tirage sur le même lac.

## Les neuf architectures en détail

Chaque méthode doit livrer trois fichiers YAML cohérents entre eux. Le **modèle sémantique** décrit les tables, leur grain (ce que représente une ligne), les jointures et les mesures. L’**ontologie** définit les concepts, les relations, les hiérarchies et les contraintes. Le **fichier de correspondance** rattache les colonnes aux concepts. Changer ce troisième fichier peut modifier la façon dont le correcteur évalue les deux autres.

Les neuf lettres désignent neuf points de comparaison. Deux se trouvent au milieu d’une autre exécution. Pour les lire, on peut suivre les chemins de décision.

| Organisation | Qui voit quoi pendant le travail ? | Qui choisit la version livrée ? |
|---|---|---|
| A → B | Un agent voit toutes les sources. Les relecteurs successifs héritent de ses fichiers. | Le premier arrêt donne A. La dernière version admissible donne B. |
| C → E | Quatre agents travaillent séparément sur le lac entier. Un cinquième voit ensuite leurs solutions. | Le sélecteur automatique donne C. Le cinquième agent révise ce choix pour E. |
| D et F | Quatre ou deux agents partagent les tâches et les messages. Chacun possède ses propres fichiers. | Les agents actifs doivent voter pour la même fusion. |
| G | Le coordinateur répartit les sources. Chaque constructeur traite son lot. | Le coordinateur reprend la main après la fusion. |
| H | Un architecte fixe les règles communes. Un vérificateur examine les propositions avant la fusion. | Un intégrateur statue sur les points transversaux. |
| I | Un agent reçoit les sources et le même relevé automatique que H. | Il s’arrête comme A. |

### A · Une première version produite seul

L’agent explore les fichiers par commandes, teste ses hypothèses sur les données et écrit les trois livrables. Il peut laisser des notes pour reprendre après renouvellement du contexte. Au moment où il déclare avoir fini, le programme vérifie la structure et rejoue les contrôles de données disponibles. En cas d’erreur, il lui renvoie les problèmes, dans la limite de cinq tentatives de clôture. La référence T1 reste cachée.

Sur les dix lacs inédits, **une seule session suffit à chaque fois**. Les 340 appels au modèle ont déclenché 390 commandes. La première sauvegarde qui passe les contrôles de format arrive tard, après 93 % du temps et 97 % de la dépense de A en médiane. Sur cinq lacs, le contenu change encore avant l’arrêt. Couper au premier fichier valide économiserait donc peu de calcul au point médian et changerait parfois le résultat évalué.

### B · Des relectures successives du même modèle

B poursuit A. Chaque nouvelle passe repart dans un contexte neuf, avec les fichiers déjà produits. Le relecteur doit documenter son examen source par source, corriger les trois livrables si besoin et repasser les contrôles. Une passe incomplète peut demander plusieurs sessions. La présence d’une entrée pour chaque source atteste la couverture du compte rendu. Elle ne mesure pas la profondeur de l’examen.

Le compteur de stabilité revient à zéro après une modification. **Deux passes complètes consécutives sans changement** suffisent pour arrêter. Sur le bloc 1, sept exécutions atteignent cette condition et trois épuisent le budget. On peut donc observer directement ce qu’aurait donné un arrêt après une, deux ou trois passes, sans relancer le modèle.

### C · Quatre solutions complètes et un sélecteur

Quatre agents disposent chacun de 300 000 unités et travaillent en parallèle sur les mêmes données. Ils ne se distribuent aucune sous-tâche. Le programme attend les quatre solutions et les classe dans cet ordre, en passant au critère suivant uniquement en cas d’égalité.

1. Préférer un format valide.
2. Minimiser les contradictions détectées avec les données.
3. Maximiser le nombre de fichiers cités dans le modèle sémantique.
4. Maximiser le nombre d’occurrences littérales de `expression:` dans ce modèle.
5. Conserver le premier numéro d’essai en cas d’égalité complète.

Le quatrième critère sert d’approximation de la couverture des colonnes. Plusieurs expressions peuvent répéter une information ou décrire une correspondance erronée. La sélection récompense alors une propriété du texte produit.

### D · Quatre agents et un tableau de tâches partagé

Chaque agent consulte le tableau, réserve au plus deux tâches à la fois, travaille dans son répertoire et soumet les preuves demandées. Une réservation peut expirer après dix minutes d’inactivité. Aucune n’a expiré dans les dix équipes. Les messages permettent de signaler une clé, un conflit de nom ou une jointure à examiner.

Un autre agent doit relire chaque source. Une tâche de liaison devient accessible une fois les deux sources traitées. Après les relectures, un membre prend en charge le modèle entier, notamment les mesures qui traversent plusieurs fichiers. La fusion rapproche les éléments par nom. **Un vote porte sur une version précise** et une modification invalide le consensus antérieur. Les quatre agents ont voté pour la version finale sur chacun des dix lacs. Les 203 relectures ont bien été réalisées par un agent différent de celui qui avait traité la source.

### E · Un cinquième agent arbitre les désaccords

Le cinquième agent reçoit les quatre brouillons, leurs notes disponibles et une copie de C comme point de départ. Sa consigne lui demande de confronter les divergences aux données, puis de documenter les arbitrages. Une proposition isolée peut être conservée si elle se vérifie. Il peut réécrire les trois fichiers dans le budget restant sur les 1 500 000 unités communes.

Les traces isolent **267 appels supplémentaires** après les quatre essais. Dans les dix cas, au moins un livrable change. Sur trois lacs, le score affiché reste pourtant celui du candidat de départ. Il faut donc distinguer la reprise d’une solution, la modification de ses fichiers et l’amélioration mesurable de son contenu.

### F · Le même tableau à deux agents

F garde les règles de réservation, de preuve, de relecture croisée, de fusion et de vote de D, ainsi que son plafond collectif. À deux, chaque source n’a qu’un seul relecteur possible. Une fois le travail distribué, il reste moins de latitude pour réaffecter la vérification à un agent libre.

Sur les cinq lacs communs, la paire envoie 85 messages contre 190 à quatre. Elle effectue 1 114 appels contre 1 949, pour **26,7 minutes contre 26,4** en moyenne. La baisse de calcul est nette. Le délai de livraison reste proche sur ce sous-ensemble.

### G · Un coordinateur distribue puis rassemble

Le coordinateur propose un plan, les noms communs et les jonctions entre lots. Le programme affecte les sources oubliées aux lots les moins chargés en nombre de sources. Les constructeurs travaillent simultanément dans des répertoires séparés. Le côté qui porte la référence prend en charge la jointure vers l’autre lot.

À la fin du dernier lot, le programme fusionne les fragments par nom et relève les conflits. Le coordinateur reprend le plan et les fichiers dans un nouveau contexte pour corriger le résultat global. Neuf lacs mobilisent quatre constructeurs et un lac en mobilise trois. Le coordinateur doit donc rapprocher **39 contributions** sur dix lacs.

### H · Un contrat commun, une vérification puis une intégration

H commence par un relevé automatique. L’architecte définit ensuite les entités attendues, le grain, les clés, les unités et les mesures. Il regroupe les sources par sujet. Les constructeurs produisent leurs fragments et peuvent écrire des demandes concernant les autres lots. Sur 22 lots, 16 contiennent un fichier de demandes non vide.

Un vérificateur distinct examine les propositions avant fusion. Les 27 points remontés donnent lieu à **14 reprises de lots**, plusieurs corrections pouvant revenir au même constructeur. Après ces reprises, le programme fusionne les fragments. L’intégrateur doit traiter les liens probables et les mesures, en les déclarant ou en justifiant leur rejet. Les contrôles peuvent repérer une réponse manquante. Ils ne garantissent pas qu’un rejet soit justifié sur le fond.

### I · Un agent seul avec le relevé de H

Le relevé décrit les colonnes, leurs valeurs distinctes et leurs valeurs absentes. Il recherche des clés simples ou composites et propose des liens à partir du recouvrement des valeurs et des noms. Le seuil d’inclusion de 90 % laisse passer des rapprochements à vérifier. Le temps de préparation, 5,6 secondes en moyenne sur le bloc 1, entre dans la durée de I et de H.

Les relevés de H et de I sont **identiques octet par octet pour chacun des vingt lacs**. Dans les vingt exécutions I, au moins une commande mentionne le fichier. Cela prouve sa disponibilité et sa consultation apparente, sans dire quelles suggestions ont été suivies. Sur le bloc 1, I passe de 340 à 298 appels par rapport à A. Les tirages dépendent aussi de l’identité de l’exécution et de l’agent. L’écart A–I inclut cette variabilité.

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

Les [40 brouillons de C et les versions avant intégration de H](etapes.csv) ont été notés séparément. Le sélecteur privilégie le format, la cohérence avec les données, puis le nombre de fichiers cités et enfin le nombre de mentions `expression:`. Il n’a pas accès à la référence.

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

## Ce que révèlent les traces

Nous avons rapproché **145 journaux** des versions sauvegardées et des sorties du correcteur. Les 105 journaux principaux et les 40 journaux des essais indépendants contiennent 823 sessions, 23 513 appels au modèle et 28 598 utilisations d’outils. Un appel peut déclencher plusieurs outils. Les totaux excluent les tentatives interrompues et comptent une seule fois A dans B et C dans E.

Les résultats qui suivent concernent le **bloc 1**. Ce sont des analyses rétrospectives. Les 131 relectures proviennent de dix trajectoires et les 40 essais de dix groupes. L’unité de comparaison reste le lac.

### À quelle relecture le gain apparaît-il ?

Nous avons repéré chaque fin de relecture complète, retrouvé la dernière version correspondante et réutilisé son score lorsqu’il existait déjà. **69 versions supplémentaires** ont été notées avec le correcteur local, en incluant le diagnostic du lac `277309008` du bloc 2. Aucune nouvelle génération n’a été nécessaire. Les seules versions de fin de passe sont retenues pour les arrêts simulés. La ligne B reprend le résultat effectivement livré, y compris si le budget a coupé la passe suivante.

| Arrêt simulé ou observé | T1 moyen | Mieux / égal / moins bien que A | Minutes cumulées | Unités cumulées |
|---|---:|---:|---:|---:|
| A | 0,5224 | 0 / 10 / 0 | 14,1 | 55 475 |
| Après 1 passe | 0,5280 | 4 / 1 / 5 | 22,7 | 87 050 |
| Après 2 | 0,5333 | 7 / 0 / 3 | 30,8 | 115 836 |
| **Après 3** | **0,5430** | **9 / 0 / 1** | **39,2** | **147 013** |
| Après 4 | 0,5437 | 9 / 0 / 1 | 46,7 | 173 185 |
| Après 5 | 0,5462 | 9 / 0 / 1 | 54,4 | 201 122 |
| Première passe sans modification | 0,5467 | 9 / 0 / 1 | 76,4 | 282 850 |
| B livré | 0,5606 | 9 / 0 / 1 | 113,4 | 419 318 |

**Une seule passe dégrade cinq lacs.** À trois passes, neuf lacs dépassent A. L’écart moyen de +0,0206 représente 54 % du gain final de B sur A, pour 25 % de la dépense supplémentaire. Ces proportions portent sur les différences de moyennes après soustraction de A. Ce point d’arrêt mérite un test indépendant. Le choix de trois passes a bénéficié de la connaissance des scores.

Sur les 131 transitions entre fins de passe, première passe comprise, **26 améliorent T1, 13 le dégradent et 92 le laissent identique au millième**. Parmi ces 92, 30 n’ont aucune modification signalée et 62 ont modifié les livrables. Ces 92 passes mobilisent environ 2,39 millions d’unités, soit 66 % de la dépense supplémentaire totale de B. Une étape sans effet immédiat peut préparer une correction ultérieure. Le score arrondi masque aussi de petits écarts.

**Pourquoi une passe stable ne suffit pas toujours.** Sur `554151827`, le score reste à 0,667 de la troisième à la seizième relecture. La quatrième ne change déjà rien aux fichiers. À la dix-septième, l’ajout d’un concept racine `Event` et de liens d’héritage porte T1 à 0,766. À la dix-huitième, deux contraintes de non-négativité accompagnent le passage à 0,775. Le modèle final retrouve les quatre liens hiérarchiques attendus sur cinq proposés. La quinzième passe n’en proposait aucun. Ce lac explique à lui seul 0,0108 des 0,0139 de gain moyen entre la première passe sans modification et B.

Une piste consiste à **contrôler ce qui reste à examiner** avant d’arrêter. Si aucune hiérarchie n’est proposée, demander explicitement si plusieurs concepts ont un parent commun et sur quelles données s’appuie cette hypothèse. Il faudra aussi mesurer les hiérarchies inventées par cette consigne.

### Que vaut le quatrième brouillon ?

Sur les dix groupes, **les quatre candidats sont à égalité sur les trois premiers critères**. Toute la décision repose donc sur le nombre de mentions `expression:` et, pour `113826403`, `244046227` et `280113507`, sur le numéro d’essai entre les candidats de tête. Sur `244046227`, les essais 1, 2 et 3 affichent chacun 442 mentions, avec des scores de 0,441, 0,346 et 0,326. Le premier numéro donne ici le meilleur résultat par hasard.

Nous avons rejoué le sélecteur en restreignant ses choix aux premiers candidats terminés. Les temps proviennent du signal de fin propre à chaque essai. Les horloges démarrent lors de l’initialisation de chaque répertoire. Les écarts de temps restent donc approximatifs.

| Solutions disponibles au moment du choix | T1 moyen | Ce que change l’attente |
|---|---:|---|
| Première solution terminée | 0,5130 | Aucun choix à effectuer |
| Trois premières, même sélecteur | 0,5270 | Une solution reste en cours |
| Quatre solutions, mode C | 0,5625 | La dernière est retenue sur quatre lacs |

L’écart entre les deux dernières arrivées vaut **79 secondes en médiane et 175 en moyenne**. Sur `244046227`, l’attente atteint 17,7 minutes pour un candidat écarté. Sur `soccer_2016`, 103 secondes supplémentaires font passer le choix de 0,428 à 0,723. Ce seul lac explique **83 %** du gain moyen de la quatrième arrivée. Sans lui, l’écart tombe de +0,0355 à +0,0067. Sur `113826403`, attendre la dernière solution fait même perdre 0,028.

Ce calcul conserve les quatre exécutions déjà lancées. Il ne chiffre ni les économies d’une annulation, ni le temps qu’auraient mis trois agents lancés seuls. Pour améliorer C, une prochaine expérience pourrait comparer le comptage des expressions à la couverture des **couples fichier–colonne distincts et vérifiés**.

### Une synthèse peut améliorer les tables et dégrader les liens

Sur `244046227`, E passe de 0,441 à 0,316. Le taux de lecture monte pourtant de 0,727 à 0,773 et le nombre de mesures reconnues passe de deux à trois. En parallèle, les correspondances de colonnes correctes tombent de **134 à 84 sur 241**, et les relations reconnues de **13 à 5 sur 25**. Une règle de validation centrée sur la lecture aurait accepté cette régression.

Sur `110371958`, la synthèse fait l’inverse sur les relations. Elle en retrouve six sur douze, contre deux pour C, et le score monte de 0,461 à 0,590. Le contrôle à essayer avant de remplacer C est une comparaison des liens supprimés et ajoutés, avec des requêtes qui vérifient les clés, la cardinalité et les lignes sans correspondance. Les nombres de bonnes relations ci-dessus exigent la référence cachée et servent uniquement au diagnostic.

### Où passe le temps quand les agents travaillent ensemble ?

Pour chaque appel, nous reconstruisons son intervalle en soustrayant sa durée à son horodatage de fin. Nous mesurons ensuite la part de la durée totale du lac où **au moins deux appels au modèle sont en cours simultanément**. Le tableau donne la médiane de ces parts et les nombres cumulés sur les lacs. Les commandes locales et les requêtes des autres exécutions ne comptent pas dans le chevauchement.

| Mode | Lacs | Appels au modèle | Utilisations d’outils | Temps avec au moins deux appels |
|---|---:|---:|---:|---:|
| A | 10 | 340 | 390 | 0 % |
| B, A compris | 10 | 4 604 | 5 575 | 0 % |
| C | 10 | 1 447 | 1 665 | 82,6 % |
| D | 10 | 4 091 | 5 271 | 87,8 % |
| E, C compris | 10 | 1 714 | 1 996 | 60,7 % |
| F | 5 | 1 114 | 1 514 | 62,6 % |
| G | 10 | 1 332 | 1 592 | 42,2 % |
| H | 10 | 1 522 | 1 841 | 23,4 % |
| I | 10 | 298 | 331 | 0 % |

D fait souvent travailler plusieurs agents simultanément. Il effectue aussi **2,83 fois autant d’appels que C** et prend 28,4 minutes en moyenne contre 18,0. Le chevauchement décrit la concurrence des requêtes. Il ne mesure ni l’occupation du GPU ni la part de calcul qui améliore les livrables.

### D et F · Le coût du tableau partagé

**Réserver une tâche.** Chez D, 211 des 781 tentatives de réservation échouent (27 %). La tâche est déjà prise dans 100 cas et terminée dans 65. Les 46 autres refus tiennent aux prérequis ou à la limite des deux tâches. Ainsi, 78 % des refus concernent un travail qui n’est plus disponible. Une attribution en une seule opération de la prochaine tâche éligible éviterait à l’agent de choisir à partir d’une liste qui peut changer entre deux appels.

**Lire l’état du travail.** Les 348 consultations du tableau produisent 11,77 millions de caractères, soit 64 % du texte renvoyé par tous les outils de D. Sur 4 091 appels au modèle, 1 283 demandent uniquement des opérations du tableau, pour environ 921 660 unités, soit **23,7 % de la dépense de D**. Cela inclut la coordination utile, notamment les validations. Les appels mixtes sont exclus. La longueur des réponses en caractères ne se convertit pas directement en coût, surtout avec le cache.

**Finir ensemble.** En médiane, il reste 31,5 % du temps d’exécution lorsque l’un des agents réserve la révision globale. Les autres terminent encore 831 appels, y compris ceux déjà lancés, pour 17,8 % de la dépense totale de D. Cette part recoupe les appels au tableau. Les deux pourcentages ne s’additionnent pas. Sur 70 tentatives de vote, 16 arrivent avant la fin des tâches et cinq portent sur une version dépassée. Il s’écoule encore 125 secondes en médiane entre le premier vote enregistré et la fin. Pendant cet intervalle, les agents peuvent encore vérifier ou modifier le modèle.

**Passer à deux.** Sur les cinq mêmes lacs, F essuie 49 refus sur 298 réservations, contre 100 sur 357 pour D. En revanche, la clôture d’une tâche est refusée 19 fois pour F et quatre fois pour D. **Un seul lac, `113826403`, concentre 16 des 19 refus de F**, dont huit contrôles de lecture manquants et six problèmes de réservation. Les tables finales passent toutes le contrôle de lecture. F retrouve pourtant seulement 35 correspondances de colonnes sur 96 et aucune relation sur 14, contre 83 et sept pour D. Ces incidents constituent un signal à surveiller. Ce cas isolé ne démontre pas qu’ils ont causé la perte de score.

### G et H · Le contrat réduit-il les conflits de fusion ?

| Mesure sur les dix lacs | G · Coordinateur | H · Architecte |
|---|---:|---:|
| Lots construits | 39 | 22 |
| Conflits relevés à la fusion | 78 | 15 |
| Lacs touchés | 10 | 4 |
| Durée moyenne de préparation | 124 s | 68 s |
| Durée moyenne de construction | 546 s | 654 s |
| Écart moyen entre les deux dernières fins de lot | 81 s | 232 s |
| Part médiane de la construction avec un seul lot restant | 11,3 % | 35,5 % |
| Temps moyen après la construction | 373 s | 890 s |

**H arrive à la fusion avec moins de désaccords.** Il a aussi moins de lots à réunir et ses constructeurs ont déjà pu corriger leurs fragments. Le rapport brut de 78 à 15 mélange ces trois effets. Un test du contrat seul devrait garder la même répartition et le même vérificateur, puis compter les conflits avant et après correction.

**Le délai vient surtout de ce qui suit les lots.** H économise 55 secondes de préparation, prend 108 secondes de plus en construction, puis 517 secondes de plus après celle-ci. Cette dernière phase explique donc environ 91 % des 570 secondes d’écart moyen avec G. Elle inclut la vérification, les reprises et l’intégration. Équilibrer les lots ne suffirait pas à combler cet écart.

Sur `310701654`, les deux constructeurs reçoivent 18 et 2 fichiers. Pendant **405 des 820 secondes** de construction, un seul lot reste en cours. L’expérience suivante pourrait estimer le poids des lots à partir des volumes, des formats et du nombre de liens entre sources, puis comparer le temps du dernier lot à qualité égale.

### I et H · Un relevé identique peut mener à deux modèles opposés

Sur `254957695`, A, I et H obtiennent tous 1,000 au contrôle de lecture. A retrouve **23 relations sur 27 proposées**, I seulement **3 sur 30**, H **22 sur 27**, pour 26 attendues. Les scores T1 sont respectivement de 0,816, 0,462 et 0,803. Le résultat de I illustre le risque de contrôler uniquement la quantité de liens déclarés ou la lisibilité des tables.

Le relevé reçu par I et H étant identique, la divergence apparaît dans la suite du travail. Pour identifier l’étape utile, il faudrait suivre chaque lien proposé depuis le relevé jusqu’à sa déclaration ou son rejet, avec un motif vérifiable. Les traces actuelles ne permettent pas d’attribuer les 19 relations supplémentaires reconnues chez H à la seule intervention du vérificateur.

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

### Comment une seule correspondance fait tomber deux couches à zéro

Sur `277309008`, nous avons suivi la régression de B jusqu’à la sauvegarde qui fait disparaître le dernier concept apparié. Le premier arrêt vaut 0,365. Les relectures 1 à 7 donnent 0,350. La huitième descend à 0,159 et les six suivantes ne récupèrent rien. La couche S reste à 0,477 entre les relectures 7 et 8. M passe de 0,241 à zéro et O de 0,333 à zéro.

Le [correcteur de concepts](https://github.com/HKUST-KnowComp/OntologyBench/blob/6988e1e03417bf6290d4aa7c195387dc3e5504b5/harness/eob_t1/score/core.py#L534-L565) rapproche les concepts à partir des colonnes auxquelles ils sont rattachés. Pour être admissible, une paire doit partager au moins la moitié des colonnes distinctes des deux ensembles réunis. C’est le seuil de Jaccard de 0,5.

Pendant la huitième passe, entre les sauvegardes 018 et 019, la correspondance de `Purchase` s’étend via `Wallet`, notamment avec `coin_purchases.totalWorth`. Le correcteur retrouve toujours les **mêmes 148 colonnes communes** avec `BuyEvent`. Ce qui change, c’est le dénominateur.

| Fichier de correspondance | Colonnes de Purchase | Communes avec BuyEvent | Union | Jaccard | Paire retenue |
|---|---:|---:|---:|---:|---|
| 018 | 148 | 148 | 280 | 0,529 | Oui |
| 019 | 185 | 148 | 317 | 0,467 | Non |

**Test par échange de fichiers.** Sur des copies locales, nous avons gardé le modèle sémantique et l’ontologie de 018 puis de 019, et testé chacun de ces deux ensembles avec les deux fichiers de correspondance. Dans les deux sens, le fichier 018 rétablit l’unique paire et le fichier 019 la supprime. Ce test isole l’effet du fichier sur l’appariement. Il ne valide ni le sens métier du lien vers le portefeuille ni le score complet des deux versions hybrides.

Une extension des correspondances peut ainsi faire perdre un concept déjà reconnu, même si toutes ses colonnes communes sont conservées. En production, la référence reste inaccessible. Un contrôle possible consiste à signaler toute extension importante du périmètre d’un concept et à vérifier si les nouvelles colonnes décrivent cette entité ou une entité voisine. Pour l’évaluation, il serait utile de conserver aussi le recouvrement continu, afin de distinguer le franchissement d’un seuil d’une disparition des données.

## Décisions et prochaine expérience

1. **Conserver A par défaut.** H ne passe pas le critère annoncé et ne réduit jamais le temps de A sur le bloc principal. Le relevé seul I est plus rapide sur neuf lacs et moins coûteux sur huit, mais son écart va de −0,354 à +0,232. Le proposer comme aide reste à tester.
2. **Tester d’abord la révision ciblée.** Conserver A comme point de retour. Comparer une passe ciblée sur les mesures et les contraintes à trois passes complètes, à A et à B sur de nouveaux lacs. Fixer ces arrêts avant les essais. Rejeter une révision qui casse une lecture, une clé ou une relation déjà vérifiée. Mesurer aussi les régressions sémantiques malgré la validité technique.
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

**Données des traces.** Trois tableaux permettent de refaire les comparaisons intermédiaires.

- [Relectures](relectures.csv) suit les dix lacs inédits et le cas diagnostiqué du bloc 2. L’étape 0 est A, les étapes numérotées sont les fins de passe et `fin` est B. L’indice désigne la sauvegarde, la version son empreinte abrégée. S, M et O détaillent les couches de T1. La dépense intermédiaire additionne les coûts arrondis par appel. Elle peut différer légèrement du total arrondi en fin d’exécution.
- [Candidats](candidats.csv) donne les quatre critères du sélecteur, l’ordre des essais, leurs temps de fin et leurs notes. La colonne `retenu` vaut 1 pour le choix réel de C.
- [Activité par lac et par mode](traces.csv) contient des compteurs et des durées en secondes. Les colonnes `team_*` dénombrent les opérations du tableau partagé. Les tailles sont en caractères. Les instants de réservation et de premier vote sont relatifs au départ. Les champs propres aux constructeurs décrivent la première construction, avant les reprises. Pour retrouver les totaux de la campagne, exclure les lignes A et C.

Depuis ce dossier, exécuter `python3 verifier.py` avec Python 3.10 ou plus récent, sans dépendance externe. Le script recalcule les écarts sur les scores publiés et contrôle les brouillons sélectionnés, les arrêts simulés et les compteurs d’activité. Les fichiers sources et les traces brutes des agents ne sont pas inclus.

Pour recalculer la décision, filtrer le bloc 1, soustraire la note A à la note H pour chaque lac, puis faire la moyenne des dix écarts. Aucun résultat du 26, du pilote ou de l’essai sur `rel-f1` n’entre dans cette moyenne.
