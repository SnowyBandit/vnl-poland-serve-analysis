"""
Poland serve analysis, 2025 VNL Finals: multivariable model, assumption checks
and server clustering. Companion to serve_analysis.py (same folder).

Usage:  python serve_model.py [path/to/workbook.xlsx]
Needs:  pandas, numpy, scipy, statsmodels, scikit-learn, openpyxl

Design notes
- Outcome: break point (1) vs side-out (0). Reception quality is NOT a predictor
  here: it is graded after the serve lands, so it is part of the outcome.
- Serve type is almost entirely determined by the server (e.g. player 4 only
  served float), so serve type and server are compared in separate models
  instead of being entered together.
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats
from scipy.cluster.hierarchy import fcluster, linkage
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score

from serve_analysis import DATA_FILE, RECEPTION_ORDER, load_data

MIN_SERVES = 15  # servers with fewer serves are pooled as "Other" / left out of clustering

FORMULAS = {
    "zone": "bp ~ C(target_zone, Treatment(6))",
    "zone + serve type":
        "bp ~ C(target_zone, Treatment(6)) + C(serve_type, Treatment('Topspin'))",
    "zone + server":
        "bp ~ C(target_zone, Treatment(6)) + C(server, Treatment('P35'))",
}


def prepare(df):
    """Zones 1, 5 and 6 only (zones 2, 3 and 4 have one serve each); pool rare servers."""
    d = df[df["target_zone"].isin([1, 5, 6])].copy()
    counts = d["player_no"].value_counts()
    d["server"] = np.where(d["player_no"].map(counts) >= MIN_SERVES,
                           "P" + d["player_no"].astype(str), "Other")
    return d.sort_values("serve_number").reset_index(drop=True)


def auc(y, p):
    ranks = stats.rankdata(p)
    n1 = y.sum()
    return (ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1))


def tidy(name):
    return re.sub(r"C\((\w+), Treatment\(.*?\)\)\[T\.(.*?)\]", r"\1 = \2", name)


def compare_models(fits):
    rows = []
    for label, res in fits.items():
        y, p = res.model.endog, res.predict()
        rows.append({"model": label, "parameters": res.df_model + 1,
                     "log_lik": res.llf, "AIC": res.aic,
                     "LR_chi2_vs_null": res.llr, "p": res.llr_pvalue,
                     "pseudo_R2": res.prsquared, "AUC": auc(y, p)})
    return pd.DataFrame(rows).set_index("model").round(3)


def odds_ratio_table(res):
    ci = np.exp(res.conf_int())
    out = pd.DataFrame({"odds_ratio": np.exp(res.params), "ci_low": ci[0],
                        "ci_high": ci[1], "p": res.pvalues})
    out.index = [tidy(i) for i in out.index]
    return out.round(3)


def lr_test(small, big):
    chi2 = 2 * (big.llf - small.llf)
    df = big.df_model - small.df_model
    return chi2, df, stats.chi2.sf(chi2, df)


def cramers_v(a, b):
    table = pd.crosstab(a, b)
    chi2 = stats.chi2_contingency(table, correction=False)[0]
    return np.sqrt(chi2 / (table.values.sum() * (min(table.shape) - 1)))


def check_assumptions(res, d, label):
    y, X, p = res.model.endog, res.model.exog, res.predict()
    n, k = X.shape
    w = p * (1 - p)
    print(f"\nASSUMPTION CHECKS: {label}")

    events = min(y.sum(), n - y.sum())
    print(f"  events per predictor parameter: {events / (k - 1):.1f} "
          f"({int(events)} events, {k - 1} parameters; about 10 or more is the usual guide)")

    # Influence: leverage and Cook's distance from the weighted hat matrix
    xtwx_inv = np.linalg.inv(X.T @ (X * w[:, None]))
    h = w * np.einsum("ij,jk,ik->i", X, xtwx_inv, X)
    pearson = (y - p) / np.sqrt(w)
    cooks = pearson**2 * h / (k * (1 - h) ** 2)
    print(f"  influence: max Cook's distance = {cooks.max():.3f} "
          f"(serve {int(d['serve_number'].iloc[cooks.argmax()])}); "
          f"{int((cooks > 4 / n).sum())} serves above 4/n, {int((cooks > 1).sum())} above 1")

    # Goodness of fit across covariate patterns (Pearson chi-square)
    pattern = pd.Series([tuple(r) for r in X.round(8)])
    grp = pd.DataFrame({"pattern": pattern, "y": y, "p": p}).groupby("pattern").agg(
        N=("y", "size"), O=("y", "sum"), pi=("p", "first"))
    df_gof = len(grp) - k
    if df_gof > 0:
        chi2 = (((grp["O"] - grp["N"] * grp["pi"]) ** 2)
                / (grp["N"] * grp["pi"] * (1 - grp["pi"]))).sum()
        sparse = int(((grp["N"] * grp["pi"] < 5) | (grp["N"] * (1 - grp["pi"]) < 5)).sum())
        print(f"  goodness of fit: Pearson chi-square = {chi2:.2f}, df = {df_gof}, "
              f"p = {stats.chi2.sf(chi2, df_gof):.3f} "
              f"({len(grp)} covariate patterns, {sparse} with expected count below 5)")
    else:
        print("  goodness of fit: not applicable (model is saturated)")

    # Independence: lag-1 correlation of residuals between consecutive serves in a match
    same = (d["opposition"].values[1:] == d["opposition"].values[:-1])
    r, pval = stats.pearsonr(pearson[:-1][same], pearson[1:][same])
    print(f"  independence: lag-1 residual correlation between consecutive serves = "
          f"{r:.3f} (p = {pval:.3f})")
    print("  linearity of the logit: not applicable (all predictors are categorical)")


def cluster_servers(df):
    counts = df["player_no"].value_counts()
    s = df[df["player_no"].isin(counts[counts >= MIN_SERVES].index)]
    profile = pd.crosstab(s["player_no"], s["reception_quality"],
                          normalize="index")[RECEPTION_ORDER]

    sil = {k: silhouette_score(profile, KMeans(k, n_init=20, random_state=0)
                               .fit_predict(profile)) for k in (2, 3, 4)}
    best = max(sil, key=sil.get)
    print("\nSERVER CLUSTERS (k-means on each server's reception-quality mix)")
    print(f"  servers with at least {MIN_SERVES} serves: {len(profile)}")
    print("  silhouette by k: " + ", ".join(f"k={k}: {v:.2f}" for k, v in sil.items())
          + f"  -> using k = {best}")

    labels = KMeans(best, n_init=20, random_state=0).fit_predict(profile)
    ward = fcluster(linkage(profile, "ward"), best, criterion="maxclust")
    print(f"  agreement with Ward hierarchical clustering (adjusted Rand index): "
          f"{adjusted_rand_score(labels, ward):.2f}")

    profile["cluster"] = labels
    # number clusters by share of excellent reception, highest first
    order = profile.groupby("cluster")["Excellent"].mean().sort_values(ascending=False).index
    profile["cluster"] = profile["cluster"].map({c: i + 1 for i, c in enumerate(order)})

    stats_by_server = s.groupby("player_no")["bp"].agg(serves="count", bp_rate="mean")
    out = profile.join(stats_by_server).sort_values("cluster")
    print("\n" + out.round(2).to_string())

    s = s.assign(cluster=s["player_no"].map(profile["cluster"]))
    summary = s.groupby("cluster").agg(servers=("player_no", "nunique"),
                                       serves=("bp", "size"), bp_rate=("bp", "mean"))
    mix = pd.crosstab(s["cluster"], s["reception_quality"], normalize="index")[RECEPTION_ORDER]
    print("\n  cluster summary (pooled serves):")
    print(summary.join(mix).round(2).to_string())
    print("  Exploratory only: very few servers, and the 'No Reception' share mixes "
          "aces with errors.")


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA_FILE
    df = load_data(path)
    d = prepare(df)
    print(f"Serves in models: {len(d)} (zones 1, 5, 6); servers: "
          f"{d['server'].value_counts().to_dict()}")

    print("\nOVERLAP BETWEEN PREDICTORS (Cramer's V; 1 = one fully determines the other)")
    print(f"  serve type vs server: {cramers_v(d['serve_type'], d['server']):.2f}")
    print(f"  zone vs server:       {cramers_v(d['target_zone'], d['server']):.2f}")
    print(f"  zone vs serve type:   {cramers_v(d['target_zone'], d['serve_type']):.2f}")
    print("  Serve type and server overlap almost completely, so they are not "
          "entered in the same model.")

    fits = {name: smf.logit(f, data=d).fit(disp=0) for name, f in FORMULAS.items()}
    print("\nMODEL COMPARISON (each model also tested against the null)")
    print(compare_models(fits).to_string())

    for label in ("zone + serve type", "zone + server"):
        chi2, df_, p = lr_test(fits["zone"], fits[label])
        print(f"\nAdding {label.split(' + ')[1]} to zone: LR chi-square = {chi2:.2f}, "
              f"df = {df_}, p = {p:.3f}")
        print(odds_ratio_table(fits[label]).to_string())
        check_assumptions(fits[label], d, label)

    cluster_servers(df)


if __name__ == "__main__":
    main()
