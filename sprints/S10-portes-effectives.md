# SPRINT 10 — Ce qui est écrit devient effectif · backend

> 🎯 **Objectif :** faire atteindre une vraie base aux **onze commits de corrections de score
> qui n'ont jamais quitté le poste**, et refermer les portes de qualité qui prétendent protéger
> sans protéger.
> 🧪 **Démo :** `git push` → CI verte · `alembic upgrade head` sur staging exécute `0022`→`0026`
> et le score affiché à l'écran est celui de la base · un dossier sans problème identifié montre
> son verdict de non-recevabilité **avant** son chiffre · trois dossiers adverses sortent bas,
> avec `needs_review`.

**Capacité backend : 20 pts** (+ 5 pts front suivis dans `idea-front`).

## Pourquoi ce sprint ne construit presque rien

Le travail est fait. Il n'est pas **effectif** — c'est deux choses différentes, et l'écart s'est
creusé sans que rien ne le signale :

| Ce qui est écrit | Ce qui est effectif aujourd'hui |
|---|---|
| `0022` fermeture du vocabulaire sectoriel | **jamais exécutée** sur une base |
| `0023` score global unifié /100 | **jamais exécutée** |
| `0024` brouillons de diagnostic · `0025` opt-out rappels | **jamais exécutées** |
| `0026` verdict de recevabilité | **jamais exécutée** |
| `make calibrate`, porte de non-régression | **appelée par aucune CI** |
| `mypy app`, porte de la CI | **9 erreurs** dans 4 fichiers → rouge |
| `ruff format --check app tests`, porte de la CI | **14 fichiers** non formatés → rouge |
| Véto D1/D2 servi dans le contrat | **aucune surface ne le lit** |

Onze commits attendent sur `feat/secteur-canonique-et-deploiement`, dont un `fix(deploy)`.
**La branche ne peut pas être poussée en l'état** : la CI tomberait sur `mypy` et sur le
formateur, avant même de lancer un test.

C'est le même défaut, une couche plus haut, que celui qu'on vient de corriger dans le moteur :
un dispositif qui se croit en place, et que personne ne vérifie.

## Board

### ⬜ To Do

- **IDX-OPS-25 ★** Livrer le lot sur staging `[5]` — push, `alembic upgrade head` (`0022`→`0026`), puis **vérification du backfill sur données réelles** : `0023` recalcule chaque `ScoreRun.overall`, `0026` recalcule chaque verdict. Contrôles A1.1 et A1.2 de `SPEC_AUDIT` : la même paire (projet, run) doit afficher le même nombre en base, en API et à l'écran, sur un secteur **calibré**.
- **IDX-SCORING-06 ★** Cas adverses `[3]` — `SPEC_AUDIT` AT.4 : trois dossiers de test (hors-sujet, quasi vide, verbeux sans contenu) ⇒ scores bas, dimensions « à compléter », `needs_review` déclenché. **C'est la seule mesure de qualité du scoring qui ne dépende pas du golden set** — donc la seule exécutable maintenant. C'est aussi le mode d'échec documenté de la notation automatique : des systèmes à fort accord humain-machine échouent précisément là.

### 🔗 Front — suivi dans `idea-front`

- **Règle d'affichage du verdict** `[5]` — le back sert `admissible` / `blockingAxes` depuis `949b8be`, **aucune surface ne les lit**. Forme retenue : verdict d'abord, score ensuite et explicitement cadré comme non interprétable en l'état, puis les `guiding_questions` de la dimension bloquante — elles sont déjà en base. ⚠️ **Décision produit préalable** : c'est la phrase la plus dure que ce produit dira jamais, la formulation compte plus que la mise en page.

### ✅ Done

- **IDX-MEM-06** Stade déclaré confronté au récit `[5]` — `e0c1a37`. Le point de conception est l'ancrage : le stade n'est pas dans le récit, alors que `keep_grounded` exige que les deux citations s'y retrouvent. Plutôt que d'assouplir la règle pour ce cas — deux standards de preuve dans le même produit, soit le défaut que tout le reste corrige — **la déclaration devient une ligne citable du texte examiné**, vérifiée comme n'importe quel autre passage. Sans glose : le porteur a coché « traction », il n'a pas rédigé la définition. Garde-fou verrouillé : *un silence n'est pas un démenti* — sans lui, tout dossier jeune et sobre deviendrait un constat.
- **IDX-SCORING-07** `make calibrate` branchée dans la CI `[2]` — la porte existait, tournait, et n'était appelée nulle part. Ajoutée au job `quality`, qui n'a ni base ni Redis : le harnais ne charge aucune configuration, propriété désormais verrouillée par un test — sinon un import ajouté plus tard casserait la CI pour une raison sans rapport avec la calibration, et le réflexe serait de retirer l'étape plutôt que l'import. Sortie 0 sur jeu vide : elle ne casse rien aujourd'hui et **se met à protéger au premier cas noté**, sans qu'il faille y repenser à ce moment-là.
- **IDX-OPS-24 ★** Refermer les portes de la CI `[5]` — `140f095` (types) + `cc74373` (format/lint). Les quatre portes sont vertes : `ruff check`, `ruff format --check`, `mypy app`, `pytest`. Deux des neuf erreurs `mypy` étaient de vraies fragilités : `_deliver` passait `smtp_host` (`str | None`) à `smtplib.SMTP` — l'invariant tenait à l'exécution mais rien ne l'énonçait, et le corriger en a démasqué une seconde cachée derrière ; `purge_stale` lisait `rowcount` sur un `Result`, qui ne le porte pas. Dans `contradiction_bench`, `prompts` désignait une liste dans deux branches et un dict dans une troisième, au sein de la même fonction.

