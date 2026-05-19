# =============================================================================
# portfolio_analysis_v2.py  (v3 — vollständiges MSCI DM + EM Universum)
# Bachelorarbeit: Internationale Portfolioallokation aus US-Perspektive
#
# Verwendung:
#   pip install pandas numpy scipy matplotlib seaborn openpyxl requests
#   python portfolio_analysis_v2.py
#
# Erwartete Eingabedateien in data/:
#   data/msci_indices.csv          <- MSCI Country Indices (alle DM+EM, USD GTR, monatl.)
#                                     Spalten: Date, [Land1], [Land2], ... (USA excluded)
#                                     Erzeugt von prepare_data.py
#   data/tic_equity_holdings.csv   <- TIC SHC Holdings, alle verfuegbaren Laender
#                                     Erzeugt von parse_tic_official.py
#   data/TB3MS.csv  (optional)     <- US 3M T-Bill von FRED (wird sonst auto-geladen)
#
# Shapley-Berechnung:
#   Fuer N > SHAPLEY_EXACT_LIMIT Laender: Monte-Carlo-Approximation nach
#   Castro et al. (2009), Computers & Operations Research, 36(5), 1726-1730.
# =============================================================================

import os
import pickle
import warnings
import requests
import io
from itertools import combinations
from math import factorial

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import seaborn as sns
from scipy.optimize import minimize

warnings.filterwarnings("ignore")


# =============================================================================
# KONFIGURATION
# =============================================================================

PERIODS = {
    "2001-2009": ("2001-01-01", "2009-12-31"),
    "2010-2019": ("2010-01-01", "2019-12-31"),
    "2020-2024": ("2020-01-01", "2024-12-31"),
}

RISK_FREE_TICKER    = "TB3MS"
ALLOW_SHORT_SELLING = False
DATA_DIR            = "data/"
OUTPUT_DIR          = "output/"

# Shapley: exakt wenn N <= Limit, sonst Monte Carlo
SHAPLEY_EXACT_LIMIT = 10
SHAPLEY_MC_SAMPLES  = 3000

# MSCI Developed Markets (fuer Robustness-Klassifikation)
MSCI_DM_SET = {
    "Australia","Austria","Belgium","Canada","Denmark","Finland","France",
    "Germany","HongKong","Ireland","Israel","Italy","Japan","Netherlands",
    "NewZealand","Norway","Portugal","Singapore","Spain","Sweden","Switzerland",
    "UK","Hong Kong","New Zealand",
}

# MSCI Emerging Markets (fuer Robustness-Klassifikation)
MSCI_EM_SET = {
    "Brazil","Chile","China","Colombia","Czech","CzechRepublic","Egypt",
    "Greece","Hungary","India","Indonesia","Korea","SouthKorea","Kuwait",
    "Malaysia","Mexico","Peru","Philippines","Poland","Qatar","SaudiArabia",
    "SouthAfrica","Taiwan","Thailand","Turkey","UAE",
    "Czech Republic","South Korea","Saudi Arabia","South Africa",
    "United Arab Emirates",
}

# Mapping msci_indices.csv Spaltenname -> tic_equity_holdings.csv Spaltenname
TIC_NAME_MAP = {
    "UK":            "United Kingdom (4)",
    "SouthAfrica":   "South Africa",
    "Korea":         "Korea, South",
    "SouthKorea":    "Korea, South",
    "HongKong":      "Hong Kong",
    "NewZealand":    "New Zealand",
    "SaudiArabia":   "Saudi Arabia",
    "UAE":           "United Arab Emirates",
    "CzechRepublic": "Czech Republic",
}

# Vordefinierte Farben; unbekannte Laender werden auto-generiert
COUNTRY_COLORS_BASE = {
    "Germany":"#d62728","Japan":"#e5ae38","UK":"#2ca02c","Canada":"#ff7f0e",
    "Brazil":"#009c3b","India":"#ff6600","SouthAfrica":"#8c564b","France":"#9467bd",
    "China":"#17becf","Switzerland":"#bcbd22","Australia":"#e377c2","Korea":"#7f7f7f",
    "Taiwan":"#aec7e8","Netherlands":"#ffbb78","Sweden":"#98df8a","Spain":"#ff9896",
    "Italy":"#c5b0d5","Singapore":"#c49c94","HongKong":"#f7b6d2","Denmark":"#dbdb8d",
    "Norway":"#9edae5","Mexico":"#393b79","Indonesia":"#637939","Thailand":"#8c6d31",
    "Malaysia":"#843c39","Poland":"#7b4173","Turkey":"#3182bd","SaudiArabia":"#e6550d",
    "UAE":"#31a354","Belgium":"#756bb1","Finland":"#636363","Austria":"#6baed6",
    "Israel":"#fd8d3c","Portugal":"#74c476","Greece":"#9e9ac8","Egypt":"#969696",
    "Qatar":"#a1d99b","Kuwait":"#fdae6b","Hungary":"#a50f15","Chile":"#08519c",
    "Colombia":"#006d2c","Peru":"#54278f","Philippines":"#252525","NewZealand":"#bdbdbd",
    "Czech":"#f768a1","CzechRepublic":"#f768a1","Ireland":"#d95f0e",
}

plt.rcParams.update({
    "font.family":"serif","font.size":11,"axes.titlesize":13,
    "axes.labelsize":11,"legend.fontsize":8,"figure.dpi":150,
})


# =============================================================================
# HILFSFUNKTIONEN
# =============================================================================

def get_country_color(country: str, all_countries: list) -> str:
    if country in COUNTRY_COLORS_BASE:
        return COUNTRY_COLORS_BASE[country]
    palette = list(plt.cm.tab20.colors) + list(plt.cm.tab20b.colors)
    idx = all_countries.index(country) % len(palette)
    r, g, b = palette[idx][:3]
    return f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"


