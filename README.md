[![Fièvre Grise · Corvale — Simulation multi-agents](docs/corvale/Corvale-GitHub.jpg)](https://github.com/ZackKamili/Fievre-Grise/releases/tag/v2.4.0)

[![Tests sur Windows et Ubuntu](https://github.com/ZackKamili/Fievre-Grise/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ZackKamili/Fievre-Grise/actions/workflows/ci.yml)
![Python 3.11 et 3.12](https://img.shields.io/badge/Python-3.11%20%7C%203.12-315876)
![Godot 4.4.1](https://img.shields.io/badge/Godot-4.4.1-326995)
![OpenJEV 2B](https://img.shields.io/badge/OpenJEV-2B-11665e)
![Gemma 3 1B](https://img.shields.io/badge/Gemma%203-1B-82530f)

# Fièvre Grise · Corvale

**Comment un habitant décide-t-il qui croire et comment agir ?** À Corvale, une rumeur accuse le puits. Le dispensaire évoque les contacts rapprochés. Dans cette simulation multi-agents, chaque habitant réagit aux informations qu’il reçoit et aux souvenirs qu’il conserve.

Python simule la ville et Godot permet d’inspecter les décisions. Pour une situation simple, OpenJEV choisit directement l’action. Si le seuil de complexité est atteint, Gemma propose trois options, OpenJEV les classe et Python vérifie l’action retenue.

**[Télécharger le documentaire Full HD · 4 min 10](https://github.com/ZackKamili/Fievre-Grise/releases/download/v2.4.0/Fievre-Grise-Corvale.mp4)** · [Version 720p](docs/corvale/Corvale.mp4) · [Sous-titres français](docs/corvale/Corvale.fr.srt)

[Architecture](#architecture) · [Démarrage rapide](#essayer-le-projet-en-quelques-minutes) · [Rejeu](docs/corvale/Corvale-4207.zip) · [Décisions](docs/corvale/decisions.csv) · [Courbe horaire](docs/corvale/evolution.csv)

## Deux habitants face au même message

Au quatrième jour, un parent décide de rester chez lui et un commerçant réduit ses contacts. Le même bulletin du dispensaire a déclenché les deux seules délibérations de cette partie.

Sur 14 jours simulés, **18 habitants ont suivi des règles et 2 ont utilisé le moteur hybride**. Pour ces deux habitants, OpenJEV a traité **54 des 56 décisions sans appel à Gemma**. L’inspecteur montre les informations disponibles, les propositions et leur classement.

[![Jour 4, décision du parent dans Godot. OpenJEV privilégie la deuxième proposition, rester chez soi.](docs/corvale/deliberative.png)](docs/corvale/Corvale.mp4)

<details>
<summary>Chapitres du documentaire et méthode de réalisation</summary>

| Repère vidéo | Séquence |
|---|---|
| 00:00 | Corvale, ses habitants et leurs croyances |
| 00:40 | Moteur de simulation, passerelle et interface Godot |
| 01:00 | Calcul du seuil de délibération |
| 01:20 | Quatorze jours de simulation en accéléré |
| 01:40 | Deux décisions du même parent |
| 02:30 | Deux réactions au bulletin du dispensaire |
| 02:50 | Limite du contrôle des justifications |
| 03:10 | Durées mesurées sur la machine de démonstration |
| 03:30 | Croyances, consensus et perspectives |

La vidéo utilise les captures du rejeu, des graphiques calculés à partir de la partie et une narration française de synthèse. Si le lecteur intégré est indisponible, télécharger le MP4 pour accéder aux chapitres et aux sous-titres.

</details>

## Vérifier les résultats avec Python seul

Depuis la racine du projet, Python 3.11 ou 3.12 suffit pour comparer les deux CSV avec la partie enregistrée. Ce contrôle ne lance aucun modèle.

```powershell
py -3.12 -B .\scripts\verifier_corvale.py
```

Le script vérifie les identifiants, les heures, les choix, les scores de complexité, les durées et la conservation de la population. Il lit les 337 états horaires de 0 à 336 h. Les observations répétées d’une décision sont regroupées par habitant et heure de décision. Les 56 décisions des deux agents hybrides sont toutes acceptées.

## Essayer le projet en quelques minutes

La simulation à règles et la lecture des archives fonctionnent sans modèle local. Utiliser Python 3.11 ou 3.12 et Godot 4.4.1. Les exemples ci-dessous utilisent PowerShell depuis la racine du dépôt.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
godot --path apps/godot
```

Si Godot est installé comme exécutable portable, remplacer `godot` par `& "chemin\vers\Godot.exe"`. Sous Linux ou macOS, utiliser `python3 -m venv .venv` et `.venv/bin/python`.

- **Nouvelle simulation** permet de choisir la population, la graine, le mode temporel et les décideurs. Choisir les règles pour une première partie sans services.
- **Rejouer une archive** permet d’ouvrir `data/replays/Corvale_M10.jsonl` ou `data/replays/Corvale_modeles_4207.jsonl`. Ces deux archives de référence ont été enregistrées avant le routage adaptatif. Elles ne contiennent pas nécessairement les preuves V2.
- **Se connecter à une passerelle** permet de rejoindre une simulation déjà démarrée sur `http://127.0.0.1:8765`. C’est le mode à utiliser avec le lanceur décrit plus bas.

Pour exécuter une partie à règles sans interface graphique, lancer la commande suivante.

```powershell
.\.venv\Scripts\python.exe -B -m backend baseline --population 60
```

### Revoir la partie du documentaire

Le fichier de démonstration contient des trames JSONL. La lecture restitue les choix enregistrés, même sur une machine sans carte graphique dédiée au calcul des modèles. Pour décompresser le rejeu une première fois et lancer la passerelle, exécuter ces deux commandes.

```powershell
.\.venv\Scripts\python.exe -B .\scripts\verifier_corvale.py --extraire
.\.venv\Scripts\python.exe -B -m backend.api --replay .\results\Corvale-4207.jsonl
```

La première commande refuse d’écraser un fichier existant. Pour les lectures suivantes, exécuter uniquement la seconde. Ouvrir Godot dans une autre console avec `godot --path apps/godot`. Choisir **Se connecter à une passerelle**, puis **Se connecter** et appuyer sur Espace. Arrêter ensuite la passerelle avec Ctrl+C.

Choisir le calque **Décisions IA**, puis **parent quartier haut 02**. La fiche du jour 1 à 9 h montre la décision prise à 8 h. Au jour 4 à 17 h, elle montre le choix de 16 h. Ce décalage d’un pas correspond à l’affichage du nouvel état de la ville.

### Explorer la ville

| Commande | Fonction |
|---|---|
| Clic sur un habitant ou sélection dans l’inspecteur | Lire sa décision, ses croyances et ses souvenirs |
| Glisser et molette | Déplacer la caméra et zoomer |
| F | Suivre l’habitant sélectionné |
| Espace | Suspendre ou reprendre la simulation |
| H | Masquer ou afficher l’interface |
| Échap | Ouvrir le menu |
| Calques | Comparer santé, croyances, modèles attribués et dernière décision attestée |
| Interventions | Injecter une rumeur ou un bulletin, fermer le marché pendant une partie en direct |

Un pas représente une heure simulée. Les décisions programmées ont lieu à 8 h et à 16 h. Une partie complète dure 336 pas, soit 14 jours. En mode synchrone, la ville attend les décisions. Le mode asynchrone permet à la simulation de continuer pendant le calcul et impose de contrôler la validité des réponses tardives.

## Architecture

```mermaid
flowchart LR
    UI["Godot 4.4 · carte et inspecteur"] <-->|WebSocket| API["Passerelle FastAPI"]
    API <--> SIM["Python · horloge, contacts et croyances"]
    SIM <--> MEM["Mémoire des habitants"]
    SIM <--> AG["Règles ou décision hybride"]
    API --> LOG["Trames JSONL"]
    LOG -->|Rejeu| API
    API -.-> K["Kafka facultatif"]
```

Le moteur fait évoluer la ville fictive et ses quatre états de santé. Godot restitue la carte et le détail des décisions. La démonstration utilise une mémoire lexicale et fonctionne sans Kafka. Le mode en direct accepte des interventions. Le rejeu permet de consulter une exécution existante.

## Comment une décision est prise

```mermaid
flowchart TD
    A["Faits connus, souvenirs et actions autorisées"] --> B{"Score de complexité"}
    B -->|"Moins de 6"| C["OpenJEV choisit directement"]
    B -->|"6 ou plus"| D["Le LLM propose trois options"]
    D --> E["OpenJEV classe les propositions"]
    D -->|"Échec de génération"| C
    E -->|"Classement invalide"| C
    E --> F["Python valide le choix"]
    C --> F
    F -->|"Action autorisée"| G["Mise à jour du monde"]
    F -->|"Refus ou absence de réponse valide"| H["Règles du scénario"]
    H --> G
```

### Routage déterministe

Le composant `ComplexityRouter` calcule le score sans appeler de modèle. Son seuil par défaut est fixé à 6. Le score et les signaux déclenchés sont enregistrés dans les preuves.

| Signal observé | Points |
|---|---:|
| Au moins un message reçu | +3 |
| Au moins deux messages reçus | +1 supplémentaire |
| Présence des deux marqueurs de cause dans les messages | +2 |
| Décision antérieure, état sanitaire étendu, au moins trois souvenirs | +1 par condition |
| Plusieurs croyances possibles, plus de quatre destinataires ou plus de quatre lieux | +1 par condition |
| Plus de cinq actions autorisées | +1 |

Le routeur lit jusqu’à trois messages reçus dans les 24 dernières heures. Les bulletins et rumeurs sans texte libre sont présentés comme des hypothèses au prochain point de décision. Si un texte existe, il est conservé une seule fois. La détection reconnaît « puits », « contact rapproché », leurs variantes au pluriel pour les contacts et le code interne `contact_rapproche`. La présence des deux marqueurs est un indice de complexité. Elle ne suffit pas à interpréter une négation ou à établir la véracité du message. Le seuil reste à 6 et aucune proportion de délibérations n’est imposée.

### Rôles des modèles et du moteur

- **Réflexe**. OpenJEV reçoit le contexte observable et les candidats autorisés. Une requête peut contenir plusieurs questions portant sur l’action, la croyance, le destinataire et le lieu. Ce parcours évite tout appel au LLM génératif.
- **Délibération**. Une génération structurée produit trois propositions. Deux propositions peuvent partager la même action. OpenJEV attribue un score à chacune. Le système vérifie les identifiants, les valeurs, leur somme et le maximum annoncé.
- **Repli**. En cas d’échec de génération ou de classement pris en charge, OpenJEV tente une décision directe. Le moteur peut conserver les règles du scénario si aucune proposition valide ne parvient à temps.
- **Validation**. Python contrôle l’agent, la version du monde, la date d’observation et les préconditions de l’action. Les effets annexes font aussi l’objet de contrôles. Une action acceptée ne garantit pas que le lieu ou le message proposé sera accepté.

### Lire l’inspecteur V2

Dans la liste, le repère **IA** indique une affectation hybride. Ouvrir la fiche après une heure de décision. Le parcours correspond à la dernière décision documentée. Le modèle affecté à l’agent peut rester inactif pendant un réflexe.

Le panneau de décision indique le parcours, le temps de traitement, le score de complexité, le seuil et le verdict de Python. Les trois propositions de délibération sont accompagnées de barres de score. Le calque Décisions IA colore les habitants selon leur dernière preuve. Le vert menthe désigne le réflexe, l’ambre la délibération et le corail le repli ou le rejet. Le gris correspond aux règles et le gris bleuté aux modèles sans preuve V2. Le calque n’indique pas une délibération en cours. La section des scores relie P1, P2 et P3 aux actions proposées et distingue la sélection d’OpenJEV. L’écart en tête est exprimé en points de pourcentage. Les scores sont relatifs aux options soumises. Ils ne mesurent pas la probabilité qu’une croyance soit vraie.

## Expériences et résultats

### Partie complète après la correction du routage

Expérience sans intervention manuelle réalisée le 29 décembre 2026, avec deux habitants hybrides parmi vingt, la graine 4207, le mode synchrone et le lot de 4. Les 336 heures simulées se terminent sans décision manquante.

| Mesure | Résultat |
|---|---:|
| Décisions validées | 56/56 |
| Réflexes OpenJEV | 54 (96,43 %) |
| Délibérations | 2 (3,57 %) |
| Replis OpenJEV | 0 |
| Requêtes de décision/classement OpenJEV | 56 |
| Requêtes HTTP Gemma (préparation comprise) | 6 |
| Demandes de génération Gemma | 2 |

Les deux délibérations apparaissent à 88 h (jour 4, 16 h) après le bulletin reçu à 81 h. Le parent du quartier haut 02 atteint le seuil 6 et choisit de rester chez lui. Le commerçant du quartier bas 01 atteint le score 7 et réduit ses contacts. Les deux décisions sont acceptées par Python. Aucun quota de délibération n’est fixé. Il s’agit d’une expérience sur une seule graine et un seul profil de modèles, qui valide le fonctionnement de la chaîne de décision dans ce scénario.

### Deux habitants face au même bulletin

| Contexte | Complexité | Choix d’OpenJEV | Score relatif | Temps |
|---|---:|---|---:|---:|
| Parent, jour 1 à 8 h | 2 | Rester chez soi, parmi 4 actions | 42,22 % | 1,54 s |
| Parent, jour 4 à 16 h | 6 | P2, rester chez soi | 48,29 % | 7,36 s |
| Commerçant, jour 4 à 16 h | 7 | P1, réduire les contacts | 40,74 % | 7,23 s |

Pour le parent, le message reçu apporte trois points. La décision antérieure, les souvenirs multiples et le choix parmi plusieurs destinataires apportent chacun un point. Le commerçant dispose en plus de plusieurs hypothèses sur la cause. Le seuil de six peut donc être dépassé.

![Inspecteur au premier jour, décision réflexe sans génération](docs/corvale/fast.png)

**Limite observée.** Le bulletin indique une hypothèse sur les contacts rapprochés. La justification du commerçant ajoute un ordre d’isolement absent du message. Python a accepté la réduction des contacts, une action autorisée. Vérifier la fidélité de la justification à ses sources reste une tâche distincte. Cette simulation fictive ne sert pas à prédire une épidémie réelle.

### Mesures issues du rejeu

Les 54 réflexes ont une durée médiane de **1,516 s**. Les deux délibérations ont pris **7,227 s** et **7,358 s**. Les durées viennent du champ `total_ms` du décideur hybride et excluent l’affichage Godot. La colonne `llm_appele` vaut 0 pour les 54 réflexes. Deux délibérations et une seule graine ne permettent pas de généraliser la comparaison.

| Indicateur | Valeur |
|---|---:|
| Infections cumulées, cas initiaux compris | 12 sur 20 |
| Pic d’habitants infectieux | 7 à 155 et 156 h |
| Susceptibles, exposés, infectieux, rétablis à 336 h | 8 / 0 / 1 / 11 |
| Cause correcte dans le scénario | 11 sur 20 |
| Cause inconnue | 9 sur 20 |
| Part du récit complet le plus fréquent | 50 % |
| Émergence d’un récit commun | Non |

Le consensus mesure l’accord sur un récit complet. L’exactitude concerne seulement la cause. Les deux mesures peuvent donc différer. Cette exécution ne permet pas d’attribuer l’évolution des infections au choix des modèles.

### Contrôles distincts de la partie filmée

Configuration de mesure sous Windows avec Python 3.12.10, PyTorch 2.11.0+cu128, Transformers 5.10.2, RTX 5060 Laptop de 8 Go, processeur Intel Core i7 de 14e génération et 32 Go de RAM. Pour ces contrôles uniquement, OpenJEV 2B utilise le GPU avec un lot de 1. La partie filmée emploie le lot de 4. Gemma 3 1B fonctionne sur le processeur avec six fils de calcul.

| Contrôle | Médiane à chaud | Essais conformes | Générations par décision |
|---|---:|---:|---:|
| Réflexe | 0,647 s | 5/5 | 0 |
| Délibération | 4,418 s | 5/5 | 1 |

Le premier appel de chaque parcours est exclu. Les cinq paires alternent l’ordre d’exécution. Les deux contextes de contrôle sont différents. Ce résultat ne permet pas de conclure qu’une partie complète sera accélérée dans la même proportion.

Dans un autre contrôle, sur un habitant de Corvale avec messages injectés, OpenJEV a attribué 21,29 % à la réduction des contacts, 39,19 % au dispensaire et 39,51 % au maintien à domicile. Python a accepté la troisième proposition. L’écart de 0,32 point entre les deux premières options du classement montre l’intérêt de conserver les scores.

### Effet de la taille de lot sur OpenJEV

Les requêtes OpenJEV sont rejouées à contexte identique. Chaque cellule de temps donne la médiane de trois essais après préchauffage. Les durées excluent la génération par Gemma et le rendu de Godot.

| Requête | Lot de 1 | Lot de 4 | Baisse de la médiane |
|---|---:|---:|---:|
| Action, croyance, destinataire et lieu | 4,087 s | 1,505 s | 63,2 % |
| Action seule | 0,965 s | 0,291 s | 69,8 % |
| Classement des trois propositions | 0,739 s | 0,359 s | 51,4 % |

Les choix sont restés stables sur les essais. Les deux premières requêtes ont retenu le maintien au domicile, la troisième a retenu P3. La variation maximale d’un score a atteint 0,017656, soit environ 1,77 point de pourcentage. Le lot de 4 est retenu pour cette configuration. Le gain mesuré sur les quatre questions ne prédit pas la durée d’une partie complète.

## Lancement hybride sur Windows

Les poids et les exécutables sont installés en dehors du dépôt. Le fichier [gpu.yaml](configs/models/gpu.yaml) décrit les modèles, les ports et les empreintes GGUF. Le dossier de documentation regroupe les instructions de préparation des dépendances et du service OpenJEV.

| Service | Adresse locale | Fonction |
|---|---|---|
| Passerelle FastAPI | 127.0.0.1:8765 | Commandes et flux de la ville |
| OpenJEV | 127.0.0.1:8791 | Sélection et classement |
| OpenJEV, second essai uniquement | 127.0.0.1:8792 | Mesure du lot de 4 |
| Gemma 3 1B | 127.0.0.1:18901 | Propositions structurées via llama.cpp |
| Kafka facultatif | 127.0.0.1:19092 | Événements et projections |

### Avec une distribution locale compatible

Le lanceur attend un dossier `fg-runtime-v2` à côté du dépôt. Il contient `godot/`, `work/llamacpp-cuda/`, `work/m00-models/`, `work/openjev-src/`, `work/openjev-venv/`, `work/openjev-checkpoint-local/` et `work/openjev-qwen-base/`.

Si une archive personnelle de confiance `fievre-usb.zip` est disponible et si le dossier est absent, les commandes suivantes permettent l’extraction sélective et un contrôle matériel. Cette archive est externe au dépôt. La commande de test exécute ses programmes et ses dépendances. Vérifier leur provenance avant de les utiliser.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -B .\scripts\fievre-local-v2.py installer
& $python -B .\scripts\fievre-local-v2.py tester
```

Une installation prête peut passer directement à la démonstration.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -B .\scripts\corvale-studio.py jeu
```

Le lanceur démarre les services, prépare une première décision et ouvre Godot. Choisir **Se connecter à une passerelle**, puis **Se connecter**. Appuyer sur Espace. Fermer la fenêtre Godot pour terminer la session du lanceur. La partie est enregistrée dans `../fg-runtime-v2/demos/`. Les preuves du moteur sont écrites dans `results/parties/`.

Pour consulter la dernière partie complète et la revoir sans inférence, utiliser les commandes suivantes.

```powershell
& $python -B .\scripts\corvale-studio.py bilan
& $python -B .\scripts\corvale-studio.py revoir
```

Le bilan dédoublonne les décisions documentées par habitant et heure simulée. Une décision sans preuve ne peut pas être classée. Une partie enregistrée sous forme de trames par `--record` diffère du journal vérifiable produit avec `--journal`.

### Mesurer une partie sans intervention et capturer les décisions

Depuis la racine, avec le runtime local installé et les serveurs arrêtés, lancer cette commande.

```powershell
& $python -B .\scripts\experience.py
```

Le script reprend le dernier lot validé par `comparer` ou utilise 1 par défaut. Il simule les 336 heures de la graine 4207 avec deux habitants hybrides parmi vingt, en mode synchrone, sans intervention manuelle ni temporisation d’affichage. Le préchauffage est exclu des compteurs. Le total HTTP de Gemma inclut la préparation. Seules les requêtes vers `/completion` alimentent `requetes_generation`. Une demande de génération peut échouer.

Chaque exécution crée son propre dossier sous `../fg-runtime-v2/demos/`. Le fichier `rapport.json` distingue décisions attendues, documentées et validées, liste les éventuels manques et détaille les signaux hors réflexe. Le fichier `preuves.jsonl` conserve les scores. Le rejeu `corvale.jsonl` est compatible avec `bilan` et `revoir`.

Après arrêt des modèles, une scène Godot dédiée affiche la première décision validée de chaque parcours observé, avec un inspecteur condensé. Les PNG sont enregistrés dans un sous-dossier `captures-*`. La ville est affichée au pas suivant la décision. Le panneau précise l’heure de celle-ci. Pour refaire uniquement les captures de la dernière partie complète, exécuter la commande suivante.

```powershell
& $python -B .\scripts\experience.py --captures
```

Pour exporter des plans vidéo depuis cette même partie, utiliser la commande suivante. Godot enregistre une vue générale accélérée et des gros plans sur les décisions validées de chaque parcours observé. Leur lecture ne sollicite aucun modèle. Le format est AVI, avec conversion MP4 si FFmpeg est disponible. Les fichiers sont enregistrés dans le dossier local de la partie.

```powershell
& $python -B .\scripts\corvale-plans.py
```

La partie filmée fournit cinq plans, dont une vue d’ensemble et une séquence du jour 4. Le script crée `Corvale-Leger.zip` avant le rendu vidéo, puis `Corvale-Montage.zip` avec les films. Ajouter `--leger` pour limiter l’export aux captures et aux données ou `--partie NOM_DU_DOSSIER` pour sélectionner une partie précise. Conserver ces fichiers de travail en dehors du dépôt.

### Sans archive personnelle

Le mode à règles et les archives fournies restent disponibles. Pour utiliser des modèles déjà installés manuellement, démarrer les services décrits dans la documentation, puis utiliser la passerelle directement.

```powershell
.\.venv\Scripts\python.exe -B -m backend.api --population 20 --seed 4207 --mode sync --openjev open-jev --llm gemma3-1b --openjev-agents 2
```

Dans une deuxième console, lancer Godot et se connecter à la passerelle. Avec `--llm` seul, le modèle génératif décide directement. Les deux options `--openjev` et `--llm` activent le parcours hybride.

## Vérification et reproductibilité

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -B -m unittest discover -s tests -v
& $python -m ruff check backend tests
& $python -m ruff format --check backend tests
git diff --check
```

La version V2.1 a passé les 101 tests Python sur la configuration de démonstration, dont six tests couvrant les avis reçus. Ruff et git diff --check ont également réussi. Les tests unitaires emploient aussi des adaptateurs simulés. Pour les mesures réelles avec la distribution locale, fermer les autres instances de la simulation et exécuter ces commandes séparément.

```powershell
& $python -B .\scripts\mesurer-corvale-v2.py
& $python -B .\scripts\corvale-studio.py comparer
```

Le comparatif rejoue les mêmes requêtes et exclut les préchauffages. Le lanceur retient le lot de 4 seulement si les choix restent stables, si le temps médian sur les quatre questions baisse d’au moins 10 % et si celui du classement augmente de 10 % au maximum. Ces seuils sont des critères de sélection pour la démonstration. Ils ne constituent pas une garantie de performance générale. Le paramètre `jeu --lot 1` force le réglage initial. Les rapports se trouvent dans `../fg-runtime-v2/mesures/`.

## Organisation et ressources

| Dossier | Responsabilité |
|---|---|
| `apps/godot/` | Carte, interface, inspecteur, interactions |
| `backend/simulation/` | Horloge, contacts, transitions SEIR et croyances |
| `backend/agents/` | Routage, adaptateurs, ordonnanceur, validation |
| `backend/api/` | Sessions, preuves, commandes et WebSocket |
| `backend/memory/` | Souvenirs datés, recherche locale et embeddings facultatifs |
| `backend/events/` et `schemas/` | Événements, stockage et contrat des messages |
| `configs/`, `experiments/`, `tests/` | Scénarios, campagnes de mesure et tests |

La documentation complémentaire se trouve dans le dossier `docs/`.

Les modèles, bibliothèques et ressources graphiques conservent leurs conditions de licence respectives. Les poids, environnements Python et configurations privées restent locaux. Les fichiers de démonstration concernent uniquement des habitants fictifs.
