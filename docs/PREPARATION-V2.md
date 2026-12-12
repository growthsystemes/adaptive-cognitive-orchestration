# Préparation de la campagne v2 · traces, réglages et contrôle de l’endpoint

État au 10 décembre 2026, avant la campagne Q1. **Les résultats de Q1 sont publiés depuis le 11 décembre : [résultats et analyse](../results/2026-12-10-q1-workbench/README.md).** **Ceux de Q2a depuis le 12 décembre : [résultats et analyse](../results/2026-12-11-q2a-workbench/README.md).** Ce document prépare la campagne suivante de l’étude : séparer un gain de raisonnement d’un gain de robustesse sur WorkBench, puis comparer contexte métier et calcul supplémentaire. Il décrit ce que les traces de décembre contiennent réellement, ce que la version 2 du schéma ajoute, les nouveaux réglages du harnais et le contrôle à faire sur le serveur avant de lancer.

[Retour à l’étude](../README.md) · [Comportement du modèle](COMPORTEMENT-DU-MODELE.md) · [Analyse des traces](ANALYSE-DES-TRACES.md)

## 1. Ce que contiennent les traces de décembre

Audit des **951 essais WorkBench** du run du 8 décembre au soir, soit **12 300 appels** au modèle, lus sur le volume de la campagne.

| Information | Présente ? | Constat |
| --- | --- | --- |
| Texte de la réponse, tokens d’entrée et de sortie, raison d’arrêt, durée | Oui, 12 300 / 12 300 | Base de toute l’analyse publiée |
| Texte du raisonnement | **Non** | Aucune balise `<think>` dans les réponses : le serveur sépare le raisonnement, mais le harnais ne lisait que `message.content` et le jetait |
| Tokens d’entrée servis par le cache | **Vide sur 12 300 / 12 300** | Le champ était lu, mais le serveur ne le renvoie pas. D’où « part servie depuis le cache inconnue » |
| Horodatage de l’appel | Non | Impossible de relier un appel à la charge du serveur |
| Empreinte de l’invite | Non | Impossible de joindre deux appels à entrée identique sans reconstruire l’invite |
| Graine effective de l’appel | Partielle | Déductible de `offset` et de la graine de l’essai |
| Rang du tour WorkBench | Partiel | Présent sur les 10 373 appels de Vote et Swarm, absent des 1 927 appels de l’agent seul |
| Logprobs | Non | Aucun signal de confiance autre que la longueur |
| Charge du serveur | Non | Les latences mélangent la tâche et les autres clients du serveur partagé |

## 2. Schéma `aco-trace/2`

L’en-tête du run porte `trace_schema: "aco-trace/2"`. Chaque appel enregistré dans `steps[]` ajoute :

| Champ | Source | Usage prévu |
| --- | --- | --- |
| `reasoning` | `message.reasoning` (ou `message.reasoning_content` selon la version de vLLM) | Où le raisonnement tourne en rond (créneaux libres), ce que la relecture change, abstentions |
| `reasoning_tokens` | `usage.completion_tokens_details.reasoning_tokens` si le serveur le fournit | Part exacte du raisonnement ; sinon estimée par les caractères |
| `started_at` | horloge du client, secondes UTC | Jointure avec les métriques du serveur, effet de la charge |
| `prompt_sha256`, `prompt_chars` | messages envoyés | Appels à entrée identique : variance d’échantillonnage, coût réel avec cache |
| `request_seed` | graine envoyée | Traçabilité des rééchantillonnages |
| `response_id`, `system_fingerprint` | réponse du serveur | Identifier un changement de serveur ou de version en cours de campagne |
| `logprobs` (option `--logprobs K`) | `choices[0].logprobs` | Deux résumés, raisonnement et réponse, coupés au marqueur `</think>` : nombre de tokens, somme, moyenne, minimum, tokens sous 50 % de probabilité, marge moyenne entre les deux premiers choix. Plus le détail des 48 derniers tokens de la réponse, là où s’écrivent `FINAL` et `CALL` |
| `workbench_turn`, `attempt` | harnais | Rang du tour pour tous les bras ; rang du tirage après une troncature |
| `discarded_truncation` | harnais | Tirage tronqué écarté au profit d’un nouveau tirage |

