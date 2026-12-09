# Reproduire la campagne du 8 décembre 2026

Le lanceur fige la sélection et les paramètres de la campagne. Les résultats publiés proviennent de Qwen4-35B-A3B en direct, thinking activé, température 0,2 et graine de référence 42. Les sorties et la latence peuvent varier entre moteurs et sous différentes charges. Le moteur doit accepter les paramètres de génération Qwen, notamment `seed` et `chat_template_kwargs.enable_thinking`, et renseigner les tokens utilisés dans la réponse.

## Préparer les données et vérifier les empreintes

Python **3.12** est la version de référence. L’étape de préparation vérifie les sources, les SHA-256, les cas et les groupes. Les fichiers téléchargés sont conservés dans `.cache/`.

```bash
python3.12 scripts/reproduce.py taskbench
python3.12 scripts/reproduce.py musique-ans
python3.12 scripts/reproduce.py workbench
```

WorkBench exécute localement l’environnement et le scoreur du dépôt amont à la révision épinglée. Pour l’inférence sur WorkBench, installer ses dépendances dans un environnement isolé.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-workbench.txt
```

## Exécuter les essais

Le serveur doit annoncer le modèle `Qwen/Qwen4-35B-A3B` et le renvoyer dans ses réponses. `--url` désigne son endpoint compatible OpenAI. Pour un endpoint authentifié, fournir la clé via la variable d’environnement `QWEN_SWARM_API_KEY`. Les exemples utilisent un endpoint local sur le port 8000, à démarrer séparément.

```bash
python3.12 scripts/reproduce.py taskbench \
  --url http://127.0.0.1:8000/v1 --out local-runs/taskbench.jsonl
python3.12 scripts/reproduce.py musique-ans \
  --url http://127.0.0.1:8000/v1 --out local-runs/musique-ans.jsonl
.venv/bin/python scripts/reproduce.py workbench \
  --url http://127.0.0.1:8000/v1 --out local-runs/workbench.jsonl
```

Chaque sortie est un nouveau fichier. Pour reprendre après une interruption ou une erreur de transport, relancer avec la même configuration, un nouveau `--out` et `--resume chemin/vers/la-trace-précédente.jsonl`. Chaque jeu exécute ses cas séquentiellement dans la configuration de référence. Swarm lance les trois candidats d’un même cas en parallèle.

### Exécuter Vote et Swarm sur WorkBench

Le lanceur de recherche accepte aussi un vote ou une synthèse **à chaque tour** dans le simulateur. Cette expérience utilise une trace distincte de la campagne du 8 décembre. Après la préparation des données et des dépendances WorkBench, cette commande exécute les deux configurations sur 53 cas, un par gabarit.

```bash
mkdir -p local-runs
.venv/bin/python benchmarks/qwen_swarm/research.py workbench --cache .cache \
  --split holdout --sample-seed 42 --seeds 42 --thinking --budget 35840 \
  --workbench-max-agent-turns 20 --arms swarm vote --case-limit 53 \
  --url http://127.0.0.1:8000/v1 --out local-runs/workbench-ensembles-53.jsonl
```

Pour les 530 cas, remplacer `--case-limit 53` par `--case-limit 530` et choisir un nouveau fichier de sortie. Le [run publié](../results/2026-12-08-workbench-ensembles/README.md) suit l’ordre de ce plan avec Loop, Vote et Swarm et s’arrête après 317 tâches. Pour afficher le plan sans inférence, remplacer `--url … --out …` par `--plan`. Le lanceur écrit les appels, les tokens, la durée de chaque essai et le verdict du scoreur WorkBench dans la trace JSONL.

Les trois candidats voient le même historique et proposent en parallèle un appel d’outil ou une clôture. Vote retient la proposition valide la plus fréquente. Un appel est identifié par le nom de l’outil et ses arguments, indépendamment de l’ordre des clés. Deux clôtures concordent si leur texte est identique. En cas d’égalité, l’ordre des candidats fixé par les graines départage les propositions. Swarm demande à un quatrième appel de choisir ou de corriger la directive. Si sa sortie est invalide, le vote sert de repli.

Seule la directive retenue peut agir sur le simulateur. Chaque architecture poursuit sa propre trajectoire après l’observation. Les traces identifient le tour (`workbench_turn`), la validité de chaque proposition (`valid_output`) et la directive retenue (`selected_action`). Chaque appel est plafonné à 1 024 tokens et à un quart du budget de génération encore disponible pour ce tour. Les trois candidats ont ainsi la même allocation dans les deux modes à budget restant égal. La consommation effective des appels est déduite du budget global et les 20 tours incluent la clôture.

### Rejouer le vote

Le vote consomme la trace Swarm, vérifie la sélection et score les propositions déjà enregistrées sans appeler le modèle. Le même cache de données doit être disponible.

```bash
python3.12 benchmarks/qwen_swarm/replay_vote.py local-runs/taskbench.jsonl \
  --cache .cache --out local-runs/taskbench-vote.json
python3.12 benchmarks/qwen_swarm/replay_vote.py local-runs/musique-ans.jsonl \
  --cache .cache --out local-runs/musique-ans-vote.json
```

## Exporter une nouvelle campagne

Une fois les trois traces complètes et les deux votes calculés, générer les mêmes fichiers tabulaires que ceux distribués dans le dépôt.

```bash
python3.12 scripts/export_results.py --traces local-runs --out local-runs/export
```

L’export vérifie l’unicité des essais et la sélection du manifeste. Pour des fichiers de reprise nommés `taskbench-002.jsonl`, `musique-ans-002.jsonl` et `workbench-002.jsonl`, ajouter `--trace-suffix=-002`.

## Lire les résultats distribués

- [`summary.csv`](../results/2026-12-08/summary.csv) contient une ligne par configuration et par benchmark. Les F1 sont exprimés entre 0 et 1. Les durées sont en millisecondes. Le coût inclut les entrées et les sorties. Les champs `ci95_*` contiennent les intervalles descriptifs du bootstrap apparié.
- [`trials.jsonl`](../results/2026-12-08/trials.jsonl) contient une ligne numérique ou catégorielle par essai et par vote. `case` joint les conditions entre elles. `group` identifie les groupes du bootstrap. `structure` décrit la tâche lorsque cette annotation est disponible. Les 600 lignes `vote` comptent les trois appels réutilisés et leur consommation. Elles s’ajoutent aux 3 460 essais de la campagne et ne représentent aucun appel physique supplémentaire. Sur WorkBench, les champs `write_review_input_tokens` et `write_review_output_tokens` isolent les tokens des revues d’écriture.
- [`diagnostics.json`](../results/2026-12-08/diagnostics.json) donne le calcul de l’arrêt à l’unanimité. `tokens_saved` retranche uniquement les tokens du coordinateur des cas unanimes. `changed_exact_verdicts` compare chaque verdict aux résultats de la synthèse systématique.

Le champ `code` du [manifeste](../datasets/2026-12-08.json) conserve les empreintes du harnais d’origine. La version distribuée utilise une adresse locale par défaut pour les utilitaires, retire le transport spécifique au cluster et rend la clé du vote réutilisable par l’exporteur. Les règles de score, la répartition des appels, les sélections et les paramètres de référence sont conservés. Les traces régénérées localement incluent les sorties du modèle. L’export tabulaire distribué se limite aux identifiants, mesures et diagnostics.
