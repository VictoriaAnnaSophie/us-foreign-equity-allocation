"""
deviation_analysis.py
────────────────────────────────────────────────────────────────
Before running:
  pip install statsmodels scipy matplotlib requests

Files needed in the same folder:
  weights_MaxSharpe.csv
  tic_shares_pct.csv
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import statsmodels.api as sm
from scipy import stats
import requests
import warnings
warnings.filterwarnings('ignore')

plt.rcParams.update({
    'font.family': 'sans-serif',
    'font.size':   11,
    'axes.spines.top':   False,
    'axes.spines.right': False,
})

SUB_PERIODS = {
    '2001-2009': (2001, 2009),
    '2010-2019': (2010, 2019),
    '2020-2024': (2020, 2024),
}

EM_COUNTRIES = {
    'Brazil', 'Chile', 'China', 'Colombia', 'Czech', 'Egypt',
    'Greece', 'Hungary', 'India', 'Indonesia', 'Korea', 'Malaysia',
    'Mexico', 'Peru', 'Philippines', 'Poland', 'SouthAfrica',
    'Taiwan', 'Thailand', 'Turkey',
}

# World Bank ISO code → your CSV country name
WB_ISO_TO_MSCI = {
    'AUS': 'Australia',   'AUT': 'Austria',      'BEL': 'Belgium',
    'BRA': 'Brazil',      'CAN': 'Canada',        'CHL': 'Chile',
    'CHN': 'China',       'COL': 'Colombia',      'CZE': 'Czech',
    'DNK': 'Denmark',     'EGY': 'Egypt',         'FIN': 'Finland',
    'FRA': 'France',      'DEU': 'Germany',       'GRC': 'Greece',
    'HKG': 'HongKong',    'HUN': 'Hungary',       'IND': 'India',
    'IDN': 'Indonesia',   'IRL': 'Ireland',       'ISR': 'Israel',
    'ITA': 'Italy',       'JPN': 'Japan',         'KOR': 'Korea',
    'MYS': 'Malaysia',    'MEX': 'Mexico',        'NLD': 'Netherlands',
    'NZL': 'NewZealand',  'NOR': 'Norway',        'PER': 'Peru',
    'PHL': 'Philippines', 'POL': 'Poland',        'PRT': 'Portugal',
    'SGP': 'Singapore',   'ZAF': 'SouthAfrica',   'ESP': 'Spain',
    'SWE': 'Sweden',      'CHE': 'Switzerland',   'THA': 'Thailand',
    'TUR': 'Turkey',      'GBR': 'UK',
}

# ════════════════════════════════════════════════════════════════
# SECTION 1 — LOAD MVO WEIGHTS
# ════════════════════════════════════════════════════════════════

print("Loading weights_MaxSharpe.csv...")
mvo = pd.read_csv('weights_MaxSharpe.csv', index_col=0)
mvo = mvo / 100
print(f"  {len(mvo)} countries loaded")

# ════════════════════════════════════════════════════════════════
# SECTION 2 — LOAD AND AGGREGATE TIC WEIGHTS
# ════════════════════════════════════════════════════════════════

print("Loading tic_shares_pct.csv...")
tic_raw = pd.read_csv('tic_shares_pct.csv', index_col='Year')
tic_raw = tic_raw / 100

tic_avg = pd.DataFrame({
    period: tic_raw.loc[start:end].mean()
    for period, (start, end) in SUB_PERIODS.items()
})
tic_avg.index.name = 'Country'
print(f"  TIC aggregated for {len(tic_avg)} countries")

# ════════════════════════════════════════════════════════════════
# SECTION 3 — DOWNLOAD MARKET CAP FROM WORLD BANK REST API
# ════════════════════════════════════════════════════════════════
# CHANGED: replaced period_avg_bn with build_mcap_with_imputation.
# Fallback rule: if no data exists within the sub-period, the closest
# available year across the full downloaded series is used instead.
# A diagnostic table is printed before proceeding.
# ════════════════════════════════════════════════════════════════

print("Downloading market cap from World Bank API...")

def fetch_wb_marketcap(iso_codes):
    """Downloads CM.MKT.LCAP.CD via World Bank REST API, returns DataFrame."""
    iso_str = ';'.join(iso_codes)
    url = (f"https://api.worldbank.org/v2/country/{iso_str}"
           f"/indicator/CM.MKT.LCAP.CD"
           f"?date=2001:2024&format=json&per_page=2000")
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    payload = resp.json()
    if len(payload) < 2:
        raise ValueError("Unexpected World Bank API response.")
    records = []
    for item in payload[1]:
        if item['value'] is not None:
            records.append({
                'iso':        item['countryiso3code'],
                'year':       int(item['date']),
                'market_cap': float(item['value']),
            })
    df = pd.DataFrame(records)
    df['Country'] = df['iso'].map(WB_ISO_TO_MSCI)
    df = df.dropna(subset=['Country'])
    return df.pivot_table(index='Country', columns='year', values='market_cap')

iso_codes_map = WB_ISO_TO_MSCI
raw = fetch_wb_marketcap(list(WB_ISO_TO_MSCI.keys()))

# Taiwan: not in World Bank — from Taiwan Stock Exchange (USD)
taiwan = {
    2001: 292e9, 2002: 261e9, 2003: 379e9, 2004: 441e9, 2005: 476e9,
    2006: 595e9, 2007: 665e9, 2008: 357e9, 2009: 657e9, 2010: 817e9,
    2011: 633e9, 2012: 728e9, 2013: 833e9, 2014: 862e9, 2015: 748e9,
    2016: 825e9, 2017:1002e9, 2018: 848e9, 2019:1079e9, 2020:1441e9,
    2021:2178e9, 2022:1448e9, 2023:1896e9, 2024:2200e9,
}
raw.loc['Taiwan'] = pd.Series(taiwan)

# CHANGED: new function — replaces period_avg_bn
def build_mcap_with_imputation(raw_df, sub_periods):
    """
    For each sub-period, compute average market cap (USD billions).

    Imputation rule (applied per country per period):
      Primary  : mean of non-NaN values within the sub-period.
      Fallback : if no in-period data, use the single year with
                 available data closest to the sub-period midpoint.
      If no data exists anywhere for a country, it remains NaN.

    Returns
    -------
    mcap : pd.DataFrame  (countries × periods, USD billions)
    log  : dict          period → list of (country, note) for imputed obs
    """
    all_years = sorted([c for c in raw_df.columns
                        if isinstance(c, (int, np.integer))])
    result = {}
    imputation_log = {}

    for period, (start, end) in sub_periods.items():
        in_period = [y for y in all_years if start <= y <= end]

        primary = raw_df[in_period].mean(axis=1) if in_period \
                  else pd.Series(np.nan, index=raw_df.index)

        fallback_vals = primary.copy()
        imputed = []
        midpoint = (start + end) / 2.0

        for country in primary[primary.isna()].index:
            available = raw_df.loc[country].dropna()
            if len(available) == 0:
                imputed.append((country, 'no data available — remains NaN'))
                continue
            closest = available.index[
                np.argmin(np.abs(np.array(available.index, dtype=float) - midpoint))
            ]
            fallback_vals[country] = available[closest]
            imputed.append((country, f'fallback: year {closest}'))

        result[period] = fallback_vals / 1e9   # USD billions
        imputation_log[period] = imputed

    return pd.DataFrame(result), imputation_log


# CHANGED: new function — prints diagnostic table before proceeding
def print_mcap_diagnostic(raw_df, mcap_df, universe, sub_periods, imp_log):
    all_years = sorted([c for c in raw_df.columns
                        if isinstance(c, (int, np.integer))])
    print("\n" + "="*72)
    print("MARKET CAP DIAGNOSTIC")
    print(f"{'Period':<12} {'Universe':>10} {'Raw (in-period)':>16} "
          f"{'After imputation':>17} {'Still missing':>14}")
    print("-"*72)
    for period, (start, end) in sub_periods.items():
        in_period = [y for y in all_years if start <= y <= end]
        n_universe = len(universe)
        n_raw = (raw_df.reindex(universe)[in_period]
                 .notna().any(axis=1).sum()) if in_period else 0
        col = mcap_df[period].reindex(universe)
        n_after = col.notna().sum()
        still_missing = col[col.isna()].index.tolist()
        missing_str = ', '.join(still_missing) if still_missing else 'none'
        print(f"{period:<12} {n_universe:>10} {n_raw:>16} {n_after:>17} "
              f"{missing_str}")
        for country, note in imp_log.get(period, []):
            if 'fallback' in note:
                print(f"    Imputed: {country} ({note})")
    print("="*72 + "\n")


mcap, imp_log = build_mcap_with_imputation(raw, SUB_PERIODS)
mcap.index.name = 'Country'

# Base universe: intersection of MVO and TIC only (not mcap, to avoid
# silently dropping countries that still have NaN after imputation)
# CHANGED: moved intersection here before diagnostic so we can report
# against the correct universe
base_universe = mvo.index.intersection(tic_avg.index)

print_mcap_diagnostic(raw, mcap, base_universe, SUB_PERIODS, imp_log)

mcap.to_csv('marketcap_clean.csv')
print(f"  Market cap saved: marketcap_clean.csv")

# ════════════════════════════════════════════════════════════════
# SECTION 4 — BENCHMARK WEIGHTS FROM MARKET CAP
# ════════════════════════════════════════════════════════════════

bench = mcap.div(mcap.sum(axis=0), axis=1)

# ════════════════════════════════════════════════════════════════
# SECTION 5 — BUILD PANEL
# ════════════════════════════════════════════════════════════════
# CHANGED: use base_universe (mvo ∩ tic) instead of also intersecting
# with mcap index, so imputed countries are not excluded at this stage.
# Countries truly missing mcap after imputation will have NaN in log_mcap
# and will be reported explicitly by the diagnostic above.
# ════════════════════════════════════════════════════════════════

countries = base_universe
print(f"  Panel universe: {len(countries)} countries")

panel_list = []
for period in SUB_PERIODS:
    df = pd.DataFrame(index=countries)
    df['mvo']       = mvo.loc[countries, period]
    df['tic']       = tic_avg.loc[countries, period]
    df['mcap']      = mcap.reindex(countries)[period]          # CHANGED: reindex
    df['bench']     = bench.reindex(countries)[period]         # CHANGED: reindex
    df['is_em']     = df.index.isin(EM_COUNTRIES).astype(int)
    df['deviation'] = df['tic'] - df['mvo']
    df['log_mcap']  = np.log(df['mcap'].clip(lower=1))
    df['period']    = period
    panel_list.append(df)

panel = pd.concat(panel_list)
panel.index.name = 'Country'

# ════════════════════════════════════════════════════════════════
# SECTION 6 — CORRELATION TABLE
# ════════════════════════════════════════════════════════════════

def stars(p):
    return '***' if p < 0.01 else '**' if p < 0.05 else '*' if p < 0.1 else ''

print("\n" + "="*60)
print("CORRELATION: Deviation vs. explanatory variables")
print("="*60)

corr_rows = []
for period in SUB_PERIODS:
    sub = panel[panel['period'] == period].dropna()
    row = {'Period': period, 'N': len(sub)}          # CHANGED: add N
    for label, col in [
        ('log(Market cap)', 'log_mcap'),
        ('Benchmark weight','bench'),
        ('EM dummy',        'is_em'),
        ('MVO weight',      'mvo'),
    ]:
        r, p = stats.pearsonr(sub[col], sub['deviation'])
        row[label] = f"{r:+.2f}{stars(p)}"
    corr_rows.append(row)

corr_table = pd.DataFrame(corr_rows).set_index('Period')
corr_table.to_csv('correlation_table.csv')
print(corr_table.to_string())
print("*** p<0.01  ** p<0.05  * p<0.10")

# ════════════════════════════════════════════════════════════════
# SECTION 7 — OLS REGRESSION
# ════════════════════════════════════════════════════════════════

print("\n" + "="*60)
print("OLS: Deviation ~ log(MarketCap) + Benchmark + EM dummy")
print("="*60)

reg_rows = []
with open('regression_results.txt', 'w') as f:
    for period in SUB_PERIODS:
        sub = panel[panel['period'] == period].dropna()
        X   = sm.add_constant(sub[['log_mcap', 'bench', 'is_em']])
        mdl = sm.OLS(sub['deviation'], X).fit(cov_type='HC3')

        f.write(f"\n{'='*60}\nPeriod: {period}\n{'='*60}\n")
        f.write(mdl.summary().as_text() + "\n")

        print(f"\nPeriod: {period}  |  N={len(sub)}  |  R²={mdl.rsquared:.2f}")
        for var, label in [('log_mcap', 'log(MarketCap)'),
                           ('bench',    'Benchmark weight'),
                           ('is_em',    'EM dummy')]:
            print(f"  {label:22s}  β={mdl.params[var]:+.4f}  "
                  f"p={mdl.pvalues[var]:.3f}{stars(mdl.pvalues[var])}")

        reg_rows.append({
            'Period':           period,
            'N':                len(sub),
            'R²':               round(mdl.rsquared, 2),
            'β log(MarketCap)': round(mdl.params['log_mcap'], 4),
            'p log(MarketCap)': round(mdl.pvalues['log_mcap'], 3),
            'β Benchmark':      round(mdl.params['bench'], 4),
            'p Benchmark':      round(mdl.pvalues['bench'], 3),
            'β EM dummy':       round(mdl.params['is_em'], 4),
            'p EM dummy':       round(mdl.pvalues['is_em'], 3),
        })

reg_table = pd.DataFrame(reg_rows).set_index('Period')
reg_table.to_csv('regression_table.csv')
print("\nSaved: regression_results.txt, regression_table.csv")

# ════════════════════════════════════════════════════════════════
# SECTION 8 — SCATTER PLOTS
# CHANGED:
#   1. y-axis: replaced PercentFormatter with integer formatter (pp, no %)
#   2. annotation: added N to the r-value label
#   3. figure note: added methodologically transparent caption
# ════════════════════════════════════════════════════════════════

from matplotlib.lines import Line2D

FIGURE_NOTE = (
    "Note: The figure reports the cross-sectional association between deviations from the MVO "
    "benchmark and log market capitalisation. Deviations are defined as TIC country weights minus "
    "MVO-implied country weights, measured in percentage points. Market capitalisation is measured "
    "as average sub-period market capitalisation in USD billions. Where World Bank data are "
    "unavailable within a sub-period, the closest available year is used (see diagnostic table). "
    "Source: Own calculations based on MSCI, TIC, FRED, World Bank, and Taiwan Stock Exchange data."
)

fig, axes = plt.subplots(1, 3, figsize=(14, 5.8), sharey=True)   # CHANGED: taller for note

for ax, period in zip(axes, SUB_PERIODS):
    sub    = panel[panel['period'] == period].dropna()
    colors = sub['is_em'].map({0: '#185FA5', 1: '#D85A30'})

    ax.scatter(sub['log_mcap'], sub['deviation'] * 100,
               c=colors, alpha=0.75, s=60, linewidths=0)

    m, b, r, p, _ = stats.linregress(sub['log_mcap'], sub['deviation'] * 100)
    x_line = np.linspace(sub['log_mcap'].min(), sub['log_mcap'].max(), 100)
    ax.plot(x_line, m * x_line + b, color='#444441', lw=1.2, ls='--')

    ax.axhline(0, color='#888780', lw=0.8)
    ax.set_title(period, fontsize=12)
    ax.set_xlabel('log(Market cap, USD bn)', fontsize=10)

    # CHANGED: plain integer formatter instead of PercentFormatter
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda x, _: f'{int(x)}'))

    # CHANGED: added N to annotation
    ax.text(0.05, 0.95, f'r = {r:.2f}, N = {len(sub)}',
            transform=ax.transAxes, fontsize=10, va='top', color='#444441')

    top = sub['deviation'].abs().nlargest(4).index
    for country in top:
        ax.annotate(country,
                    xy=(sub.loc[country, 'log_mcap'],
                        sub.loc[country, 'deviation'] * 100),
                    fontsize=8, color='#444441',
                    xytext=(4, 4), textcoords='offset points')

# CHANGED: updated y-axis label to spell out "percentage points"
axes[0].set_ylabel('Deviation (TIC \u2212 MVO, percentage points)', fontsize=10)

legend_elements = [
    Line2D([0],[0], marker='o', color='w', markerfacecolor='#185FA5',
           markersize=8, label='Developed'),
    Line2D([0],[0], marker='o', color='w', markerfacecolor='#D85A30',
           markersize=8, label='Emerging'),
]
axes[2].legend(handles=legend_elements, loc='lower right',
               frameon=False, fontsize=10)

fig.suptitle('Deviation (TIC \u2212 MVO) vs. market capitalisation by sub-period',
             fontsize=13, y=1.01)
fig.tight_layout()

# CHANGED: add figure note below subplots
fig.text(0.01, -0.04, FIGURE_NOTE, fontsize=8, color='#444441',
         wrap=True, ha='left', va='top',
         transform=fig.transFigure,
         bbox=dict(boxstyle='square,pad=0', fc='white', ec='none'))

fig.savefig('fig_scatter_deviation.png', dpi=150, bbox_inches='tight')
plt.close()
print("Saved: fig_scatter_deviation.png")

# ════════════════════════════════════════════════════════════════
# SECTION 9 — SAVE FULL DEVIATION TABLE
# ════════════════════════════════════════════════════════════════

out = panel.copy()
out['tic_pct']      = out['tic']       * 100
out['mvo_pct']      = out['mvo']       * 100
out['deviation_pp'] = out['deviation'] * 100
out[['period','tic_pct','mvo_pct','deviation_pp',
     'mcap','bench','is_em']].round(3).to_csv('deviation_table.csv')

print("Saved: deviation_table.csv")
print("\nAll done.")