Les logprobs sont résumés et non stockés en entier : avec cinq alternatives par token, la liste complète pèserait plusieurs gigaoctets sur 100 000 appels.

## 3. Nouveaux réglages du harnais

Les valeurs par défaut reproduisent exactement la campagne de décembre.

| Option | Défaut | Effet |
| --- | --- | --- |
| `--workbench-turn-tokens N` | 1024 | Plafond de génération par tour d’agent, raisonnement compris, pour l’agent seul et pour chaque candidat |
| `--workbench-truncation-recovery reformat\|resample` | `reformat` | Après une réponse tronquée et inexploitable : demander de la reformater (décembre) ou retirer le même tour avec une autre graine |
| `--workbench-max-resamples N` | 2 | Nombre de nouveaux tirages par tour avant de revenir à la reformulation |
| `--logprobs K` | 0 | Demande et résume les logprobs avec K alternatives |

Le rééchantillonnage ne s’applique qu’aux réponses **tronquées** (`finish = length`) et inexploitables. Une réponse complète mais mal formée suit toujours la reformulation. Un tirage écarté consomme le budget de l’essai mais pas un tour d’agent. Il concerne l’agent seul, Loop et Verifier ; les ensembles gardent leur logique par tour.

Tests : [`test_trace_v2.py`](../benchmarks/qwen_swarm/test_trace_v2.py) vérifie les champs contre une réponse au format vLLM, le résumé des logprobs, le rééchantillonnage, son plafond et la reproduction du comportement de décembre.

## 4. Contrôle préalable de l’endpoint

[`scripts/preflight_endpoint.py`](../scripts/preflight_endpoint.py) interroge le serveur et rend un verdict par point :

| Contrôle | Bloquant | Ce qu’il établit |
| --- | --- | --- |
| `model_served` | oui | Le modèle attendu est servi, avec sa longueur de contexte |
| `reasoning_text_separated` | oui | Le texte du raisonnement est renvoyé à part de la réponse |
| `truncation_visible` | oui | Une troncature est signalée par `finish = length` ; mesure le texte restant |
| `reasoning_token_count` | non | Le serveur compte les tokens de raisonnement |
| `logprobs_returned` | non | Logprobs disponibles, et s’ils couvrent aussi le raisonnement |
| `cached_tokens_reported` | non | Le serveur renvoie les tokens servis par le cache (option vLLM `--enable-prompt-tokens-details`) |
| `same_seed_reproducible` | non | Deux appels à graine égale donnent le même texte |
| `thinking_can_be_disabled`, `fixed_length_generation` | non | Conditions « sans raisonnement » et mesure de débit à longueur fixe |
| `--sweep 1 4 8 16` | — | Débit de sortie et latence par niveau de parallélisme, sur une charge de type WorkBench |

**Résultat du 10 décembre 2026, après le redémarrage du serveur.** Le serveur était seul à servir pendant la mesure (aucune autre requête en cours).

| Contrôle | Résultat |
| --- | --- |
| Modèle servi | `Qwen/Qwen4-35B-A3B`, contexte maximal 1 048 576 tokens, cache KV en nvfp4 |
| Texte du raisonnement | **Disponible**, dans `message.reasoning` ; la réponse ne contient pas de `<think>` |
| Tokens de raisonnement | **Comptés** par le serveur (`completion_tokens_details.reasoning_tokens`) |
| Logprobs | **Disponibles pour tous les tokens générés, raisonnement compris** : raisonnement, puis `</think>`, puis la réponse, puis `<|im_end|>`. Le résumé coupe donc au marqueur `</think>`. Sur deux exemples, la coupure tombe exactement au rang `reasoning_tokens` |
| Identité de réponse | `id` et `system_fingerprint` (`vllm-0.1.dev26393+gf247de72b-dd03d111`) présents |
| Graine | Même texte et même raisonnement sur deux appels successifs à graine égale, serveur au repos. En décembre, sous charge, ce n’était pas le cas |
| Troncature | `finish = length`, réponse vide, raisonnement partiel conservé |
| Sans raisonnement | Fonctionne (`enable_thinking = false`) |
| Tokens servis par le cache, par appel | **Non renvoyés au premier contrôle ; renvoyés depuis l’ajout de `--enable-prompt-tokens-details`** (12 672 sur 14 099 au second appel identique). Le cache de préfixes est pourtant actif (blocs de 2 112 tokens). Les compteurs globaux de `/metrics` donnent la part servie par le cache : **81 %** des tokens d’invite pendant la mesure de débit. `scripts/sample_server_metrics.py` les échantillonne pendant la campagne |

