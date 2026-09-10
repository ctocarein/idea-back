"""Vocabulaire canonique de maturité d'un projet.

Le même enum est utilisé par le profil porteur et par le projet. Les anciennes
valeurs de l'API restent acceptées pendant la migration, mais ne sont plus émises.
"""

from __future__ import annotations

from enum import Enum


class ProjectStage(str, Enum):
    IDEA = "idea"
    VALIDATION = "validation"
    MVP = "mvp"
    TRACTION = "traction"
    SCALE = "scale"

    @classmethod
    def _missing_(cls, value: object) -> ProjectStage | None:
        if not isinstance(value, str):
            return None
        legacy = {
            "prototype": cls.MVP,
            "first_customers": cls.TRACTION,
            "growing": cls.SCALE,
        }
        return legacy.get(value.lower())


# Ce qu'on peut RAISONNABLEMENT attendre à chaque stade. Consommé par le prompt de
# scoring (`app/llm/prompt.py`) : sans cette information, D7 Traction et D11 Avancement
# sont notées contre les ancres d'un projet mature, et s'effondrent mécaniquement pour un
# porteur en amorçage — le score mesure alors l'ancienneté du projet, pas sa qualité.
#
# Ce sont des ATTENTES, pas des barèmes : le stade cadre la lecture, il ne fixe aucune
# note. L'arbitrage sur une neutralisation effective de D7/D11 reste ouvert et dépend de
# la calibration (PLAN_DE_TRAVAIL 2.3).
STAGE_EXPECTATIONS: dict[ProjectStage, str] = {
    ProjectStage.IDEA: "Idée — rien n'est encore construit ni confronté au terrain.",
    ProjectStage.VALIDATION: ("Validation — le besoin est testé auprès de clients potentiels, sans produit livré."),
    ProjectStage.MVP: "MVP — un premier produit existe, les usages démarrent.",
    ProjectStage.TRACTION: "Traction — le produit est en marché, avec des clients et des chiffres.",
    ProjectStage.SCALE: "Passage à l'échelle — croissance installée sur un modèle répétable.",
}


def declared_stage_line(stage: str | None) -> str:
    """Déclaration de stade sous une forme CITABLE. Vide si absent ou hors vocabulaire.

    Ajoutée au texte soumis au détecteur d'incohérences, elle permet de confronter le stade
    au récit sans créer un second standard de preuve : la déclaration devient un passage du
    dossier comme un autre, vérifiable par `keep_grounded` comme n'importe quelle citation.

    Volontairement SANS GLOSE. Le porteur a coché « traction » ; il n'a pas rédigé la
    définition de ce mot. Une citation d'audit doit pouvoir être recoupée telle quelle dans
    le dossier — ce que le stade implique relève de la consigne d'analyse, pas du texte cité.
    """
    if not stage:
        return ""
    try:
        resolved = ProjectStage(stage)
    except ValueError:
        return ""
    return f"Stade déclaré par le porteur : {resolved.value}."