def classify_country(country: str) -> str:
    if country in MSCI_DM_SET: return "DM"
    if country in MSCI_EM_SET: return "EM"
    cl = country.lower()
    for x in MSCI_DM_SET:
        if x.lower() in cl or cl in x.lower(): return "DM"
    for x in MSCI_EM_SET:
        if x.lower() in cl or cl in x.lower(): return "EM"
    return "Unknown"


# =============================================================================
# DATEN LADEN
# =============================================================================

def download_fred_series(ticker: str) -> pd.Series:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={ticker}"
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    df = pd.read_csv(io.StringIO(response.text), parse_dates=["DATE"], index_col="DATE")
    df.index = df.index.to_period("M")
    series = df.iloc[:, 0].replace(".", np.nan).astype(float)
    series.name = ticker
    print(f"    ok {ticker}: {len(series)} Monate ({series.index[0]} - {series.index[-1]})")
    return series


def load_risk_free_rate() -> pd.Series:
    print("\n  [1/3] Lade risikofreien Zinssatz (T-Bill 3M)...")
    local_path = f"{DATA_DIR}TB3MS.csv"
    if os.path.exists(local_path):
        df = pd.read_csv(local_path, parse_dates=["DATE"], index_col="DATE")
        df.index = df.index.to_period("M")
        series = df.iloc[:, 0].replace(".", np.nan).astype(float) / 100.0
        series.name = "TB3MS"
        print(f"    ok Lokale Datei: {len(series)} Monate")
        return series
    try:
        rf = download_fred_series(RISK_FREE_TICKER) / 100.0
        rf.to_csv(f"{DATA_DIR}risk_free_rate.csv")
        return rf
    except Exception as e:
        print(f"    WARN FRED-Download fehlgeschlagen ({e}) -> Naehrungswerte")
    periods = pd.period_range("1997-01", "2024-12", freq="M")
    approx = {
        range(1997,2001):0.050, range(2001,2004):0.020, range(2004,2007):0.040,
        range(2007,2009):0.025, range(2009,2016):0.002, range(2016,2019):0.018,
        range(2019,2021):0.010, range(2021,2023):0.020, range(2023,2025):0.050,
    }
    values = [next((r for yr_r,r in approx.items() if p.year in yr_r), 0.02) for p in periods]
    return pd.Series(values, index=periods, name="TB3MS_approx")


def load_msci_indices() -> pd.DataFrame:
    """
    Laedt MSCI Country Indices aus data/msci_indices.csv.
    USA wird ausgeschlossen (US-Investorperspektive).
    Laenderliste wird dynamisch aus Spalten gelesen.
    """
    print("\n  [2/3] Lade MSCI Country Indices (USD Gross Total Return)...")
    csv_path  = f"{DATA_DIR}msci_indices.csv"
    xlsx_path = f"{DATA_DIR}msci_indices.xlsx"

    if os.path.exists(csv_path):
        df = pd.read_csv(csv_path, parse_dates=["Date"], index_col="Date")
        df.index = df.index.to_period("M")
        print(f"    ok CSV geladen: {df.shape}")
    elif os.path.exists(xlsx_path):
        df = pd.read_excel(xlsx_path, index_col=0, parse_dates=True)
        df.index = pd.DatetimeIndex(df.index).to_period("M")
        print(f"    ok Excel geladen: {df.shape}")
    else:
        raise FileNotFoundError(
            f"Keine MSCI-Datei gefunden. Bitte {csv_path} mit prepare_data.py erzeugen."
        )

    # USA ausschliessen
    df = df.drop(columns=["USA"], errors="ignore")
    df = df.select_dtypes(include="number")
    df = df.dropna(axis=1, how="all")

    # Ab 2000 (Analyseperioden starten 2001-01)
    df = df[df.index >= pd.Period("2000-01", freq="M")]

    print(f"    -> {len(df.columns)} Laender: {list(df.columns)}")
    print(f"    -> Zeitraum: {df.index[0]} - {df.index[-1]}")
    return df


def load_tic_holdings(msci_countries: list) -> pd.DataFrame:
    """
    Laedt TIC SHC Holdings und berechnet prozentuale Anteile.
    Mappt TIC-Spaltennamen auf MSCI-Laendernamen via TIC_NAME_MAP (invertiert).
    """
    print("\n  [3/3] Lade TIC SHC Holdings...")
    path = f"{DATA_DIR}tic_equity_holdings.csv"
    if not os.path.exists(path):
        print(f"    WARN {path} nicht gefunden. TIC-Vergleich wird uebersprungen.")
        return pd.DataFrame()

    df = pd.read_csv(path, index_col="Year")
    df.index = df.index.astype(int)

    # TIC-Namen -> MSCI-Namen (invertiertes Mapping)
    inverse_map = {v: k for k, v in TIC_NAME_MAP.items()}
    df = df.rename(columns=inverse_map)

    available = [c for c in df.columns if c in msci_countries]
    not_found = [c for c in msci_countries if c not in df.columns]
    if not_found:
        print(f"    WARN Keine TIC-Daten fuer: {not_found}")

    df = df[available]
    row_totals = df.sum(axis=1)
    shares = df.div(row_totals, axis=0) * 100
    shares.to_csv(f"{OUTPUT_DIR}tic_shares_pct.csv")

    print(f"    ok TIC geladen: {df.shape} ({df.index[0]}-{df.index[-1]})")
    print(f"    -> {len(available)} Laender mit TIC-Daten")
    return shares


# =============================================================================
# RENDITEN BERECHNEN
# =============================================================================

def compute_returns(msci: pd.DataFrame) -> pd.DataFrame:
    print("\n  Berechne monatliche USD-Renditen...")
    returns = msci.pct_change().dropna()
    returns.to_csv(f"{DATA_DIR}usd_returns_monthly.csv")
    print(f"  -> {len(returns)} Monate, {len(returns.columns)} Laender")
    return returns


