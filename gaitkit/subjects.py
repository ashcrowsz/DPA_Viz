"""Clean SubjectChar.xlsx and build one anthropometrics table for both groups.

Usage:  python -m gaitkit.subjects [DATA_ROOT] [OUT_DIR]

SubjectChar.xlsx (stroke only) was saved with mixed locales:
  * cells formatted '#,##0' had a decimal point read as a thousands separator
    (246.189 -> 246189): these are divided by 1000;
  * cells stored as text use a decimal comma ('66,9'): converted to float.
Every value is then compared with the PROCESSING parameters in the subject's
C3D files (written by Vicon Nexus), which are used as the reference.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

from .c3dio import read_c3d
from .inventory import is_static, subject_id

FIELDS = ["Bodymass", "Height", "LLegLength", "RLegLength", "InterAsisDistance",
          "LAsisTrocanterDistance", "RAsisTrocanterDistance", "LKneeWidth", "RKneeWidth",
          "LAnkleWidth", "RAnkleWidth", "LElbowWidth", "RElbowWidth", "LWristWidth",
          "RWristWidth", "LHandThickness", "RHandThickness"]
TOL = 0.5  # absolute tolerance (kg / mm) for xlsx vs C3D agreement


def _fix_cell(cell) -> float:
    v = cell.value
    if v is None:
        return np.nan
    if isinstance(v, str):
        try:
            return float(v.replace(",", "."))
        except ValueError:
            return np.nan
    if cell.number_format == "#,##0" and abs(v) >= 1000:
        return v / 1000.0
    return float(v)


def clean_xlsx(path: Path) -> pd.DataFrame:
    ws = openpyxl.load_workbook(path).active
    rows = list(ws.iter_rows())
    subjects = [c.value for c in rows[0][3:]]
    data = {}
    for r in rows[1:]:
        label = r[0].value
        if r[1].value != "Subject Parameter":
            continue
        data[label] = [_fix_cell(c) for c in r[3:]]
    df = pd.DataFrame(data, index=subjects)
    df.index.name = "subject"
    return df


def c3d_params(path: Path) -> dict:
    c = read_c3d(path, load_data=False)
    p = c.params.get("PROCESSING", {})
    out = {}
    for f in FIELDS:
        prm = p.get(f.upper())
        if prm is not None:
            v = np.asarray(prm.value, float).ravel()
            out[f] = float(v[0]) if v.size else np.nan
    return out


def mp_params(path: Path) -> dict:
    """Parse a Vicon .mp subject file ('$Name = value' lines)."""
    out = {}
    for line in path.read_text(encoding="latin-1").splitlines():
        if line.startswith("$") and "=" in line:
            k, v = line[1:].split("=", 1)
            try:
                out[k.strip()] = float(v.strip())
            except ValueError:
                pass
    return {f: out.get(f, np.nan) for f in FIELDS}


def reference(root: Path) -> pd.DataFrame:
    """One row per subject. Source: the .mp file if present, else the
    PROCESSING parameters of the first C3D trial that has them.
    A value of 0 (meaning 'let Nexus compute it') is stored as NaN."""
    rows = []
    for group, gdir in (("healthy", root / "138_HealthyPiG_10.05"), ("stroke", root / "50_StrokePiG")):
        for sdir in sorted(p for p in gdir.iterdir() if p.is_dir()):
            row = {"group": group, "subject": subject_id(group, sdir.name), "folder": sdir.name}
            mp = sorted(sdir.glob("*.mp"))
            if mp:
                row.update(mp_params(mp[0]), source="mp")
            else:
                for f in sorted(sdir.glob("*.c3d"), key=lambda f: is_static(group, f.name)):
                    p = c3d_params(f)
                    if p:
                        row.update(p, source="c3d")
                        break
                else:
                    row["source"] = "none"
            rows.append(row)
    df = pd.DataFrame(rows).set_index("subject")
    df[FIELDS] = df[FIELDS].replace(0, np.nan)
    # Some heights were entered in cm (e.g. 164.5); convert to mm and flag.
    cm = df["Height"] < 300
    df.loc[cm, "Height"] *= 10
    df["notes"] = np.where(cm, "Height entered in cm; converted to mm", "")
    df.loc[df.source == "none", "notes"] = "no subject parameters in local files"
    return df


def compare(xlsx: pd.DataFrame, ref: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for subj in xlsx.index:
        if subj not in ref.index:
            rows.append({"subject": subj, "field": "*", "issue": "subject not in data folders"})
            continue
        for f in FIELDS:
            if f not in xlsx.columns:
                continue
            a, b = xlsx.at[subj, f], ref.at[subj, f]
            if np.isnan(a) and np.isnan(b):
                continue
            if np.isnan(a) or np.isnan(b) or abs(a - b) > TOL:
                rows.append({"subject": subj, "field": f, "xlsx": a, "reference": b,
                             "issue": "missing in reference" if np.isnan(b) else "mismatch"})
    return pd.DataFrame(rows, columns=["subject", "field", "xlsx", "reference", "issue"])


def main(argv=None):
    argv = argv or sys.argv[1:]
    root = Path(argv[0]) if argv else Path(".")
    outdir = Path(argv[1]) if len(argv) > 1 else root / "inventory"
    outdir.mkdir(parents=True, exist_ok=True)

    xlsx = clean_xlsx(root / "50_StrokePiG" / "SubjectChar.xlsx")
    ref = reference(root)
    diff = compare(xlsx, ref)

    xlsx.to_csv(outdir / "stroke_subjectchar_clean.csv")
    diff.to_csv(outdir / "subjectchar_vs_reference.csv", index=False)
    stale = outdir / "subjectchar_vs_c3d.csv"
    if stale.exists():
        stale.unlink()

    table = ref.copy()
    table["BMI"] = table["Bodymass"] / (table["Height"] / 1000) ** 2
    table["LegLength"] = table[["LLegLength", "RLegLength"]].mean(axis=1)
    table.to_csv(outdir / "subjects_anthropometrics.csv")

    print(f"xlsx subjects: {len(xlsx)}; reference subjects: {len(ref)} "
          f"({ref.source.value_counts().to_dict()}); xlsx disagreements: {len(diff)}")
    print(diff.to_string(index=False))
    print(table.groupby("group")[["Bodymass", "Height", "BMI", "LegLength"]].agg(["mean", "std", "min", "max"]).round(0).T)


if __name__ == "__main__":
    main()
