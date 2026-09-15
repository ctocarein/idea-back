# ÉTAT DES LIEUX — Ideaxion backend

**Date :** 2026-09-15 · **Branche auditée :** `develop` (= `origin/develop`, HEAD `0b07450`)
**Méthode :** mesures exécutées sur le dépôt (ruff, mypy, pytest) + lecture de l'historique
GitHub Actions. Aucun chiffre de ce document n'est repris d'une note antérieure sans avoir
été revérifié.

---

## 1. Résumé exécutif

Le produit est **substantiellement construit** : 9 sprints livrés, 128 routes, 21 484 lignes
de code applicatif, 387 tests unitaires **tous verts en 4,7 s**. Le fond est là.

Ce qui ne va pas n'est pas le code métier, c'est **la chaîne de preuve et de livraison** :

| # | Constat | Gravité | Depuis |
|---|---|---|---|
| 1 | **CI rouge en continu** — le job qualité échoue à la 1re étape, les 3 suivantes sont *skippées* | 🔴 | ≥ 2026-07-07 (~2 mois, 25+ runs) |
| 2 | **Aucun déploiement n'a jamais eu lieu** — secrets SSH absents, le job `deploy` meurt au 1er pas | 🔴 | ≥ 2026-07-07 |
| 3 | **Dépôt à l'arrêt** — dernier commit le 2026-08-14 | 🟠 | 1 mois |
| 4 | **PR #3 en suspens** — décision produit (retrait du mentorat) non tranchée, CI rouge | 🟠 | 2026-08-12 |
| 5 | **Documentation en décalage du code** — le backlog s'arrête à S6, S9 se déclare « To Do » alors qu'il est livré | 🟠 | — |
| 6 | Constat de revue du 2026-08-10 (OAuth, log avalé) **toujours ouvert** | 🟠 | 2026-08-10 |

**La priorité n'est pas de coder : c'est de rallumer les feux.** Trois heures de travail
rendent la CI verte et rétablissent la preuve continue perdue depuis deux mois.

---

## 2. Ce qui fonctionne — mesuré, pas supposé

```
uv run pytest -m "not integration"   → 387 passed, 1 skipped, 26 deselected en 4,75 s
```

- **Tests d'intégration verts en CI** (parcours porteur complet contre Postgres + Redis réels) :
  le job `Parcours porteur (intégration)` du dernier run est `success`. *(Non rejouables ici :
  ni Docker ni Postgres dans cet environnement — d'où les 26 tests désélectionnés.)*
- **Build de l'image GHCR vert** : `build-push` réussit à chaque push. L'image est publiée,
  taguée par sha immuable. Seule l'étape SSH en aval échoue.
- **Dette textuelle quasi nulle** : 2 occurrences de `TODO|FIXME|XXX|HACK` dans tout `app/` —
  et ce sont deux faux positifs (`OpportunityKind.HACKATHON`).
- **Points d'ingénierie réellement solides**, vérifiés à la lecture :
  - résilience LLM (timeout + retry + circuit breaker + fallback multi-provider), scoring
    tolérant aux passes en échec (`return_exceptions=True`) ;
  - rate-limit à **repli mémoire** quand Redis tombe — ni fail-open ni fail-closed ;
  - `ensure_publishable` : le rapport d'audit **refuse** de se générer tant qu'un constat
    n'est pas relu. La garantie est câblée, pas confiée à la discipline de l'opérateur ;
  - détecteur d'incohérences **mesuré** (corpus, nombre de runs cité, faux positifs chiffrés).

---

## 3. Le point noir n°1 — la CI ment depuis deux mois

### Le mécanisme

Le job `Lint · types · tests unitaires` s'arrête à la **première** étape. GitHub marque les
suivantes `skipped` :

| Étape | Dernier run (`0b07450`) | Réalité mesurée localement |
|---|---|---|
| Lint (ruff) | ❌ **failure** | 2 erreurs |
| Format check (ruff) | ⏭️ skipped | ❌ **9 fichiers** à reformater |
| Typage (mypy) | ⏭️ skipped | ❌ **5 erreurs** |
| Tests unitaires | ⏭️ skipped | ✅ 387 passed |

**Conséquence : trois portes de qualité sur quatre ne sont plus évaluées du tout.** Le rouge
visible (ruff) masque deux rouges invisibles. La CI n'est pas « un peu cassée » : elle a cessé
de dire quoi que ce soit sur le format et le typage depuis le 19 juillet.

### Le détail exact

**a) `ruff check` — 2 erreurs**, toutes dans `tests/integration/test_migrations.py`,
introduites par `7de95e9` (2026-08-14, le dernier commit du dépôt) :
- `E501` ligne 11 — 137 caractères (limite 120)
- `I001` ligne 69 — bloc d'imports non trié *(corrigible par `ruff check --fix`)*

**b) `ruff format --check` — 9 fichiers.** Origine : `66930fa` (2026-07-19) et `18d060f` (2026-08-07).