def annualized_to_monthly_rf(rf_annual: pd.Series) -> pd.Series:
    """
    Konvertiert annualisierten RF zu monatlichem RF (geometrisch).
    Re-Annualisierung: arithmetisch (x12) fuer Konsistenz mit mean x12.
    Standard in der MVO-Literatur (Markowitz 1952).
    """
    return (1 + rf_annual) ** (1 / 12) - 1


def compute_period_stats(usd_returns: pd.DataFrame, rf_monthly: pd.Series) -> dict:
    """
    Berechnet je Sub-Periode:
    - Mittlere Rendite (arithmetisch x12), Vola (x sqrt(12)), Sharpe
    - Kovarianz- und Korrelationsmatrix
    Laender mit < 24 Beobachtungen werden ausgeschlossen.
    """
    print("\n  Berechne Perioden-Statistiken...")
    if not isinstance(usd_returns.index, pd.PeriodIndex):
        usd_returns.index = pd.DatetimeIndex(usd_returns.index).to_period("M")
    if not isinstance(rf_monthly.index, pd.PeriodIndex):
        rf_monthly.index = pd.DatetimeIndex(rf_monthly.index).to_period("M")

    period_results = {}

    for period_name, (start, end) in PERIODS.items():
        start_p = pd.Period(start[:7], freq="M")
        end_p   = pd.Period(end[:7],   freq="M")
        mask    = (usd_returns.index >= start_p) & (usd_returns.index <= end_p)
        ret     = usd_returns.loc[mask].copy()
        ret     = ret.dropna(axis=1, thresh=24)

        if ret.empty or len(ret) < 12:
            print(f"    WARN {period_name}: zu wenig Daten - uebersprungen.")
            continue

        rf_mask = (rf_monthly.index >= start_p) & (rf_monthly.index <= end_p)
        rf_mean = rf_monthly.loc[rf_mask].mean() if rf_monthly.loc[rf_mask].any() else 0.0

        mean_annual = ret.mean() * 12
        vol_annual  = ret.std()  * np.sqrt(12)
        sharpe      = (mean_annual - rf_mean * 12) / vol_annual
        cov_annual  = ret.cov()  * 12
        corr        = ret.corr()

        period_results[period_name] = {
            "returns":     ret,
            "mean_annual": mean_annual,
            "vol_annual":  vol_annual,
            "sharpe":      sharpe,
            "cov_matrix":  cov_annual,
            "corr_matrix": corr,
            "rf_monthly":  rf_mean,
            "rf_annual":   rf_mean * 12,
            "n_months":    len(ret),
            "countries":   list(ret.columns),
        }

        n = len(ret.columns)
        print(f"\n    {period_name} ({len(ret)} Monate, {n} Laender, rf={rf_mean*12*100:.2f}% p.a.)")
        print(f"    {'Land':<18} {'Rendite':>9} {'Vola':>9} {'Sharpe':>9}")
        print(f"    {'-'*49}")
        for country in sharpe.sort_values(ascending=False).index:
            print(f"    {country:<18} "
                  f"{mean_annual[country]*100:>8.1f}% "
                  f"{vol_annual[country]*100:>8.1f}% "
                  f"{sharpe[country]:>9.3f}")

    pd.DataFrame({d: v["sharpe"]            for d, v in period_results.items()}).to_csv(f"{OUTPUT_DIR}sharpe_ratios_by_period.csv")
    pd.DataFrame({d: v["mean_annual"] * 100 for d, v in period_results.items()}).to_csv(f"{OUTPUT_DIR}mean_returns_by_period.csv")
    pd.DataFrame({d: v["vol_annual"]  * 100 for d, v in period_results.items()}).to_csv(f"{OUTPUT_DIR}volatility_by_period.csv")
    return period_results


# =============================================================================
# PORTFOLIO-OPTIMIERUNG
# =============================================================================

def portfolio_performance(weights, mean, cov):
    ret = np.dot(weights, mean)
    vol = np.sqrt(np.dot(weights, np.dot(cov, weights)))
    return ret, vol

def equal_weight_portfolio(countries: list) -> pd.Series:
    n = len(countries)
    return pd.Series(np.ones(n) / n, index=countries, name="EqualWeight")

def minimum_variance_portfolio(mean: pd.Series, cov: pd.DataFrame,
                                allow_short: bool = False) -> pd.Series:
    n         = len(mean)
    countries = mean.index.tolist()
    cov_m     = cov.loc[countries, countries].values
    bounds    = [(0.0, 1.0)] * n if not allow_short else [(-1.0, 1.0)] * n
    constraints = [{"type": "eq", "fun": lambda w: np.sum(w) - 1}]
    result = minimize(lambda w: np.dot(w, np.dot(cov_m, w)), np.ones(n)/n,
                      method="SLSQP", bounds=bounds, constraints=constraints,
                      options={"maxiter": 2000, "ftol": 1e-12})
    weights = pd.Series(result.x, index=countries, name="MinVariance").clip(lower=0)
    return weights / weights.sum()

def maximum_sharpe_portfolio(mean: pd.Series, cov: pd.DataFrame,
                              rf: float, allow_short: bool = False,
                              n_starts: int = 6) -> pd.Series:
    n         = len(mean)
    countries = mean.index.tolist()
    mu        = mean.values
    cov_m     = cov.loc[countries, countries].values
    bounds    = [(0.0, 1.0)] * n if not allow_short else [(-1.0, 1.0)] * n
    constraints = [{"type": "eq", "fun": lambda w: np.sum(w) - 1}]

    def neg_sharpe(w):
        ret, vol = portfolio_performance(w, mu, cov_m)
        return -(ret - rf) / vol if vol > 1e-10 else 0.0

    np.random.seed(42)
    starts = [np.ones(n)/n, np.eye(n)[np.argmax(mu)]]
    starts += [np.random.dirichlet(np.ones(n)) for _ in range(max(0, n_starts-2))]

    best_result, best_sharpe = None, -np.inf
    for w0 in starts:
        res = minimize(neg_sharpe, w0, method="SLSQP", bounds=bounds,
                       constraints=constraints, options={"maxiter": 3000, "ftol": 1e-12})
        if res.success and -res.fun > best_sharpe:
            best_sharpe = -res.fun
            best_result = res

    if best_result is None:
        return equal_weight_portfolio(countries)
    weights = pd.Series(best_result.x, index=countries, name="MaxSharpe").clip(lower=0)
    return weights / weights.sum()


