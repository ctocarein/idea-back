"""Tests du harnais de calibration — métriques d'accord + porte de non-régression.

Deux niveaux, et le second manquait : `evaluate` (la métrique) était testée, `calibrate.run`
(le harnais réellement exécuté par `make calibrate`) ne l'était pas. La suite passait donc
au vert pendant que la porte échouait au premier cas depuis le passage en v2.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.scoring.calibrate import run
from app.scoring.calibration import CalibrationThresholds, evaluate
from app.scoring.constants import AXIS_KEYS, SCALE_MAX

# Les clés suivent la grille : un changement de grille casse ici, pas en silence.
AXES = AXIS_KEYS

_GOLDEN = Path(__file__).resolve().parents[1] / "calibration" / "golden_set.v2.json"


def _axes(*, base: int = 5, deltas: dict[str, int] | None = None) -> dict[str, int]:
    values = {k: base for k in AXES}
    for key, delta in (deltas or {}).items():
        values[key] = max(0, min(SCALE_MAX, values[key] + delta))
    return values


def _empty() -> dict[str, None]:
    return {k: None for k in AXES}


def _case(
    case_id: str = "c1",
    *,
    expert: dict | None = None,
    model: dict | None = None,
    stage: str | None = "idea",
    expert_by: str | None = "relecteur@ideaxion.dev",
) -> dict:
    return {
        "id": case_id,
        "category": "finance",
        "archetype": "digital",
        "stage": stage,
        "context": {"description": "…", "answers": {}},
        "expert_axes": _empty() if expert is None else expert,
        "expert_by": expert_by,
        "expert_at": None,
        "model_axes": _empty() if model is None else model,
    }


def _golden(tmp_path: Path, cases: list[dict], **root: object) -> Path:
    payload = {"grid_version": "test", "scale_max": SCALE_MAX, "cases": cases, **root}
    path = tmp_path / "golden.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


# --- Métriques (échelle 0-10) --------------------------------------------------------


def test_perfect_agreement_passes_with_zero_mae() -> None:
    expert = _axes(base=7)
    report = evaluate([(expert, expert)], AXES)
    assert report.passed
    assert report.overall_mae == 0.0
    assert report.within_tolerance_rate == 1.0


def test_close_prediction_passes() -> None:
    expert = _axes(base=6, deltas={"d4": -2})
    model = _axes(base=6, deltas={"d4": -1})
    report = evaluate([(model, expert)], AXES)
    assert report.passed
    assert report.per_axis_mae["d4"] == 1  # l'axe le plus dur ressort


def test_large_divergence_fails_the_gate() -> None:
    expert = _axes(base=8)
    model = _axes(base=2)  # prédiction grossièrement fausse
    report = evaluate([(model, expert)], AXES)
    assert not report.passed
    assert report.failures


def test_thresholds_are_expressed_on_the_current_scale() -> None:
    # Le défaut d'origine : des seuils en points /100 appliqués à une échelle 0-10 laissent
    # tout passer — un écart moyen de 10 y est l'écart MAXIMAL possible.
    thresholds = CalibrationThresholds()
    assert thresholds.max_overall_mae < SCALE_MAX
    assert thresholds.tolerance < SCALE_MAX
    assert thresholds.max_axis_mae < SCALE_MAX

    expert, model = _axes(base=8), _axes(base=2)
    assert not evaluate([(model, expert)], AXES, thresholds).passed


# --- Harnais (SPEC_CALIBRATION §6) ---------------------------------------------------


def test_empty_set_warns_and_exits_zero(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    # Un jeu vide est un état de DÉPART, pas un échec : sinon la calibration ne peut jamais
    # démarrer, puisque `expert_axes` ne peut pas être généré.
    assert run(_golden(tmp_path, [])) == 0
    assert "AUCUNE MESURE" in capsys.readouterr().out


def test_unfilled_cases_are_ignored_not_rejected(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    assert run(_golden(tmp_path, [_case("a"), _case("b")])) == 0
    assert "0 / 2" in capsys.readouterr().out


def test_partial_set_evaluates_complete_cases_and_counts_the_rest(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    scored = _case("complet", expert=_axes(base=6), model=_axes(base=6))
    assert run(_golden(tmp_path, [scored, _case("vide"), _case("vide2")])) == 0
    out = capsys.readouterr().out
    assert "1 / 3" in out
    assert "2 ignorés" in out


def test_failing_thresholds_exit_non_zero(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    scored = _case("ecart", expert=_axes(base=9), model=_axes(base=2))
    assert run(_golden(tmp_path, [scored])) == 1
    assert "FAIL" in capsys.readouterr().out


def test_out_of_range_axis_names_the_case_and_the_axis(tmp_path: Path) -> None:
    broken = _case("hors-bornes", expert={**_axes(base=5), "d3": 87}, model=_axes(base=5))
    with pytest.raises(SystemExit) as err:
        run(_golden(tmp_path, [broken]))
    assert "hors-bornes" in str(err.value)
    assert "d3" in str(err.value)


def test_missing_axis_key_is_loud(tmp_path: Path) -> None:
    # Un changement de grille ne doit pas passer en silence.
    truncated = {k: 5 for k in AXES[:-1]}
    with pytest.raises(SystemExit) as err:
        run(_golden(tmp_path, [_case("tronque", expert=truncated, model=_axes())]))
    assert AXES[-1] in str(err.value)


def test_complete_case_without_stage_is_accepted_with_a_warning(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    scored = _case("sans-stade", expert=_axes(base=6), model=_axes(base=6), stage=None)
    assert run(_golden(tmp_path, [scored])) == 0
    out = capsys.readouterr().out
    assert "sans stade" in out
    assert "1 / 1" in out  # accepté, pas écarté


def test_untraced_expert_notes_are_excluded_from_the_measure(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    # Contrôle d'intégrité (SPEC_AUDIT A2.2) : une note complète que personne ne signe n'est
    # pas distinguable d'une note fabriquée. Elle ne compte pas — mais elle ne fait pas
    # échouer la porte non plus : le code de sortie ne dépend QUE des seuils.
    anonymous = _case("anonyme", expert=_axes(base=9), model=_axes(base=2), expert_by=None)
    assert run(_golden(tmp_path, [anonymous])) == 0
    assert "expert_by" in capsys.readouterr().out


def test_scale_mismatch_is_reported(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    scored = _case("v1", expert=_axes(base=6), model=_axes(base=6))
    run(_golden(tmp_path, [scored], scale_max=100))
    assert "échelle du jeu" in capsys.readouterr().out


def test_malformed_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "golden.json"
    path.write_text(json.dumps({"grid_version": "test"}), encoding="utf-8")
    with pytest.raises(SystemExit):
        run(path)


# --- Le jeu livré --------------------------------------------------------------------


def test_shipped_golden_set_matches_the_current_grid() -> None:
    data = json.loads(_GOLDEN.read_text(encoding="utf-8"))
    assert data["scale_max"] == SCALE_MAX
    for case in data["cases"]:
        assert set(case["expert_axes"]) == set(AXIS_KEYS), case["id"]
        assert set(case["model_axes"]) == set(AXIS_KEYS), case["id"]


def test_shipped_golden_set_carries_no_generated_expert_notes() -> None:
    # `expert_axes` ne peut pas être généré (SPEC_CALIBRATION §2). Tant qu'un cas n'est pas
    # noté par un humain identifié, ses notes restent nulles.
    for case in json.loads(_GOLDEN.read_text(encoding="utf-8"))["cases"]:
        noted = [v for v in case["expert_axes"].values() if v is not None]
        assert not noted or case["expert_by"], f"{case['id']} : notes expertes sans relecteur"


def test_shipped_golden_set_uses_the_canonical_sector_vocabulary() -> None:
    # Un jeu qui porte l'ancien vocabulaire (`fintech`, `agritech`…) serait pondéré à poids
    # neutre alors que la production pondère : le harnais mesurerait un autre pipeline.
    from app.core.sector import Sector

    for case in json.loads(_GOLDEN.read_text(encoding="utf-8"))["cases"]:
        assert case["category"] in {s.value for s in Sector}, case["id"]


# --- Exécutabilité en CI -------------------------------------------------------------


def test_harness_runs_without_any_configuration() -> None:
    """La porte tourne dans le job `quality` de la CI : ni base, ni Redis, ni variables.

    Si le harnais se mettait à importer `app.core.config` (fail-fast au démarrage), la CI
    casserait pour une raison sans aucun rapport avec la calibration — et le réflexe serait
    alors de retirer l'étape plutôt que l'import. On verrouille donc la propriété qui rend
    l'étape ajoutable : le harnais ne dépend que de la grille et de la bibliothèque standard.
    """
    probe = "import app.scoring.calibrate, sys; print(any(m.startswith('app.core.config') for m in sys.modules))"
    result = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parents[1],
        check=True,
    )
    assert result.stdout.strip() == "False", "le harnais a chargé la configuration"
