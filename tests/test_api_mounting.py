"""Surface montée de l'API — ce qui est servi, et ce qui ne l'est plus.

Spec backend V2, lot 0 : `academy`, `mentors`, `pitch`, `pitchsim` et `studio` sont démontés
(le code et les tables restent). Le test lit le schéma OpenAPI de l'application réellement
assemblée, sans base ni réseau — celui que le front régénère avec `pnpm gen:api`. Il échoue
si un module retiré est remonté par mégarde, ou si le démontage emporte une route du
parcours qui, elle, doit rester servie.

`api_router.routes` ne suffit pas : FastAPI y garde les routeurs inclus sous forme imbriquée
(`_IncludedRouter`, sans `path`), si bien qu'un test qui le parcourrait passerait à vide.
"""

from __future__ import annotations

from app.main import create_app

_PATHS = set(create_app().openapi()["paths"])

RETIRED_PREFIXES = (
    "/api/v1/academy",
    "/api/v1/mentors",
    "/api/v1/mentor-requests",
    "/api/v1/me/mentor-requests",
    "/api/v1/admin/mentor-applications",
    "/api/v1/admin/mentors",
    "/api/v1/pitch",
    "/api/v1/pitchsim",
    "/api/v1/studio",
)

# Le parcours servi au porteur : diagnostic, bilan, espace projet, partage, opportunités.
KEPT_PATHS = (
    "/api/v1/diagnostics/extract",
    "/api/v1/reports/{report_id}",
    "/api/v1/projects/{project_id}/workspace",
    "/api/v1/shared/{token}",
    "/api/v1/opportunities",
    "/api/v1/notifications",
)


def _served_under(prefix: str) -> list[str]:
    return sorted(p for p in _PATHS if p == prefix or p.startswith(prefix + "/"))


def test_retired_modules_are_not_served() -> None:
    leaked = {prefix: _served_under(prefix) for prefix in RETIRED_PREFIXES}
    assert {prefix: paths for prefix, paths in leaked.items() if paths} == {}


def test_the_founder_journey_is_still_served() -> None:
    missing = [path for path in KEPT_PATHS if path not in _PATHS]
    assert missing == []
