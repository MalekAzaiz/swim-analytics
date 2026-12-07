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


DEMO_DIR_NAME = "demo"


def latest_export(data_dir: Path) -> Path:
    """Export réel le plus récent de `data_dir` reconnu par une source (le dossier de démo est ignoré)."""
    dirs = data_dir.iterdir() if data_dir.is_dir() else []
    cands = [d for d in dirs if d.name != DEMO_DIR_NAME and detect(d)]
    if not cands:
        names = ", ".join(s.NAME for s in SOURCES)
        raise FileNotFoundError(f"Aucun export reconnu ({names}) dans {data_dir}")
    return max(cands, key=lambda d: d.stat().st_mtime)


def read(path: Path) -> SwimData:
    source = detect(path)
    if source is None:
        raise ValueError(f"Format d'export non reconnu : {path}")
    return source.read(path).validate()


def export_or_demo(data_dir: Path) -> tuple[Path, bool]:
    """(export, is_demo) : l'export réel le plus récent, sinon les données de démo (générées si absentes)."""
    try:
        return latest_export(data_dir), False
    except FileNotFoundError:
        from swim_analytics.demo import generate  # import local : demo dépend de sources.samsung

        demo = data_dir / DEMO_DIR_NAME
        if not detect(demo):
            generate(demo)
        return demo, True
