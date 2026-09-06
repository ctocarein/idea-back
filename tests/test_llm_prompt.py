"""Tests du prompt de scoring + provider mock (purs, hors-ligne)."""

from __future__ import annotations

import asyncio

from app.llm.mock import MockProvider
from app.llm.prompt import build_scoring_prompt

_GRID_AXES = [
    {
        "key": "probleme",
        "label": "Problème",
        "lens": "essence",
        "anchors": [
            {"min": 0, "max": 50, "label": "faible"},
            {"min": 50, "max": 100, "label": "fort"},
        ],
        "guiding_questions": ["Quel problème ?"],
    },
    {
        "key": "marche",
        "label": "Marché",
        "lens": "viabilite",
        "anchors": [
            {"min": 0, "max": 50, "label": "étroit"},
            {"min": 50, "max": 100, "label": "large"},
        ],
        "guiding_questions": ["Qui paie ?"],
    },
]


def test_prompt_contains_anchors_and_axes() -> None:
    prompt = build_scoring_prompt(
        _GRID_AXES,
        category="fintech",
        archetype="digital",
        stage="idea",
        description="Une appli de paiement.",
        answers={"probleme": "frais élevés"},
        perspective=0,
    )
    assert "fintech" in prompt
    assert "probleme (Problème)" in prompt  # axe + ancres listés
    assert "Angle d'analyse #0" in prompt
    assert "JSON" in prompt


def test_mock_provider_is_deterministic_and_covers_axes() -> None:
    prompt = build_scoring_prompt(
        _GRID_AXES,
        category="fintech",
        archetype="digital",
        stage=None,
        description="x" * 30,
        answers=None,
        perspective=1,
    )
    provider = MockProvider()
    out_a = asyncio.run(provider.analyze_json(prompt))
    out_b = asyncio.run(provider.analyze_json(prompt))
    assert out_a == out_b  # déterministe : même prompt → même sortie
    assert set(out_a["axes"]) == {"probleme", "marche"}
    assert all(0 <= v <= 100 for v in out_a["axes"].values())


def test_perspective_changes_scores() -> None:
    # Deux angles d'analyse → dispersion (matière à l'ensemble).
    provider = MockProvider()
    p0 = build_scoring_prompt(
        _GRID_AXES, category="fintech", archetype="digital", stage=None, description="idem", answers=None, perspective=0
    )
    p1 = build_scoring_prompt(
        _GRID_AXES, category="fintech", archetype="digital", stage=None, description="idem", answers=None, perspective=1
    )
    a0 = asyncio.run(provider.analyze_json(p0))["axes"]
    a1 = asyncio.run(provider.analyze_json(p1))["axes"]
    assert a0 != a1  # les passes diffèrent → l'ensemble peut mesurer l'incertitude


# --- Stade transmis au scoring (PLAN_DE_TRAVAIL 2.1 · SPEC_AUDIT A2.1) ---------------


def _scoring_prompt(stage: str | None) -> str:
    return build_scoring_prompt(
        _GRID_AXES,
        category="fintech",
        archetype="digital",
        stage=stage,
        description="Une appli de paiement.",
        answers=None,
    )


def test_declared_stage_reaches_the_prompt() -> None:
    # Le défaut d'origine : `stage` saisi, stocké, et transmis à AUCUN prompt.
    prompt = _scoring_prompt("idea")
    assert "Stade déclaré" in prompt
    assert "rien n'est encore construit" in prompt


def test_each_stage_produces_a_distinct_prompt() -> None:
    # Sans ça, transmettre le stade ne changerait rien : le contrôle ne pourrait pas échouer.
    prompts = {s: _scoring_prompt(s) for s in ("idea", "validation", "mvp", "traction", "scale")}
    assert len(set(prompts.values())) == 5


def test_stage_frames_d7_and_d11_without_licensing_indulgence() -> None:
    # Mode d'échec surveillé (SPEC_AUDIT A2.1) : un stade précoce qui ferait monter TOUTES
    # les dimensions signalerait un modèle devenu indulgent, pas mieux informé. Le prompt
    # doit donc borner l'effet aux deux dimensions concernées, dans les deux sens.
    prompt = _scoring_prompt("idea")
    assert "d7" in prompt and "d11" in prompt
    assert "SANS créditer ce qui n'est pas montré" in prompt
    assert "ne relève AUCUNE autre dimension" in prompt


def test_missing_stage_is_declared_missing_not_guessed() -> None:
    prompt = _scoring_prompt(None)
    assert "non renseigné" in prompt
    assert "Stade déclaré" not in prompt


def test_unknown_stage_is_treated_as_missing() -> None:
    # Une valeur hors vocabulaire ne doit pas être injectée telle quelle dans le prompt.
    assert _scoring_prompt("licorne") == _scoring_prompt(None)


def test_legacy_stage_values_are_absorbed() -> None:
    # `ProjectStage._missing_` absorbe les valeurs héritées : le prompt en profite.
    assert _scoring_prompt("prototype") == _scoring_prompt("mvp")
