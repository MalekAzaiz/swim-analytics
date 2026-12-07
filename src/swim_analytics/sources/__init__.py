"""Registre des sources de données.

Ajouter une source = créer un module avec `NAME`, `detect(path) -> bool` et `read(path) -> SwimData`,
puis l'ajouter à `SOURCES`.
"""

from pathlib import Path
from types import ModuleType

from swim_analytics.schema import SwimData
from swim_analytics.sources import samsung

SOURCES: list[ModuleType] = [samsung]


def detect(path: Path) -> ModuleType | None:
    return next((s for s in SOURCES if s.detect(path)), None)


def latest_export(data_dir: Path) -> Path:
    """Export le plus récent de `data_dir` reconnu par une source."""
    cands = [d for d in data_dir.iterdir() if detect(d)]
    if not cands:
        names = ", ".join(s.NAME for s in SOURCES)
        raise FileNotFoundError(f"Aucun export reconnu ({names}) dans {data_dir}")
    return max(cands, key=lambda d: d.stat().st_mtime)


def read(path: Path) -> SwimData:
    source = detect(path)
    if source is None:
        raise ValueError(f"Format d'export non reconnu : {path}")
    return source.read(path).validate()