```
app/iam/oauth_service.py            app/inconsistencies/report.py
app/inconsistencies/review.py       app/scoring/contradiction_bench.py
app/scoring/exception_bench.py      tests/test_inconsistency_dedup.py
tests/test_inconsistency_ingestion.py  tests/test_inconsistency_prompt.py
tests/test_oauth_service.py
```

**c) `mypy app` — 5 erreurs**, dans 2 fichiers, depuis `66930fa` (2026-07-19).
Trois d'entre elles sont un **vrai défaut de type**, pas du bruit :

```
app/scoring/contradiction_bench.py:467  dict[str, str] assigné à une variable list[str]
app/scoring/contradiction_bench.py:468  "list[str]" n'a pas d'attribut "values"
app/scoring/contradiction_bench.py:471  "list[str]" n'a pas d'attribut "keys"
app/scoring/exception_bench.py:55       commentaire "type: ignore" inutile
app/scoring/exception_bench.py:148      annotation manquante pour "per_dim"
```

> ⚠️ Ces trois lignes vivent dans le **banc de mesure du détecteur d'incohérences** — l'outil
> qui produit les chiffres de faux positifs cités en S7. Un conflit de type à cet endroit
> mérite d'être lu avant d'être formaté : c'est la fiabilité de la mesure qui est en jeu.

### Correction

```bash
uv run ruff check --fix app tests   # corrige I001
# couper à la main la ligne 11 de tests/integration/test_migrations.py
uv run ruff format app tests        # 9 fichiers
# puis LIRE contradiction_bench.py:460-475 avant de corriger le typage
uv run mypy app && uv run pytest -m "not integration"
```

---

## 4. Le point noir n°2 — rien n'a jamais été déployé

Le workflow `Deploy` échoue **à la première étape du job `deploy`** : « Copier
docker-compose.prod.yml » (`appleboy/scp-action`). Les étapes « Déploiement » et « Health
post-déploiement » sont `skipped`. Cause : les secrets `DEPLOY_HOST` / `DEPLOY_USER` /
`DEPLOY_SSH_KEY` / `DEPLOY_PATH` ne sont pas renseignés dans les environnements GitHub
`staging` et `production`.

Le backlog note `IDX-OPS-05` comme « ✅* — déploiement effectif = infra exploitant ». C'est
exact, mais il faut en tirer la conséquence : **il n'existe ni staging ni production.** La
case « Déployé et vérifié sur staging » de la DoD n'a jamais pu être cochée pour aucune story.

Deux options, à trancher :
1. **Fournir les secrets** (cf. `docs/DEPLOYMENT.md`) et obtenir un premier déploiement réel ;
2. **Désarmer le workflow** (`workflow_dispatch` au lieu de `push`) tant que l'infra n'existe
   pas — un rouge permanent qui n'apprend rien coûte l'attention qu'on ne portera plus au
   prochain vrai rouge.

Ne rien faire est la seule mauvaise réponse : c'est ce qui a rendu le rouge invisible.

---

## 5. Décisions produit en suspens

### PR #3 — retrait du mentorat (ouverte depuis le 2026-08-12)

`fix/retrait-mentorat` démonte le routeur mentors : « le réseau de mentors n'existe pas ; une
candidature sans réponse coûte plus cher qu'une absence de formulaire ». La PR est **ouverte
depuis un mois, CI rouge, non relue**.

Pendant ce temps, sur `develop`, **18 routes `/mentors/*` sont montées et servies**, dont
`POST /api/v1/mentors/apply` — **publique, sans authentification**. N'importe qui peut
candidater comme mentor sans que personne ne traite la demande.

C'est un arbitrage produit, pas une tâche technique. Il appartient au PO. Mais **le laisser
ouvert un mois de plus est en soi une décision** — celle de continuer à collecter des
candidatures sans destinataire.

### Le backlog ne couvre plus la moitié du travail

`docs/BACKLOG.md` s'arrête au Sprint 6 et totalise « ≈ 178 pts ». Les sprints **7, 8 et 9**
(détecteur d'incohérences, livrable d'audit, organe partagé — soit ≈ 73 pts supplémentaires)
n'existent que dans `sprints/`, sans ligne dans la vue épics.

Il n'y a **aucune vue consolidée de l'avancement réel**. Pour un projet à 90 commits et
9 sprints, c'est le document le plus coûteux à ne pas avoir.

---

## 6. La documentation contredit le code

| Document | Ce qu'il dit | Ce que dit le code |
|---|---|---|
| `sprints/S9-organe-partage.md` | Board : **« ⬜ To Do »** pour IDX-MEM-01 à 05 | **Livré.** `app/project_memory/contradictions.py`, la passe dans `handlers.py:104`, `CONTRADICTION_CONFIDENCE_CAP` dans `evaluation.py:66`, `tests/test_project_contradictions.py`. La DoD du même fichier est d'ailleurs **cochée** — le board et la DoD se contredisent dans un seul document. |
| `README.md` | Section « **État du socle (Sprint 1)** », « Stubs / à venir : scoring, diagnostics, reports, academy, pitchsim, mentors… » | Ces modules sont livrés depuis les sprints 2 à 5. Le README a **8 sprints de retard**. |
| `docs/BACKLOG.md` | Vue épics S1→S6 | S7, S8, S9 livrés, absents du document. |
| `AGENTS.md` | 2 lignes | Aucune convention transmise à un agent ou à un nouvel arrivant, alors que `ARCHITECTURE_BACKEND.md` en contient 46 Ko. |

