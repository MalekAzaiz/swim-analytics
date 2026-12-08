"""Format commun produit par toutes les sources de données.

Une source (Samsung, Apple, FIT…) ne fait qu'une chose : lire ses fichiers et renvoyer un `SwimData`
respectant ces colonnes. Les KPIs et le dashboard ne connaissent que ce format.
"""

from dataclasses import dataclass

import pandas as pd

# Une ligne par séance de natation piscine.
SESSION_COLUMNS = {
    "session": "identifiant unique et lisible, ex. '2026-12-05 08:58'",
    "date": "datetime de début",
    "pool": "longueur du bassin en mètres (25, 50…)",
    "duration_min": "durée totale de la séance (min)",
    "calories": "kcal (NaN si inconnu)",
    "hr_mean": "FC moyenne (NaN si inconnue)",
    "hr_max": "FC max de la séance (NaN si inconnue)",
    "hr_max_user": "FC max du nageur, pour les zones (NaN si inconnue)",
}

# Une ligne par longueur, dans l'ordre.
LENGTH_COLUMNS = {
    "session": "clé vers la séance",
    "n": "numéro de la longueur (1, 2, …)",
    "t_start": "début de la longueur, en secondes depuis le début de la séance",
    "duration": "durée de la longueur (s)",
    "strokes": "mouvements de bras (NaN si inconnu)",
    "stroke_type": "une valeur de STROKE_TYPES",
    "rest": "repos après la longueur (s)",
    "block": "numéro du bloc (1, 2, …) : un nouveau bloc commence après chaque repos ≥ 15 s",
}

# Une ligne par mesure de fréquence cardiaque.
HR_COLUMNS = {
    "session": "clé vers la séance",
    "t": "secondes depuis le début de la séance",
    "heart_rate": "bpm",
}

STROKE_TYPES = {"freestyle", "backstroke", "breaststroke", "butterfly", "kick", "drill", "mixed", "unknown"}


@dataclass
class SwimData:
    sessions: pd.DataFrame
    lengths: pd.DataFrame
    hr: pd.DataFrame

    def validate(self) -> "SwimData":
        for name, df, cols in (
            ("sessions", self.sessions, SESSION_COLUMNS),
            ("lengths", self.lengths, LENGTH_COLUMNS),
            ("hr", self.hr, HR_COLUMNS),
        ):
            missing = set(cols) - set(df.columns)
            if missing:
                raise ValueError(f"{name} : colonnes manquantes {sorted(missing)}")
        unknown = set(self.lengths.stroke_type.unique()) - STROKE_TYPES
        if unknown:
            raise ValueError(f"lengths : types de nage non normalisés {sorted(unknown)}")
        orphans = set(self.lengths.session) - set(self.sessions.session)
        if orphans:
            raise ValueError(f"lengths : séances inconnues {sorted(orphans)[:3]}")
        return self


def empty_hr() -> pd.DataFrame:
    return pd.DataFrame(columns=list(HR_COLUMNS))