Débit sur une charge de type WorkBench (invite d’environ 10 000 tokens au préfixe commun, 256 tokens générés) :

| Requêtes simultanées | Tokens générés / s | Latence d’une requête |
| ---: | ---: | ---: |
| 1 | 95 | 2,7 s |
| 4 | 292 | 3,5 s |
| 8 | 465 | 4,4 s |
| 16 | 703 | 5,8 s |

Le débit croît encore à 16 requêtes. En décembre, la campagne tournait à environ 1 500 appels par heure avec au plus 8 requêtes simultanées et des essais WorkBench en série. À 16 requêtes, avec environ 400 tokens générés par appel, le serveur suit environ 6 000 appels par heure, à condition de répartir WorkBench sur plusieurs processus.

## 5. Contraintes d’exécution

- **WorkBench garde l’état du simulateur dans le processus.** Le harnais refuse donc `--trial-workers` sur ce jeu. `--shard I/N` fait tourner un processus sur une tranche du calendrier d’essais mélangé : les N tranches le partagent exactement. [`scripts/merge_shards.py`](../scripts/merge_shards.py) réunit les tranches en une trace identique à celle d’un run non réparti (mêmes essais, mêmes résumés) et refuse une tranche manquante, répétée ou issue d’un autre run. Un processus WorkBench occupe environ 70 Mo.
- **[`scripts/run_campaign.sh`](../scripts/run_campaign.sh) pilote une campagne** : contrôle de l’endpoint, échantillonnage des métriques du serveur, N processus par condition, reprise d’une tranche interrompue à partir de sa trace partielle, fusion et rapport.
- **Le serveur est partagé.** Le gateway accepte aussi l’agent de production, le backend de staging, Open WebUI et d’autres démonstrations. Le parallélisme de la campagne doit laisser de la marge ; la charge est enregistrée toutes les 15 secondes.
- **Stockage.** Le quota du namespace (192 Gi, dont 189 utilisés) limite le volume de campagne `qwen-aco-v2-20261210` à **2 Gi**, monté sur `/runs`. Les données WorkBench et les dépendances restent sur le volume de décembre, monté en lecture seule. Avec 4,6 Ko par appel, 2 Gi couvrent largement 100 000 appels.
- **Réglages d’échantillonnage.** Le harnais n’envoie que la température et la graine. `top_p`, `top_k`, `min_p` et les pénalités viennent alors du `generation_config.json` du modèle, que vLLM applique par défaut, comme en décembre. Les options `--top-p`, `--top-k`, `--min-p`, `--presence-penalty` et `--repetition-penalty` les fixent dans la requête et dans l’en-tête du run ; elles restent vides tant que les valeurs du serveur ne sont pas connues, pour ne pas s’écarter de décembre.

## 6. Matrice proposée pour la première question

Q1 : le gain des ensembles sur WorkBench vient-il du raisonnement ou de la robustesse à la troncature ? Agent seul, 530 tâches, raisonnement activé sauf mention, trois graines (42, 1051, 2077).

| Condition | Plafond par tour | Après troncature | Essais |
| --- | ---: | --- | ---: |
| C0 · réplique de décembre | 1 024 | reformuler | 1 590 |
| C1 | 1 024 | retirer | 1 590 |
| C2 | 4 096 | reformuler | 1 590 |
| C3 | 4 096 | retirer | 1 590 |
| C4 · sans raisonnement | 1 024 | reformuler | 1 590 |

Environ **7 950 essais et 40 000 appels**. Avant la campagne, un pilote d’une tâche par gabarit (53 tâches, cinq conditions, une graine, environ 1 300 appels) vérifie les traces de bout en bout : chaque champ du schéma rempli, taille par appel, débit réel.