def optimize_all_periods(period_stats: dict, allow_short: bool = False) -> dict:
    print("\n  Portfolio-Optimierung (Equal Weight, Min Variance, Max Sharpe)...")
    all_results = {}

    for period, stats in period_stats.items():
        n = len(stats["countries"])
        print(f"\n    {period}  [{n} Laender]")
        mean      = stats["mean_annual"]
        cov       = stats["cov_matrix"]
        rf        = stats["rf_annual"]
        countries = mean.index.tolist()

        ew = equal_weight_portfolio(countries)
        mv = minimum_variance_portfolio(mean, cov, allow_short)
        ms = maximum_sharpe_portfolio(mean, cov, rf, allow_short)

        perf_rows = {}
        for name, w in [("EqualWeight", ew), ("MinVariance", mv), ("MaxSharpe", ms)]:
            ret, vol = portfolio_performance(w.values, mean.values, cov.values)
            sr = (ret - rf) / vol if vol > 0 else np.nan
            perf_rows[name] = {
                "Return p.a. (%)": round(ret*100, 2),
                "Vol p.a. (%)":    round(vol*100, 2),
                "Sharpe Ratio":    round(sr, 3),
            }
            print(f"      {name:<15}: Ret={ret*100:5.1f}%  Vol={vol*100:5.1f}%  Sharpe={sr:.3f}")

        top5 = ms[ms > 0.01].sort_values(ascending=False).head(5)
        print(f"      MaxSharpe Top-5: " + ", ".join(f"{c}={v*100:.1f}%" for c,v in top5.items()))

        all_results[period] = {
            "EqualWeight": ew, "MinVariance": mv, "MaxSharpe": ms,
            "performance": pd.DataFrame(perf_rows).T,
        }

    for pt in ["EqualWeight", "MinVariance", "MaxSharpe"]:
        pd.DataFrame({d: v[pt] for d, v in all_results.items()}).mul(100).round(2).to_csv(
            f"{OUTPUT_DIR}weights_{pt}.csv")
    pd.concat({d: v["performance"] for d, v in all_results.items()}).to_csv(
        f"{OUTPUT_DIR}portfolio_performance.csv")
    return all_results


# =============================================================================
# SHAPLEY VALUE DECOMPOSITION
# =============================================================================

def _coalition_sharpe(subset: list, mean: pd.Series, cov: pd.DataFrame, rf: float) -> float:
    if len(subset) == 0: return 0.0
    if len(subset) == 1:
        c = subset[0]
        vol = np.sqrt(cov.loc[c, c])
        return (mean[c] - rf) / vol if vol > 1e-10 else 0.0
    sub_mean = mean[subset]
    sub_cov  = cov.loc[subset, subset]
    w = maximum_sharpe_portfolio(sub_mean, sub_cov, rf, allow_short=False, n_starts=2)
    ret, vol = portfolio_performance(w.values, sub_mean.values, sub_cov.values)
    return (ret - rf) / vol if vol > 1e-10 else 0.0


def shapley_exact(mean: pd.Series, cov: pd.DataFrame, rf: float) -> pd.Series:
    """Exakte Shapley-Berechnung (2^N). Nur fuer N <= SHAPLEY_EXACT_LIMIT."""
    countries = mean.index.tolist()
    n = len(countries)
    shapley = {c: 0.0 for c in countries}
    for country in countries:
        others = [c for c in countries if c != country]
        for size in range(n):
            weight = factorial(size) * factorial(n-size-1) / factorial(n)
            for subset in combinations(others, size):
                sl = list(subset)
                shapley[country] += weight * (
                    _coalition_sharpe(sl + [country], mean, cov, rf) -
                    _coalition_sharpe(sl,             mean, cov, rf)
                )
    return pd.Series(shapley, name="Shapley")


def shapley_monte_carlo(mean: pd.Series, cov: pd.DataFrame, rf: float,
                        n_samples: int = SHAPLEY_MC_SAMPLES, seed: int = 42) -> pd.Series:
    """
    Monte-Carlo-Approximation der Shapley Values.
    Referenz: Castro et al. (2009), Computers & Operations Research, 36(5), 1726-1730.
    """
    countries = mean.index.tolist()
    n = len(countries)
    shapley = np.zeros(n)
    rng = np.random.default_rng(seed)

    for _ in range(n_samples):
        perm = rng.permutation(n)
        ordered = [countries[i] for i in perm]
        coalition: list = []
        v_prev = 0.0
        for country in ordered:
            coalition.append(country)
            v_new = _coalition_sharpe(coalition, mean, cov, rf)
            shapley[countries.index(country)] += v_new - v_prev
            v_prev = v_new

    shapley /= n_samples
    return pd.Series(shapley, index=countries, name="Shapley")


def shapley_value_decomposition(mean: pd.Series, cov: pd.DataFrame, rf: float) -> pd.Series:
    n = len(mean)
    if n <= SHAPLEY_EXACT_LIMIT:
        print(f"      Exakte Shapley (N={n}, 2^N={2**n} Koalitionen)...")
        return shapley_exact(mean, cov, rf)
    else:
        print(f"      Monte-Carlo-Shapley (N={n}, {SHAPLEY_MC_SAMPLES} Samples; "
              f"exakt waere 2^{n}={2**n:.1e})...")
        return shapley_monte_carlo(mean, cov, rf)


