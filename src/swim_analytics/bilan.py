"""Commande `swim-bilan` : chiffres clés à date, comparés au bilan précédent, prêts à coller dans un bilan.

Les chiffres sont calculés comme dans l'onglet « Key metrics » du dashboard (moyenne des 3 dernières séances
analysées). Pour comparer, les mêmes chiffres sont recalculés à la date du bilan précédent, à partir des mêmes
données : rien n'est relu dans les fichiers markdown.
"""

import argparse
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from swim_analytics import sources
from swim_analytics.kpis import MIN_DISTANCE, SPLITS, acwr_daily, analysed, compute, fmt_pace, recent_mean

ROOT = Path(__file__).resolve().parents[2]
BILAN_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})\.md$")


@dataclass(frozen=True)
class Row:
    label: str
    col: str | None  # colonne moyennée sur les dernières séances (None = calcul spécial)
    fmt: callable
    diff: callable  # (actuel, précédent) -> texte de l'écart


def _diff_pace(a, b):
    return f"{a - b:+.0f} s"


def _diff_time(a, b):
    return ("-" if a < b else "+") + fmt_pace(abs(a - b))


def _diff_pts(a, b):
    return f"{(a - b) * 100:+.1f} pts"


ROWS = [
    Row("Allure moyenne /100 m", "pace_100", fmt_pace, _diff_pace),
    Row("Distance par mouvement", "dps", lambda v: f"{v:.2f} m", lambda a, b: f"{a - b:+.2f} m"),
    Row("Perte d'allure fin de séance", "fade", lambda v: f"{v:+.1%}", _diff_pts),
    Row("Fatigue technique", "stroke_fade", lambda v: f"{v:+.1%}", _diff_pts),
    Row("Fréquence de nage", "stroke_rate", lambda v: f"{v:.1f} mvt/min", lambda a, b: f"{a - b:+.1f}"),
    Row("SWOLF", "swolf", lambda v: f"{v:.1f}", lambda a, b: f"{a - b:+.1f}"),
    Row("Meilleur 1500 m", None, fmt_pace, _diff_time),
    Row("Charge aiguë / chronique", None, lambda v: f"{v:.2f}", lambda a, b: f"{a - b:+.2f}"),
]


def snapshot(all_sessions: pd.DataFrame, as_of: pd.Timestamp | None, min_distance: float) -> dict:
    """Chiffres clés en ne gardant que les séances jusqu'à `as_of` inclus (None = toutes)."""
    A = all_sessions if as_of is None else all_sessions[all_sessions.date.dt.normalize() <= as_of]
    S = analysed(A, min_distance)
    if A.empty or S.empty:
        return {}
    snap = {r.label: recent_mean(S, r.col) for r in ROWS if r.col}
    snap["Meilleur 1500 m"] = S.best_1500.min()
    # charge à la date des données (dernière séance) ou à la date du bilan précédent : les jours sans séance
    # jusqu'au bilan précédent sont connus (l'export les couvre), ceux après l'export ne le sont pas
    end = None if as_of is None else min(as_of, all_sessions.date.max().normalize())
    ac = acwr_daily(A, end=end).dropna(subset=["acwr"])
    snap["Charge aiguë / chronique"] = ac.acwr.iloc[-1] if len(ac) else np.nan
    snap["_sessions"], snap["_analysed"] = len(A), len(S)
    snap["_km"] = A.distance.sum() / 1000
    snap["_first"], snap["_last"] = A.date.min(), A.date.max()
    return snap


def previous_bilan(journal: Path) -> pd.Timestamp | None:
    """Date du bilan le plus récent (`journal/bilans/AAAA-MM-JJ.md`), ou None."""
    dates = [m.group(1) for f in (journal / "bilans").glob("*.md") if (m := BILAN_NAME.match(f.name))]
    return pd.Timestamp(max(dates)) if dates else None


def report(all_sessions: pd.DataFrame, since: pd.Timestamp | None, min_distance: float, export_name: str) -> str:
    now = snapshot(all_sessions, None, min_distance)
    if not now:
        return f"Aucune séance d'au moins {min_distance} m dans l'export."
    prev = snapshot(all_sessions, since, min_distance) if since is not None else {}

    lines = [
        f"# Chiffres du bilan — export `{export_name}`",
        "",
        f"**Données** : {now['_sessions']} séances ({now['_first']:%d/%m} → {now['_last']:%d/%m}) · "
        f"{now['_km']:.1f} km au total · séances ≥ {min_distance:.0f} m analysées ({now['_analysed']}).",
        "Valeurs = moyenne des 3 dernières séances analysées.",
        "",
        f"| Indicateur | Valeur | vs bilan précédent ({since:%d/%m/%Y}) |"
        if since is not None
        else "| Indicateur | Valeur | vs bilan précédent |",
        "|---|---|---|",
    ]
    for r in ROWS:
        a, b = now[r.label], prev.get(r.label, np.nan)
        val = "–" if pd.isna(a) else r.fmt(a)
        if not prev:
            d = "– (aucun bilan précédent)"
        elif pd.isna(a) or pd.isna(b):
            d = "–"
        else:
            d = f"{r.diff(a, b)} (était {r.fmt(b)})"
        lines.append(f"| {r.label} | **{val}** | {d} |")

    new = all_sessions if since is None else all_sessions[all_sessions.date.dt.normalize() > since]
    S_now = analysed(all_sessions, min_distance)
    lines += ["", f"## Séances depuis le bilan précédent ({len(new)})", ""]
    if new.empty:
        lines.append("Aucune nouvelle séance.")
    else:
        lines += [
            "| Séance | Distance | Allure /100 m | Dist./mvt | Perte d'allure | Analysée |",
            "|---|---|---|---|---|---|",
        ]
        for _, s in new.iterrows():
            ok = s.distance >= min_distance
            lines.append(
                f"| {s.session} | {s.distance:.0f} m | {fmt_pace(s.pace_100)} | {s.dps:.2f} m | "
                f"{s.fade:+.1%} | {'oui' if ok else 'non'} |"
            )
        prs = []
        for d in SPLITS:  # meilleur nouveau record par distance
            new_pr = S_now[S_now[f"is_pr_{d}"] & S_now.session.isin(new.session)]
            if len(new_pr):
                r = new_pr.loc[new_pr[f"best_{d}"].idxmin()]
                prs.append(f"{d} m : {fmt_pace(r[f'best_{d}'])} ({r.date:%d/%m})")
        lines += ["", "**Nouveaux records** : " + ("; ".join(prs) if prs else "aucun")]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="swim-bilan", description=__doc__.splitlines()[0])
    p.add_argument(
        "--data",
        type=Path,
        default=Path(os.environ.get("SWIM_DATA_DIR", ROOT / "data")),
        help="dossier des exports (défaut : SWIM_DATA_DIR ou data/)",
    )
    p.add_argument("--journal", type=Path, default=ROOT / "journal", help="dossier du journal (défaut : journal/)")
    p.add_argument(
        "--depuis", type=pd.Timestamp, help="date du bilan précédent AAAA-MM-JJ (défaut : dernier fichier de bilans/)"
    )
    p.add_argument("--min-distance", type=float, default=MIN_DISTANCE, help="distance minimale analysée (m)")
    args = p.parse_args(argv)

    export, is_demo = sources.export_or_demo(args.data)
    if is_demo:
        print("> Aucun export dans data/ : chiffres calculés sur les données de démo (synthétiques).\n")
    sessions, _, _ = compute(sources.read(export))
    since = args.depuis if args.depuis is not None else previous_bilan(args.journal)
    print(report(sessions, since, args.min_distance, export.name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
