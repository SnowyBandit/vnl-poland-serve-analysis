"""
Poland serve analysis, 2025 VNL Finals (Japan, Brazil, Italy).

Reads the manually coded 'Data' sheet, runs data checks, summarises break-point
rates, tests for differences (chi-square, logistic regression) and saves
charts plus a clean CSV for the SQL and SAS scripts.

Usage:  python serve_analysis.py [path/to/workbook.xlsx]
Needs:  pandas, numpy, scipy, statsmodels, matplotlib, openpyxl
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

DATA_FILE = Path("Data_Analysis_of_Polands_Serves_During_the_2025_VNL_Finals.xlsx")
SHEET = "Data"
OUT_DIR = Path("output")

COLUMNS = {
    "Serve Number": "serve_number",
    "Opposition": "opposition",
    "Serve Type": "serve_type",
    "Target (1-6)": "target_zone",
    "Player #": "player_no",
    "Service Outcome": "service_outcome",
    "Reception Quality": "reception_quality",
    "Opposition Score": "opp_score",
    "Poland Score": "poland_score",
    "Serve Result": "serve_result",
    "Notes": "notes",
}
VALID = {
    "serve_type": {"Topspin", "Float", "Hybrid", "Reverse Hybrid"},
    "service_outcome": {"Ace", "Net", "Out", "Tape", "In-Play", "Overpass"},
    "reception_quality": {"Excellent", "Good", "Poor", "No Reception"},
    "serve_result": {"Break Point", "Side Out"},
}
RECEPTION_ORDER = ["Excellent", "Good", "Poor", "No Reception"]


def load_data(path):
    raw = pd.read_excel(path, sheet_name=SHEET)
    raw.columns = raw.columns.str.strip()  # headers contain stray trailing spaces
    missing = set(COLUMNS) - set(raw.columns)
    if missing:
        raise ValueError(f"Missing columns in '{SHEET}' sheet: {sorted(missing)}")
    df = raw.rename(columns=COLUMNS)[list(COLUMNS.values())]
    df["bp"] = (df["serve_result"] == "Break Point").astype(int)  # 1 = break point
    return df


def check_scores(df):
    """Return serve numbers whose score does not follow from the previous serve.

    Scores are recorded at the end of the point. Within a set they never fall.
    After a break point Poland serves again, so exactly one point is scored:
    Poland's if the next result is a break point, otherwise the opponent's.
    """
    flagged = []
    for prev, cur in zip(df.itertuples(), df.iloc[1:].itertuples()):
        d_pol = cur.poland_score - prev.poland_score
        d_opp = cur.opp_score - prev.opp_score
        if d_pol < 0 or d_opp < 0:  # score reset = new set
            continue
        if cur.serve_result == "Break Point" and d_pol == 0:
            flagged.append(cur.serve_number)
        elif cur.serve_result == "Side Out" and d_opp == 0:
            flagged.append(cur.serve_number)
        elif prev.serve_result == "Break Point":
            expected = (1, 0) if cur.serve_result == "Break Point" else (0, 1)
            if (d_pol, d_opp) != expected:
                flagged.append(cur.serve_number)
    return flagged


def check_data(df):
    print("DATA CHECKS")
    print(f"  rows: {len(df)}")
    print(f"  missing values (excluding notes): "
          f"{int(df.drop(columns='notes').isna().sum().sum())}")
    ids = df["serve_number"]
    print(f"  serve numbers 1..{len(df)} with no gaps or duplicates: "
          f"{bool(ids.tolist() == list(range(1, len(df) + 1)))}")
    print(f"  target zones within 1-6: {bool(df['target_zone'].between(1, 6).all())}")
    for col, allowed in VALID.items():
        bad = set(df[col].unique()) - allowed
        print(f"  {col} labels valid: {not bad}" + (f"  UNEXPECTED: {bad}" if bad else ""))
    print(f"  serves per match: {df['opposition'].value_counts().to_dict()}")
    flagged = check_scores(df)
    print(f"  score progression inconsistent at serve(s): {flagged or 'none'}\n")


def wilson_ci(k, n, z=1.96):
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return centre - half, centre + half


def summarise(df, col, order=None):
    g = df.groupby(col)["bp"].agg(serves="count", break_points="sum")
    g["bp_pct"] = 100 * g["break_points"] / g["serves"]
    ci = [wilson_ci(k, n) for k, n in zip(g["break_points"], g["serves"])]
    g["ci_low"] = [100 * c[0] for c in ci]
    g["ci_high"] = [100 * c[1] for c in ci]
    return g.loc[order] if order else g


def chi_square(data, col):
    table = pd.crosstab(data[col], data["bp"])
    chi2, p, dof, _ = stats.chi2_contingency(table)
    p_text = "< 0.001" if p < 0.001 else f"= {p:.3f}"
    print(f"  {col}: chi-square = {chi2:.2f}, df = {dof}, p {p_text}")


def zone_regression(df):
    """Logistic regression of break point on zone, zone 6 as reference.

    Zones 2, 3 and 4 have one serve each, so only zones 1, 5 and 6 are used.
    """
    z = df[df["target_zone"].isin([1, 5, 6])]
    model = smf.logit("bp ~ C(target_zone, Treatment(6))", data=z).fit(disp=0)
    ci = np.exp(model.conf_int())
    out = pd.DataFrame({"odds_ratio": np.exp(model.params),
                        "ci_low": ci[0], "ci_high": ci[1], "p": model.pvalues})
    out.index = ["Intercept (zone 6 odds)", "Zone 1 vs 6", "Zone 5 vs 6"]
    return out.round(3)


def make_charts(df, path):
    panels = [("reception_quality", "Reception quality", RECEPTION_ORDER),
              ("target_zone", "Target zone", [1, 5, 6]),
              ("serve_type", "Serve type", ["Topspin", "Float", "Hybrid"])]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4), sharey=True)
    for ax, (col, title, order) in zip(axes, panels):
        s = summarise(df, col, order)
        bars = ax.bar([str(o) for o in order], s["bp_pct"], color="#c8102e")
        for bar, n in zip(bars, s["serves"]):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1,
                    f"n={n}", ha="center", fontsize=9)
        ax.set_title(title)
        ax.set_ylim(0, 100)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Break point rate (%)")
    fig.suptitle("Poland serves, 2025 VNL Finals: break point rate", y=1.02)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA_FILE
    OUT_DIR.mkdir(exist_ok=True)
    df = load_data(path)
    check_data(df)
    df.drop(columns="bp").to_csv(OUT_DIR / "serves_clean.csv", index=False)  # input for the SQL and SAS scripts

    print(f"Break points: {df['bp'].sum()} of {len(df)} ({100 * df['bp'].mean():.1f}%)")
    print(f"Errors: {df['service_outcome'].isin(['Net', 'Out']).sum()} "
          f"({100 * df['service_outcome'].isin(['Net', 'Out']).mean():.1f}%); "
          f"aces: {(df['service_outcome'] == 'Ace').sum()}\n")

    print("BREAK POINT RATE (with 95% Wilson interval)")
    for col, order in [("reception_quality", RECEPTION_ORDER), ("serve_type", None),
                       ("target_zone", None)]:
        print(f"\n{col}\n{summarise(df, col, order).round(1)}")

    print("\nCHI-SQUARE TESTS (break point vs ...)")
    chi_square(df, "reception_quality")
    chi_square(df, "serve_type")
    chi_square(df[df["target_zone"].isin([1, 5, 6])], "target_zone")

    print("\nLOGISTIC REGRESSION: break point ~ zone (reference = zone 6)")
    print(zone_regression(df))

    make_charts(df, OUT_DIR / "break_point_rates.png")
    print(f"\nSaved {OUT_DIR / 'serves_clean.csv'} and {OUT_DIR / 'break_point_rates.png'}")


if __name__ == "__main__":
    main()