def compute_shapley_all_periods(period_stats: dict) -> dict:
    print("\n  Shapley Value Decomposition...")
    shapley_results = {}
    for period, stats in period_stats.items():
        print(f"\n    {period}")
        sv = shapley_value_decomposition(stats["mean_annual"], stats["cov_matrix"], stats["rf_annual"])
        shapley_results[period] = sv
        print(f"    {'Land':<18} {'Shapley':>12} {'Anteil':>10}")
        print(f"    {'-'*42}")
        total = sv.sum()
        for country, val in sv.sort_values(ascending=False).head(15).items():
            share = val/total*100 if total != 0 else 0
            print(f"    {country:<18} {val:>12.4f} {share:>9.1f}%")
        if len(sv) > 15:
            print(f"    ... ({len(sv)-15} weitere Laender)")
        print(f"    {'GESAMT':<18} {total:>12.4f}")

    pd.DataFrame(shapley_results).to_csv(f"{OUTPUT_DIR}shapley_values.csv")
    return shapley_results


# =============================================================================
# VISUALISIERUNGEN
# =============================================================================

def plot_correlation_heatmaps(period_stats: dict):
    print("\n  [1/7] Korrelations-Heatmaps...")
    periods = list(period_stats.keys())
    n_max   = max(len(v["countries"]) for v in period_stats.values())
    ann_fs  = max(4, 9 - n_max//5)
    tick_fs = max(5, 8 - n_max//6)
    fig_w   = max(8, min(20, n_max * 0.55))
    ncols   = min(2, len(periods))
    nrows   = int(np.ceil(len(periods)/ncols))

    fig, axes = plt.subplots(nrows, ncols, figsize=(fig_w*ncols, fig_w*0.85*nrows))
    axes = np.array(axes).flatten() if hasattr(axes, "flatten") else [axes]

    for i, period in enumerate(periods):
        corr = period_stats[period]["corr_matrix"]
        mask = np.triu(np.ones_like(corr, dtype=bool), k=1)
        sns.heatmap(corr, ax=axes[i], mask=mask, annot=(n_max<=30), fmt=".2f",
                    cmap="RdYlGn_r", vmin=-1, vmax=1, square=True,
                    linewidths=0.3, cbar=(i==0), annot_kws={"size": ann_fs})
        axes[i].set_title(period, fontweight="bold")
        axes[i].tick_params(axis="x", rotation=45, labelsize=tick_fs)
        axes[i].tick_params(axis="y", rotation=0,  labelsize=tick_fs)

    for j in range(i+1, len(axes)):
        axes[j].set_visible(False)

    fig.suptitle("Correlation Matrices of USD Returns by Sub-Period",
                 fontsize=14, fontweight="bold", y=1.01)
    plt.tight_layout()
    path = f"{OUTPUT_DIR}fig1_correlation_heatmaps.pdf"
    plt.savefig(path, bbox_inches="tight"); plt.close()
    print(f"    -> {path}")


def plot_optimal_weights(optimization_results: dict, portfolio_type: str = "MaxSharpe"):
    print(f"\n  [2/7] Gewichts-Barchart ({portfolio_type})...")
    weights_df = pd.DataFrame(
        {d: v[portfolio_type] for d, v in optimization_results.items()}
    ).T * 100
    nonzero    = weights_df.columns[(weights_df > 0.5).any()]
    weights_df = weights_df[nonzero]
    all_c      = list(weights_df.columns)

    fig, ax = plt.subplots(figsize=(max(10, len(optimization_results)*4), 6))
    bottom  = np.zeros(len(weights_df))
    x       = np.arange(len(weights_df))

    for country in weights_df.columns:
        color  = get_country_color(country, all_c)
        values = weights_df[country].values
        bars   = ax.bar(x, values, bottom=bottom, label=country, color=color,
                        width=0.6, edgecolor="white")
        bottom += values
        for rect, val, bot in zip(bars, values, bottom - values):
            if val > 3:
                ax.text(rect.get_x()+rect.get_width()/2, bot+val/2,
                        f"{val:.0f}%", ha="center", va="center",
                        fontsize=8, color="white", fontweight="bold")

    ax.set_xticks(x); ax.set_xticklabels(weights_df.index, fontsize=11)
    ax.set_ylabel("Portfolio Weight (%)"); ax.set_xlabel("Sub-Period")
    ax.yaxis.set_major_formatter(mtick.PercentFormatter())
    ax.set_ylim(0, 105)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5,-0.14),
              ncol=min(len(all_c),8), frameon=False, fontsize=8)
    titles = {"MaxSharpe":"Maximum Sharpe Ratio (Main Model)",
              "MinVariance":"Minimum Variance","EqualWeight":"Equal Weight (Benchmark)"}
    ax.set_title(f"Optimal Country Weights by Sub-Period: {titles.get(portfolio_type,portfolio_type)}",
                 fontweight="bold")
    plt.tight_layout()
    path = f"{OUTPUT_DIR}fig2_weights_{portfolio_type}.pdf"
    plt.savefig(path, bbox_inches="tight"); plt.close()
    print(f"    -> {path}")


def plot_sharpe_heatmap(period_stats: dict):
    print("\n  [3/7] Sharpe-Ratio-Heatmap...")
    sharpe_df = pd.DataFrame({d: v["sharpe"] for d, v in period_stats.items()})
    if len(sharpe_df) > 25:
        sharpe_df = sharpe_df.loc[sharpe_df.abs().mean(axis=1).nlargest(25).index]
        sfx = " (Top 25)"
    else:
        sfx = ""
    h = max(6, len(sharpe_df)*0.35)
    fig, ax = plt.subplots(figsize=(10, h))
    sns.heatmap(sharpe_df, ax=ax, annot=True, fmt=".2f", cmap="RdYlGn",
                center=0, linewidths=0.5, cbar_kws={"label":"Sharpe Ratio"})
    ax.set_title(f"Sharpe Ratios by Country and Sub-Period (USD Returns){sfx}", fontweight="bold")
    ax.tick_params(axis="x", rotation=45); ax.tick_params(axis="y", rotation=0, labelsize=9)
    plt.tight_layout()
    path = f"{OUTPUT_DIR}fig3_sharpe_heatmap.pdf"
    plt.savefig(path, bbox_inches="tight"); plt.close()
    print(f"    -> {path}")


