"""Verdict de recevabilité — D1 et D2 cessent d'être compensables.

`weighted_overall` est une moyenne pondérée : compensatoire PAR CONSTRUCTION. Mesuré sur
la grille courante, un dossier à `d1 = 0` avec onze dimensions à 8 ressort à 73/100, soit
le palier « Projet pré-viable — le projet peut être testé sérieusement ». À `d1 = d2 = 0`,
67/100 et le même palier. Un projet sans problème identifié ET sans solution crédible est
donc aujourd'hui certifié testable. Ce n'est pas un défaut de calibration : aucun jeu de
poids ne corrige une somme pondérée, seul un verdict séparé le peut.

Deux colonnes, pas un plafonnement du score : `overall` reste servi tel quel à côté du
verdict. Un score amputé en douce serait malhonnête ; un score affiché avec son verdict
est pédagogique — et c'est au client de présenter le verdict d'abord.

Le backfill RECALCULE depuis `score_runs.axes` (persisté en JSONB) plutôt que de poser un
défaut : la conception rejouable le permet, autant s'en servir. Il n'applique le véto
qu'aux runs dont la grille porte réellement d1/d2 — les runs de la grille v1 (`probleme`,
`valeur`, `marche`…) n'avaient pas ces dimensions et restent recevables. Un verdict ne
s'applique pas rétroactivement à une grille qui ne le portait pas.

Les constantes sont FIGÉES ici plutôt qu'importées de `app.scoring.constants` : une
migration doit produire le même résultat dans dix ans, même si le seuil évolue.

Revision ID: 0026_admissibility
Revises: 0025_reminders_opt_out
"""

from __future__ import annotations

import json

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0026_admissibility"
down_revision = "0025_reminders_opt_out"
branch_labels = None
depends_on = None

# Copie figée de GATE_DIMENSIONS / GATE_THRESHOLD au moment de cette révision.
GATE_DIMENSIONS = ("d1", "d2")
GATE_THRESHOLD = 4


def _has_column(conn, table: str, column: str) -> bool:
    """`0001_initial` crée le schéma COURANT des modèles via `create_all` : sur une base
    vierge, les colonnes existent déjà. Chaque révision doit donc être idempotente.
    """
    return bool(
        conn.execute(
            sa.text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = :table AND column_name = :column"
            ),
            {"table": table, "column": column},
        ).first()
    )


def _blocking_axes(grid_axis_keys: set[str], axes: dict) -> list[str]:
    # Copie figée de `engine.admissibility` : une seule dimension sous le seuil suffit.
    return [
        key
        for key in GATE_DIMENSIONS
        if key in grid_axis_keys and int(axes.get(key) or 0) < GATE_THRESHOLD
    ]


def upgrade() -> None:
    conn = op.get_bind()

    if not _has_column(conn, "score_runs", "admissible"):
        op.add_column(
            "score_runs",
            sa.Column("admissible", sa.Boolean(), nullable=False, server_default=sa.true()),
        )
        op.create_index("ix_score_runs_admissible", "score_runs", ["admissible"])
    if not _has_column(conn, "score_runs", "blocking_axes"):
        op.add_column(
            "score_runs",
            sa.Column(
                "blocking_axes",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'[]'::jsonb"),
            ),
        )

    # Quelles dimensions chaque grille porte-t-elle réellement ?
    grids = {
        row["version"]: {axis["key"] for axis in (row["axes"] or [])}
        for row in conn.execute(sa.text("SELECT version, axes FROM scoring_grids")).mappings()
    }

    runs = conn.execute(sa.text("SELECT id, grid_version, axes FROM score_runs")).mappings()
    for run in runs:
        keys = grids.get(run["grid_version"])
        if keys is None:
            continue  # grille absente : on ne devine pas, le défaut recevable s'applique
        blocking = _blocking_axes(keys, run["axes"] or {})
        conn.execute(
            sa.text(
                "UPDATE score_runs SET admissible = :admissible, blocking_axes = CAST(:blocking AS jsonb) "
                "WHERE id = :id"
            ),
            {"admissible": not blocking, "blocking": json.dumps(blocking), "id": run["id"]},
        )


def downgrade() -> None:
    conn = op.get_bind()
    if _has_column(conn, "score_runs", "blocking_axes"):
        op.drop_column("score_runs", "blocking_axes")
    if _has_column(conn, "score_runs", "admissible"):
        op.drop_index("ix_score_runs_admissible", table_name="score_runs")
        op.drop_column("score_runs", "admissible")
