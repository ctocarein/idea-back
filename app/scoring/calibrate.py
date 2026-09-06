"""Harnais de calibration — exécutable hors-ligne (stdlib uniquement).

Charge le golden set, compare la prédiction enregistrée (`model_axes`) à la vérité experte
(`expert_axes`), calcule les métriques d'accord et SORT en code non nul si les seuils ne sont
pas tenus (porte de non-régression pour la CI).

    python -m app.scoring.calibrate                 # golden set par défaut
    python -m app.scoring.calibrate --golden <path> # autre jeu

CE HARNAIS TOLÈRE UN JEU PARTIELLEMENT REMPLI. `expert_axes` ne peut pas être généré : ces
notes sont la vérité de référence, les fabriquer produirait un harnais vert comparant le
modèle à des chiffres inventés — pire que l'échec, qui est au moins bruyant. La calibration
démarre donc forcément sur un jeu presque vide : un cas incomplet est IGNORÉ et compté, pas
rejeté, et un jeu sans aucun cas notable sort en 0 avec un avertissement. Sinon la
calibration ne pourrait jamais commencer (SPEC_CALIBRATION §2).

À LLM-01 : remplacer `model_axes` (statique) par une régénération live du scorer LLM, pour
mesurer l'accord du MODÈLE COURANT et bloquer toute dérive de prompt/grille. Tant que
`model_axes` est figé dans le fichier, on compare l'expert à une prédiction ancienne.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from app.scoring.calibration import CalibrationThresholds, evaluate
from app.scoring.constants import AXIS_KEYS, SCALE_MAX

_DEFAULT_GOLDEN = Path(__file__).resolve().parents[2] / "calibration" / "golden_set.v2.json"


def _validate_axes(label: str, case_id: str, axes: dict, scale_max: int) -> None:
    # Garde-fou de STRUCTURE, appliqué à TOUS les cas — y compris ceux qui seront ignorés :
    # une note hors bornes est une erreur de saisie, elle doit être bruyante tout de suite.
    # Les clés attendues suivent `AXIS_KEYS` : un changement de grille casse ici, pas en silence.
    missing = set(AXIS_KEYS) - set(axes)
    if missing:
        raise SystemExit(f"[{case_id}] {label} : axes manquants {sorted(missing)}")
    for key in AXIS_KEYS:
        value = axes[key]
        if value is None:
            continue  # trou assumé : le cas sera ignoré, pas invalidé
        if not (0 <= int(value) <= scale_max):
            raise SystemExit(f"[{case_id}] {label} : axe '{key}' hors bornes (0-{scale_max}) — valeur {value}")


def _is_complete(axes: dict) -> bool:
    return all(axes.get(key) is not None for key in AXIS_KEYS)


def run(golden_path: Path) -> int:
    data = json.loads(golden_path.read_text(encoding="utf-8"))
    if "cases" not in data:
        raise SystemExit(f"{golden_path} : clé 'cases' absente — fichier malformé.")

    # L'échelle du jeu est explicite. Si elle diverge de la grille courante, les seuils ne
    # veulent plus rien dire : c'est exactement le défaut qui rendait le harnais permissif.
    scale_max = int(data.get("scale_max", SCALE_MAX))
    thresholds = CalibrationThresholds()

    pairs: list[tuple[dict[str, int], dict[str, int]]] = []
    skipped: list[str] = []
    untraced: list[str] = []
    no_stage: list[str] = []
    stages: Counter[str] = Counter()

    for case in data["cases"]:
        case_id = case["id"]
        _validate_axes("model_axes", case_id, case["model_axes"], scale_max)
        _validate_axes("expert_axes", case_id, case["expert_axes"], scale_max)
        if not (_is_complete(case["expert_axes"]) and _is_complete(case["model_axes"])):
            skipped.append(case_id)
            continue
        if not case.get("expert_by"):
            # Cas complet mais sans relecteur nommé : ÉCARTÉ de la mesure. Sans identité,
            # la note n'est rattachable à personne, l'accord inter-relecteurs est impossible
            # à calculer, et rien ne distingue une note humaine d'une note fabriquée — c'est
            # l'indice n°1 de génération automatique (SPEC_AUDIT A2.2). On n'échoue pas pour
            # autant : le code de sortie ne dépend QUE des seuils (SPEC_CALIBRATION §3.2).
            untraced.append(case_id)
            continue
        if not case.get("stage"):
            # Accepté : le cas reste mesurable. Mais sans stade, il ne peut pas servir
            # l'hypothèse « l'écart se concentre sur D7/D11 selon le stade » — qui est la
            # sortie décisionnelle attendue de la calibration.
            no_stage.append(case_id)
        stages[case.get("stage") or "(non renseigné)"] += 1
        pairs.append((case["model_axes"], case["expert_axes"]))

    ignored = f"  ({len(skipped)} ignorés : notes incomplètes)" if skipped else ""
    print(f"Calibration — grille {data.get('grid_version', '?')} · échelle 0-{scale_max}")
    print(f"  cas retenus: {len(pairs)} / {len(data['cases'])}{ignored}")
    if scale_max != SCALE_MAX:
        print(f"  ⚠ échelle du jeu ({scale_max}) ≠ grille courante ({SCALE_MAX}) : seuils non comparables")
    if untraced:
        print(f"  ⚠ écartés faute de relecteur nommé (expert_by): {', '.join(untraced)}")
    if no_stage:
        print(f"  ⚠ sans stade: {', '.join(no_stage)} — écart par stade non interprétable sur ces cas")

    if not pairs:
        # État de DÉPART, pas échec : le jeu n'est pas encore alimenté. La porte reste
        # ouverte, mais elle le dit — le blocage est organisationnel (PLAN_DE_TRAVAIL 0.1).
        print("  ⚠ aucun cas noté par un relecteur : rien à mesurer.")
        print("  => AUCUNE MESURE (la porte de non-régression ne protège rien tant que le jeu est vide)")
        return 0

    print("  couverture des stades: " + " · ".join(f"{k}={v}" for k, v in sorted(stages.items())))

    report = evaluate(pairs, AXIS_KEYS, thresholds)
    accord = f"{report.within_tolerance_rate:.0%} (seuil {thresholds.min_within_tolerance_rate:.0%})"
    print(f"  MAE global: {report.overall_mae} pts (seuil {thresholds.max_overall_mae})")
    print(f"  accord à ±{thresholds.tolerance}: {accord}")
    print(f"  pire écart: {report.max_abs_error} pts · corrélation: {report.correlation}")
    # L'écart PAR DIMENSION est la sortie décisionnelle : concentré sur d7/d11 = problème
    # de stade ; diffus = autre chose (SPEC_CALIBRATION §5).
    print(f"  MAE par dimension (seuil {thresholds.max_axis_mae}) :")
    for axis, axis_mae in sorted(report.per_axis_mae.items(), key=lambda kv: kv[1], reverse=True):
        flag = "  ✗" if axis_mae > thresholds.max_axis_mae else ""
        print(f"    - {axis:<6} {axis_mae}{flag}")
    print(f"  => {'PASS' if report.passed else 'FAIL'}")
    for failure in report.failures:
        print(f"     ✗ {failure}")
    return 0 if report.passed else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Harnais de calibration du scoring Radar.")
    parser.add_argument("--golden", type=Path, default=_DEFAULT_GOLDEN)
    args = parser.parse_args()
    return run(args.golden)


if __name__ == "__main__":
    sys.exit(main())
