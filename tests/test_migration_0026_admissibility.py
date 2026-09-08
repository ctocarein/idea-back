"""La migration 0026 doit reproduire EXACTEMENT le verdict du moteur, pas l'approximer.

`0026_admissibility` recalcule `admissible` / `blocking_axes` depuis `score_runs.axes`
plutôt que de poser un défaut : la conception rejouable rend l'exactitude disponible.

Le seuil et les dimensions sous véto y sont FIGÉS (une migration doit produire le même
résultat dans dix ans, même si le seuil évolue). Ce test est la contrepartie de ce choix :
il vérifie qu'au moment de la révision, la copie figée et le moteur coïncident. S'il casse,
c'est que le véto a bougé — il faut alors une NOUVELLE migration, pas une retouche de
celle-ci, sinon le stock cesse d'être comparable au flux.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from app.scoring import engine
from app.scoring.constants import AXES, AXIS_KEYS, GATE_DIMENSIONS, GATE_THRESHOLD

_MIGRATION = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0026_admissibility.py"


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_0026", _MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def migration():
    return _load_migration()


def test_frozen_constants_match_the_engine(migration) -> None:
    assert tuple(migration.GATE_DIMENSIONS) == tuple(GATE_DIMENSIONS)
    assert migration.GATE_THRESHOLD == GATE_THRESHOLD


@pytest.mark.parametrize(
    "overrides",
    [
        {},
        {"d1": 0},
        {"d2": 3},
        {"d1": 0, "d2": 0},
        {"d1": 4},  # exactement au seuil : recevable
        {"d1": 3},  # juste en dessous : bloquant
        {"d7": 0, "d11": 0},  # dimensions hors véto : sans effet sur le verdict
    ],
)
def test_backfill_reproduces_the_engine_verdict(migration, overrides: dict) -> None:
    axes = {key: 8 for key in AXIS_KEYS}
    axes.update(overrides)
    grid_keys = {axis["key"] for axis in AXES}

    expected_admissible, expected_blocking = engine.admissibility(
        AXES, axes, GATE_DIMENSIONS, GATE_THRESHOLD
    )
    blocking = migration._blocking_axes(grid_keys, axes)

    assert blocking == expected_blocking
    assert (not blocking) == expected_admissible


def test_backfill_skips_grids_without_the_gate_dimensions(migration) -> None:
    # Un run de la grille v1 (probleme/valeur/…) n'avait pas D1/D2 : aucun blocage
    # rétroactif. Le verdict ne s'applique pas à une grille qui ne le portait pas.
    assert migration._blocking_axes({"probleme", "valeur"}, {"probleme": 0}) == []


def test_backfill_treats_a_missing_axis_as_zero(migration) -> None:
    # Un run tronqué ne doit pas passer pour recevable par omission.
    assert migration._blocking_axes({"d1", "d2"}, {}) == ["d1", "d2"]