## 7. Pilote du 10 décembre 2026

53 tâches WorkBench (une par gabarit, les 53 premières de la sélection de décembre), cinq conditions en parallèle, graine 42, `--logprobs 2`, serveur relancé avec `--enable-prompt-tokens-details`. Durée : 36 minutes, 1 248 appels, aucune erreur de transport.

**Les traces sont complètes.** Tous les champs du schéma sont remplis sur 100 % des appels, y compris les tokens servis par le cache. Sur chaque appel non tronqué, raisonnement + `</think>` + réponse + fin redonne exactement les tokens générés. Une trace pèse 4,4 à 5,3 Ko par appel avec raisonnement, 3,4 Ko sans : environ 460 Mo pour 100 000 appels.

| Condition | Réussites / 53 | Gains / pertes vs C0 | Appels tronqués | Tirages écartés | Essais sans clôture | Tokens générés / essai | Part servie par le cache |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| C0 · 1 024, reformuler | 42 | — | 25 | 0 | 8 | 1 754 | 66 % |
| C1 · 1 024, retirer | 46 | 5 / 1 | 72 | 55 | 4 | 2 909 | 87 % |
| C2 · 4 096, reformuler | 48 | 7 / 1 | 4 | 0 | 1 | 3 117 | 86 % |
| C3 · 4 096, retirer | 49 | 7 / 0 | 1 | 1 | 0 | 2 687 | 85 % |
| C4 · sans raisonnement | 43 | 7 / 6 | 0 | 0 | 0 | 414 | 60 % |

- **C0 reproduit décembre.** 42 réussites, comme le Solo de décembre sur les mêmes tâches ; 4 tâches changent dans chaque sens, ce qui correspond au bruit d’un tirage observé en décembre.
- **Premier signal, à confirmer sur la campagne.** Relever le plafond à 4 096 tokens supprime presque toutes les troncatures et donne +6 à +7 réussites sur 53. Retirer le tour à 1 024 tokens aide moins (+4) : les nouveaux tirages tronquent à leur tour (72 troncatures, 55 tirages écartés), comme le laissait prévoir la corrélation entre tirages.
- **Sans raisonnement, le score est le même que C0** (43 contre 42) mais les tâches réussies diffèrent (7 gains, 6 pertes), pour quatre fois moins de tokens générés et des essais trois fois plus courts.
- **La part servie par le cache dépend des runs voisins.** Les conditions tournaient en parallèle sur les mêmes invites ; les chiffres ci-dessus ne sont pas une propriété de la condition. Ils le deviennent si la campagne mélange les conditions de la même façon.

Ces chiffres portent sur 53 tâches et un seul tirage : ils valident l’instrument, pas la conclusion.

**Test de la répartition.** C0 relancé sur les mêmes 53 tâches en 8 processus : 4 min 30 au lieu de 36, médiane de 21 s par essai (19,6 s sans répartition), 557 Mo pour les 8 processus, fusion conforme. Il obtient 41 réussites contre 42 au pilote, mais **7 tâches sur 53 changent d’issue** entre ces deux tirages identiques (4 dans un sens, 3 dans l’autre) ; 36 réussissent et 6 échouent dans les trois tirages, décembre compris. Le bruit d’un tirage est donc d’environ ±4 tâches sur 53, d’où les trois graines de la campagne.

## 8. Décisions à prendre

1. Fait le 10 décembre : `--enable-prompt-tokens-details` est actif, le cache est mesuré appel par appel.
2. Fait : matrice de Q1 validée et lancée le 10 décembre (5 conditions × 3 tranches, 7 950 essais, 9 h).
3. Fait : répartition de WorkBench sur plusieurs processus.
4. Fait : volume de campagne de 2 Gi (quota du namespace).
5. Fait : campagne de 16 h 32 à 01 h 37 UTC, 15 requêtes simultanées au plus, une seule empreinte de serveur.
6. Fait : Q2a (consigne neutre, Vote et Swarm à 4 096 tokens par tour), du 11 décembre 17 h au 12 décembre 01 h 37 UTC, 3 180 essais, 13 requêtes simultanées au plus, même empreinte de serveur que Q1.