def plot_efficient_frontiers(period_stats: dict):
    print("\n  [4/7] Efficient Frontiers...")
    periods = list(period_stats.keys())
    ncols   = min(2, len(periods))
    nrows   = int(np.ceil(len(periods)/ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(9*ncols, 6*nrows))
    axes = np.array(axes).flatten() if hasattr(axes, "flatten") else [axes]

    for ax, period in zip(axes, periods):
        stats     = period_stats[period]
        mean      = stats["mean_annual"].values
        cov       = stats["cov_matrix"].values
        countries = stats["mean_annual"].index.tolist()
        rf        = stats["rf_annual"]
        n         = len(countries)
        np.random.seed(42)
        sim_rets, sim_vols = [], []
        for _ in range(min(5000, max(2000, n*80))):
            w = np.random.dirichlet(np.ones(n))
            sim_rets.append(np.dot(w, mean)*100)
            sim_vols.append(np.sqrt(np.dot(w, np.dot(cov, w)))*100)
        sc = ax.scatter(sim_vols, sim_rets,
                        c=(np.array(sim_rets)-rf*100)/np.array(sim_vols),
                        cmap="viridis", alpha=0.25, s=4)
        plt.colorbar(sc, ax=ax, label="Sharpe Ratio")
        top15 = np.argsort((mean-rf)/np.sqrt(np.diag(cov)))[::-1][:15]
        for i in top15:
            ax.scatter(np.sqrt(cov[i,i])*100, mean[i]*100,
                       color=get_country_color(countries[i], countries),
                       s=60, zorder=5, edgecolors="black", linewidths=0.5)
            ax.annotate(countries[i], (np.sqrt(cov[i,i])*100, mean[i]*100),
                        textcoords="offset points", xytext=(5,3), fontsize=7)
        ax.set_xlabel("Annualized Volatility (%)")
        ax.set_ylabel("Annualized Return (%)")
        ax.set_title(f"Efficient Frontier - {period}  ({n} Laender)", fontweight="bold")
        ax.grid(True, alpha=0.3)

    for j in range(len(periods), len(axes)):
        axes[j].set_visible(False)
    fig.suptitle("Efficient Frontiers by Sub-Period (USD, No Short-Selling)",
                 fontsize=14, fontweight="bold", y=1.01)
    plt.tight_layout()
    path = f"{OUTPUT_DIR}fig4_efficient_frontiers_all.pdf"
    plt.savefig(path, bbox_inches="tight"); plt.close()
    print(f"    -> {path}")


def plot_shapley_values(shapley_results: dict):
    print("\n  [5/7] Shapley Value Plots...")
    periods = list(shapley_results.keys())
    ncols   = min(2, len(periods))
    nrows   = int(np.ceil(len(periods)/ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(10*ncols, 6*nrows))
    axes = np.array(axes).flatten() if hasattr(axes, "flatten") else [axes]

    for ax, period in zip(axes, periods):
        sv_full = shapley_results[period]
        top20   = sv_full.abs().nlargest(20).index
        sv      = sv_full[top20].sort_values(ascending=False)
        all_c   = list(sv_full.index)
        colors  = [get_country_color(c, all_c) for c in sv.index]
        bars    = ax.bar(sv.index, sv.values, color=colors, edgecolor="white")
        for bar, val in zip(bars, sv.values):
            ax.text(bar.get_x()+bar.get_width()/2,
                    bar.get_height()+abs(sv.max())*0.01,
                    f"{val:.3f}", ha="center", va="bottom", fontsize=7)
        ax.axhline(0, color="black", linewidth=0.5)
        sfx = f" (Top {len(sv)}/{len(sv_full)})" if len(sv_full) > 20 else ""
        ax.set_title(f"Shapley Values - {period}{sfx}", fontweight="bold")
        ax.set_ylabel("Shapley Value (contribution to Sharpe Ratio)")
        ax.tick_params(axis="x", rotation=45, labelsize=8)

    for j in range(len(periods), len(axes)):
        axes[j].set_visible(False)
    fig.suptitle("Shapley Value Decomposition of Portfolio Sharpe Ratio by Sub-Period",
                 fontsize=14, fontweight="bold", y=1.01)
    plt.tight_layout()
    path = f"{OUTPUT_DIR}fig5_shapley_values.pdf"
    plt.savefig(path, bbox_inches="tight"); plt.close()
    print(f"    -> {path}")


def plot_actual_vs_optimal(optimization_results: dict, tic_shares: pd.DataFrame):
    print("\n  [6/7] Actual vs. Optimal (TIC vs. MaxSharpe)...")
    if tic_shares.empty:
        print("    WARN Keine TIC-Daten - Grafik uebersprungen.")
        return

    periods = list(optimization_results.keys())
    fig, axes = plt.subplots(1, len(periods), figsize=(5.5*len(periods), 6), sharey=False)
    if len(periods) == 1:
        axes = [axes]

    for ax, period in zip(axes, periods):
        full_weights = optimization_results[period]["MaxSharpe"]
        start_yr = int(period[:4]); end_yr = int(period[-4:])
        years    = [y for y in tic_shares.index if start_yr <= y <= end_yr]
        tic_p    = tic_shares.loc[years].mean() if years else pd.Series(dtype=float)
        common   = list(set(full_weights.index) & set(tic_p.index))
        if not common:
            ax.set_title(f"{period}\n(kein Overlap)"); continue

        opt     = full_weights.reindex(common).fillna(0)
        opt_sum = opt.sum()
        opt_pct = (opt/opt_sum*100) if opt_sum > 0 else opt*0
        tic_pct = tic_p.reindex(common).fillna(0)

        combined = pd.DataFrame({"opt": opt_pct, "tic": tic_pct})
        combined["maxv"] = combined.max(axis=1)
        top15 = combined.nlargest(15, "maxv").index.tolist()
        combined = combined.loc[top15]

        x = np.arange(len(top15)); w = 0.38
        ax.bar(x-w/2, combined["opt"].values, w, label="Optimal (MaxSharpe)",
               color="#1f77b4", alpha=0.88, edgecolor="white")
        ax.bar(x+w/2, combined["tic"].values, w, label="Actual (TIC SHC)",
               color="#ff7f0e", alpha=0.88, edgecolor="white")
        ax.set_xticks(x)
        ax.set_xticklabels(top15, rotation=45, ha="right", fontsize=8)
        ax.set_title(f"{period}\n(Top 15 von {len(common)} Laendern)", fontweight="bold")
        ax.yaxis.set_major_formatter(mtick.PercentFormatter())
        ax.set_ylabel("Allocation (% of foreign equity)")

    axes[0].legend(fontsize=9)
    fig.suptitle("Actual U.S. Holdings (TIC SHC) vs. Optimal Portfolio Weights by Sub-Period",
                 fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    path = f"{OUTPUT_DIR}fig6_actual_vs_optimal.pdf"
    plt.savefig(path, bbox_inches="tight"); plt.close()
    print(f"    -> {path}")


def plot_performance_comparison(optimization_results: dict):
    print("\n  [7/7] Performance-Vergleich...")
    periods    = list(optimization_results.keys())
    strategies = ["EqualWeight", "MinVariance", "MaxSharpe"]
    colors_s   = ["#aec7e8", "#ffbb78", "#1f77b4"]
    sharpes    = {s: [] for s in strategies}
    for period in periods:
        perf = optimization_results[period]["performance"]
        for s in strategies:
            sharpes[s].append(perf.loc[s,"Sharpe Ratio"] if s in perf.index else np.nan)

    x = np.arange(len(periods)); width = 0.25
    fig, ax = plt.subplots(figsize=(10, 5))
    for i, (s, color) in enumerate(zip(strategies, colors_s)):
        bars = ax.bar(x+(i-1)*width, sharpes[s], width, label=s,
                      color=color, edgecolor="white")
        for bar, val in zip(bars, sharpes[s]):
            if not np.isnan(val):
                ax.text(bar.get_x()+bar.get_width()/2, bar.get_height()+0.01,
                        f"{val:.2f}", ha="center", va="bottom", fontsize=8)
    ax.set_xticks(x); ax.set_xticklabels(periods, fontsize=11)
    ax.set_ylabel("Sharpe Ratio")
    ax.set_title("Portfolio Performance Comparison by Sub-Period", fontweight="bold")
    ax.legend(); ax.axhline(0, color="black", linewidth=0.5); ax.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    path = f"{OUTPUT_DIR}fig7_performance_comparison.pdf"
    plt.savefig(path, bbox_inches="tight"); plt.close()
    print(f"    -> {path}")


# =============================================================================
# ROBUSTNESS CHECKS
# =============================================================================

def robustness_check_exclude_em(period_stats: dict):
    """Robustness Check: Nur Developed Markets (alle EM ausgeschlossen)."""
    print("\n  Robustness Check 1: Nur Developed Markets (EM excluded)...")
    results = {}
    for period, stats in period_stats.items():
        all_c = stats["mean_annual"].index.tolist()
        dm    = [c for c in all_c if classify_country(c) in ("DM","Unknown")]
        em    = [c for c in all_c if classify_country(c) == "EM"]
        if not dm:
            print(f"    WARN {period}: keine DM - uebersprungen."); continue
        mean = stats["mean_annual"][dm]
        cov  = stats["cov_matrix"].loc[dm, dm]
        rf   = stats["rf_annual"]
        w    = maximum_sharpe_portfolio(mean, cov, rf)
        ret, vol = portfolio_performance(w.values, mean.values, cov.values)
        sr   = (ret-rf)/vol if vol > 0 else np.nan
        results[period] = {"Sharpe (DM only)": round(sr,3), "n_DM": len(dm),
                           "n_EM_excluded": len(em),
                           **{c: round(wt*100,1) for c,wt in zip(dm, w.values)}}
        print(f"    {period}: Sharpe={sr:.3f}  DM={len(dm)}  EM excluded={len(em)}")
    pd.DataFrame(results).T.to_csv(f"{OUTPUT_DIR}robustness_exclude_em.csv")
    print(f"    -> {OUTPUT_DIR}robustness_exclude_em.csv")
    return results


def robustness_check_rf_sensitivity(period_stats: dict):
    """Robustness Check: RF-Rate Sensitivitaet (0%, 2.5%, actual)."""
    print("\n  Robustness Check 2: RF-Rate Sensitivitaet...")
    rf_scenarios = {"RF = 0%": 0.0, "RF = 2.5% p.a.": 0.025, "RF = actual": None}
    results = {}
    for scenario, rf_val in rf_scenarios.items():
        results[scenario] = {}
        for period, stats in period_stats.items():
            rf   = stats["rf_annual"] if rf_val is None else rf_val
            mean = stats["mean_annual"]; cov = stats["cov_matrix"]
            w    = maximum_sharpe_portfolio(mean, cov, rf)
            ret, vol = portfolio_performance(w.values, mean.values, cov.values)
            sr   = (ret-rf)/vol if vol > 0 else np.nan
            results[scenario][period] = round(sr, 3)
            print(f"    {period} ({scenario}): Sharpe = {sr:.3f}")
    pd.DataFrame(results).to_csv(f"{OUTPUT_DIR}robustness_rf_sensitivity.csv")
    print(f"    -> {OUTPUT_DIR}robustness_rf_sensitivity.csv")
    return results


def robustness_check_exclude_single_em(period_stats: dict):
    """Robustness Check: Ausschluss einzelner grosser EM-Laender."""
    print("\n  Robustness Check 3: Ausschluss einzelner EM-Laender...")
    results = {}
    for period, stats in period_stats.items():
        all_c = stats["mean_annual"].index.tolist()
        em_c  = [c for c in all_c if classify_country(c) == "EM"]
        top_em = stats["sharpe"].reindex(em_c).dropna().nlargest(min(5, len(em_c))).index.tolist()
        results[period] = {}
        for drop in top_em:
            remaining = [c for c in all_c if c != drop]
            mean = stats["mean_annual"][remaining]
            cov  = stats["cov_matrix"].loc[remaining, remaining]
            rf   = stats["rf_annual"]
            w    = maximum_sharpe_portfolio(mean, cov, rf)
            ret, vol = portfolio_performance(w.values, mean.values, cov.values)
            sr   = (ret-rf)/vol if vol > 0 else np.nan
            results[period][f"Excl. {drop}"] = round(sr, 3)
            print(f"    {period} (excl. {drop}): Sharpe = {sr:.3f}")
    pd.DataFrame(results).T.to_csv(f"{OUTPUT_DIR}robustness_exclude_single_em.csv")
    print(f"    -> {OUTPUT_DIR}robustness_exclude_single_em.csv")
    return results


# =============================================================================
# MAIN
# =============================================================================

def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("\n" + "="*65)
    print("  BACHELORARBEIT: INTERNATIONALE PORTFOLIOALLOKATION")
    print("  US-Perspektive | MVO + Shapley | Vollstaendiges MSCI-Universum")
    print("="*65)

    print("\n> SCHRITT 1/6: Daten laden")
    print("-"*65)
    rf        = load_risk_free_rate()
    msci      = load_msci_indices()
    countries = list(msci.columns)
    tic       = load_tic_holdings(countries)

    n  = len(countries)
    dm = [c for c in countries if classify_country(c) == "DM"]
    em = [c for c in countries if classify_country(c) == "EM"]
    print(f"\n  -> Universum: {n} Laender  ({len(dm)} DM, {len(em)} EM)")
    if n > SHAPLEY_EXACT_LIMIT:
        print(f"  -> N={n} > {SHAPLEY_EXACT_LIMIT}: Shapley via Monte Carlo ({SHAPLEY_MC_SAMPLES} Samples)")

    print("\n> SCHRITT 2/6: USD-Renditen & Perioden-Statistiken")
    print("-"*65)
    usd_returns  = compute_returns(msci)
    rf_monthly   = annualized_to_monthly_rf(rf)
    period_stats = compute_period_stats(usd_returns, rf_monthly)
    with open(f"{OUTPUT_DIR}period_stats.pkl", "wb") as f:
        pickle.dump(period_stats, f)

    print("\n> SCHRITT 3/6: Portfolio-Optimierung (EW / MinVar / MaxSharpe)")
    print("-"*65)
    opt_results = optimize_all_periods(period_stats, allow_short=ALLOW_SHORT_SELLING)
    with open(f"{OUTPUT_DIR}optimization_results.pkl", "wb") as f:
        pickle.dump(opt_results, f)

    print("\n> SCHRITT 4/6: Shapley Value Decomposition")
    print("-"*65)
    shapley_results = compute_shapley_all_periods(period_stats)
    with open(f"{OUTPUT_DIR}shapley_results.pkl", "wb") as f:
        pickle.dump(shapley_results, f)

    print("\n> SCHRITT 5/6: Grafiken erstellen")
    print("-"*65)
    plot_correlation_heatmaps(period_stats)
    plot_optimal_weights(opt_results, "MaxSharpe")
    plot_optimal_weights(opt_results, "MinVariance")
    plot_optimal_weights(opt_results, "EqualWeight")
    plot_sharpe_heatmap(period_stats)
    plot_efficient_frontiers(period_stats)
    plot_shapley_values(shapley_results)
    plot_actual_vs_optimal(opt_results, tic)
    plot_performance_comparison(opt_results)

    print("\n> SCHRITT 6/6: Robustness Checks")
    print("-"*65)
    robustness_check_exclude_em(period_stats)
    robustness_check_rf_sensitivity(period_stats)
    robustness_check_exclude_single_em(period_stats)

    print("\n" + "="*65)
    print("  ANALYSE ABGESCHLOSSEN")
    print(f"  -> Alle Ergebnisse in: {OUTPUT_DIR}")
    print(f"  -> Universum: {n} Laender ({len(dm)} DM + {len(em)} EM, USA excluded)")
    print()
    print("  Wichtigste Output-Dateien:")
    print(f"    {OUTPUT_DIR}weights_MaxSharpe.csv")
    print(f"    {OUTPUT_DIR}shapley_values.csv")
    print(f"    {OUTPUT_DIR}sharpe_ratios_by_period.csv")
    print(f"    {OUTPUT_DIR}fig2_weights_MaxSharpe.pdf")
    print(f"    {OUTPUT_DIR}fig5_shapley_values.pdf")
    print(f"    {OUTPUT_DIR}fig6_actual_vs_optimal.pdf")
    print()
    print("  Robustness Checks:")
    print(f"    {OUTPUT_DIR}robustness_exclude_em.csv")
    print(f"    {OUTPUT_DIR}robustness_exclude_single_em.csv")
    print(f"    {OUTPUT_DIR}robustness_rf_sensitivity.csv")
    print("="*65)


if __name__ == "__main__":
    main()