### ✅ Done (entré dans ce sprint depuis les corrections d'audit)

- **IDX-SCORING-03 ★** Stade transmis au prompt `[3]` — `4269fe7`, `PROMPT_VERSION` → `scoring-v4`.
- **IDX-SCORING-04 ★** Harnais de calibration remis en service `[5]` — `ebe8626`, seuils transposés sur 0-10.
- **IDX-SCORING-05 ★** Verdict de recevabilité D1/D2 `[5]` — `949b8be` + migration `0026`.
- **IDX-SCORING-08** Garde d'intégrité au démarrage `[2]` — `f707133`.
- **IDX-OPP-06** Échec de chargement ≠ liste vide `[2]` — `e82c112`, côté `idea-front`.

## ⚠️ Anticipation obligatoire

**La requête de distribution doit être exécutée AVANT `0022`, pas après.**

```sql
SELECT sector, count(*) FROM projects GROUP BY 1 ORDER BY 2 DESC;
```

`0022` normalise `projects.sector` **en place**, sans colonne `sector_legacy` : la formulation
d'origine des porteurs disparaît définitivement à l'`upgrade`. Sans le relevé préalable, un alias
oublié envoie des projets réels vers `autre`, leur retire leur pondération — et **rien ne permettra
plus de le détecter**, puisque la valeur d'avant n'existera plus.

C'est le point 0.3 du `PLAN_DE_TRAVAIL`, jamais exécuté (`SPEC_AUDIT` A0.3 = absent). Il devient
bloquant maintenant, parce que la migration est sur le point de tourner. **Snapshot de la base
avant l'upgrade**, dans tous les cas.

Deuxième point : **les scores vont bouger visiblement.** Trois causes cumulées — la pondération
sectorielle s'applique pour la première fois, l'échelle passe à /100, et le prompt v4 transmet le
stade. Prévoir la comparaison avant/après sur un échantillon (`GROUP BY prompt_version`), et la
communication si des porteurs ont déjà vu leur score.

## Hors périmètre, et pourquoi

**L'ancrage extractif des justifications** (`PLAN_DE_TRAVAIL` 3.1) — bloqué sur deux décisions
consignées dans `PARKING.md` : le seuil `_MIN_QUOTE_LENGTH = 12` sur des fragments courts, et la
recherche dans `answers` (dict) plutôt que dans un récit continu. Trancher avant de coder.

**Le module institutionnel** (`SPEC_MODULE_INSTITUTIONNEL` §5.2) — la règle de la spec tient :
deux institutions opérées à la main d'abord. La question « qu'est-ce que ces institutions vous
ont demandé de concret ? » reste sans réponse.

**La réinitialisation de mot de passe** (`SPEC_AUDIT` A4.1) — trou réel : un porteur qui oublie
son mot de passe perd son compte. Prioritaire au S11, écarté ici pour ne pas diluer le thème.

## Ce qui ne se code pas, et qui commande le reste

**Vingt notes de revue.** `make calibrate` affiche aujourd'hui :

```
cas retenus: 0 / 4  (4 ignorés : notes incomplètes)
=> AUCUNE MESURE (la porte de non-régression ne protège rien tant que le jeu est vide)
```

Six arbitrages sont suspendus sur cette donnée : traitement du stade, seuils de calibration,
seuil de `needs_review`, seuil de citation, périmètre du véto, pondérations sectorielles. Aucune
ligne de code ne les débloque.

Le harnais mesure désormais la progression à chaque exécution — **si ce chiffre ne bouge pas
d'ici la revue, le sprint suivant part avec les mêmes six questions ouvertes.**

Procédure : à chaque dossier revu, consigner les 12 notes, le stade, l'archétype et l'identité du
relecteur dans `calibration/golden_set.v2.json`. Le relecteur note **sans voir le score du
modèle** — sinon la note experte est contaminée par l'ancrage, et un cas complet sans `expert_by`
est de toute façon écarté de la mesure.