Le S9 illustre au passage une **excellente pratique** à conserver : le document corrige
explicitement une erreur d'analyse antérieure (« ⚠️ Correction d'une erreur d'analyse… **C'est
faux** ») et épingle la correction par un test. C'est exactement le bon réflexe — il mérite
juste d'être appliqué aussi à l'en-tête du board.

---

## 7. Constat de revue non traité

La revue du **2026-08-10** désignait un point « le plus urgent aujourd'hui » :

> 🟠 `app/iam/oauth_service.py:94-99` — l'échec de l'appel externe OIDC est **avalé sans log
> structuré**. Diagnostiquer une coupure OAuth en production serait aveugle.

**Vérifié ce jour : toujours ouvert.** Le code est inchangé :

```python
except Exception:
    return self._front_error(front_redirect, "oauth_failed")
```

Le correctif tient en trois lignes (`logger.warning` avec provider et cause), et le fichier
fait de toute façon partie des 9 à reformater — les deux corrections tiennent dans le même
passage.

---

## 8. Couverture de test — la mesure honnête

`pytest` compte 387 tests, mais ils ne sont pas répartis uniformément. Nombre d'imports de
chaque module depuis `tests/` :

| Bien couvert | Couvert **uniquement** en intégration | **Non testé** |
|---|---|---|
| `core` (30), `iam` (24), `pitchsim` (20), `pitch` (20), `scoring` (12), `inconsistencies` (11), `llm` (11), `diagnostics` (10), `project_memory` (8) | `academy` (1 413 lignes, 0 test unitaire), `mentors` (892), `gdpr`, `instrumentation` | `notifications` (209 lignes), `audit` (193), `platform` (62) |

Deux lectures :
- `academy` — **1 413 lignes, 14 routes, aucun test unitaire.** C'est le plus gros module non
  couvert du dépôt, et il vient d'être partiellement réécrit (`f6f6042`, retrait de l'ancien
  Academy). Le risque est concentré là.
- `audit` n'a pas de test propre alors que la règle d'architecture est « toute action sensible
  → `audit_logs`, **dans la même transaction** ». L'invariant le plus transverse du projet
  n'est vérifié nulle part directement.

La DoD affiche « couverture module ≥ 70 % ». Elle n'est **pas mesurée** : `pytest-cov` n'est
pas dans les dépendances et aucune étape de CI ne produit de taux.

---

## 9. Ce que je ferais dans cet ordre

**Aujourd'hui — rétablir la preuve (≈ 3 h, aucune décision produit requise)**
1. Rendre la CI verte : ruff (2), format (9 fichiers), mypy (5) — **en lisant**
   `contradiction_bench.py:460-475`, où le typage signale un vrai bug dans le banc de mesure.
2. Corriger le log OAuth avalé (même fichier, même passage).
3. Trancher `Deploy` : fournir les secrets, ou passer le workflow en déclenchement manuel.

**Cette semaine — rétablir la lisibilité**
4. Rectifier l'en-tête du board S9 (« To Do » → « Done ») : un document qui se contredit
   lui-même perd son autorité sur tout le reste.
5. Porter S7/S8/S9 dans la vue épics de `BACKLOG.md`.
6. Réécrire la section « État du socle » du README.
7. Soumettre la PR #3 à un arbitrage explicite du PO — la fermer ou la merger, pas la laisser.

**Ensuite — réduire le risque réel**
8. Ajouter `pytest-cov` et **mesurer** avant de promettre 70 %.
9. Couvrir `academy` (le plus gros trou) puis `audit` (l'invariant le plus transverse).
10. Reprendre le fil produit : `IDX-INCOH-08` (sévérité réglable) et `IDX-MEM-07` (dimension
    d'un constat `internal`) sont les deux suites directes déjà documentées et cadrées.

---

## 10. Annexe — le dépôt en chiffres

| | |
|---|---|
| Code applicatif | **21 484** lignes · 218 fichiers vérifiés par mypy · 23 modules |
| Tests | **5 495** lignes · 64 fichiers · 387 unitaires + 26 d'intégration |
| Routes HTTP | **128** sous `/api/v1` |
| Migrations Alembic | **21** (`0001` → `0021`) |
| Commits | **90** · dernier le **2026-08-14** |
| Branches | `develop` (défaut), `fix/retrait-mentorat` (PR #3) |
| PR ouvertes | **1** (#3, depuis le 2026-08-12) |
| Plus gros fichiers | `llm/prompt.py` 702 · `scoring/contradiction_bench.py` 679 · `pitchsim/service.py` 603 · `reports/pdf.py` 590 |
