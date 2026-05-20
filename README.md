# Python Implementation for the Bachelor Thesis

## 1. Project Overview

This repository contains the Python code for the bachelor thesis **“The Evolution of Optimal International Portfolio Allocation Across Countries from a U.S. Investor Perspective.”**

The code prepares MSCI country index data, Treasury International Capital (TIC) foreign equity holdings, and the U.S. 3-month Treasury bill rate. It calculates monthly returns, estimates portfolio statistics, constructs Equal-Weight, Minimum-Variance, and Maximum Sharpe Ratio portfolios, calculates Shapley Value contributions, compares optimal weights with actual U.S. foreign equity holdings, performs robustness checks, and generates the figures used in the thesis.

The analysis uses a foreign-only equity universe of 42 developed and emerging market countries from 2001 to 2024. The United States is excluded because the TIC comparison is based on U.S. foreign equity holdings.

The analysis is conducted for three sub-periods:

- 2001–2009
- 2010–2019
- 2020–2024

Access to the original licensed MSCI input files is required to reproduce the full analysis.

---

## 2. Repository Structure

```text
project_folder/
│
├── raw_data/
│   ├── MSCI DM/
│   ├── MSCI EM/
│   ├── TB3MS.csv
│   └── shchistdat.txt
│
├── data/
│   ├── msci_indices.csv
│   ├── TB3MS.csv
│   ├── tic_equity_holdings.csv
│   ├── tic_equity_holdings_survey_years_only.csv
│   └── usd_returns_monthly.csv
│
├── output/
│   ├── deviation_analysis.py
│   ├── portfolio output files
│   ├── robustness output files
│   ├── deviation analysis output files
│   └── figures
│
├── prepare_data.py
├── parse_tic_official.py
├── portfolio_analysis_v2.py
└── check_tic_holdings_subperiods.py
```

The folder raw_data/ contains the original input files.
The folder data/ contains cleaned and intermediate datasets.
The folder output/ contains final results, figures, and the deviation analysis script.

3. Required Python Packages

Install the required packages with:

pip install pandas numpy scipy matplotlib seaborn openpyxl xlrd requests statsmodels
4. Execution Order

Run the scripts in the following order:

python prepare_data.py
python parse_tic_official.py
python portfolio_analysis_v2.py
python check_tic_holdings_subperiods.py
cd output
python deviation_analysis.py

prepare_data.py prepares the MSCI and risk-free rate data.
parse_tic_official.py prepares the TIC foreign equity holdings data.
portfolio_analysis_v2.py performs the main empirical analysis.
check_tic_holdings_subperiods.py validates the TIC sub-period calculations.
output/deviation_analysis.py analyses deviations between TIC-based actual weights and MVO-implied optimal weights.

5. Main Scripts
prepare_data.py

This script processes the raw MSCI country index files and the U.S. 3-month Treasury bill rate data.

Main outputs:

data/msci_indices.csv
data/TB3MS.csv
parse_tic_official.py

This script processes the official Treasury International Capital holdings file and extracts U.S. foreign equity holdings by country.

Main outputs:

data/tic_equity_holdings.csv
data/tic_equity_holdings_survey_years_only.csv
portfolio_analysis_v2.py

This script performs the main analysis. It calculates returns, estimates sub-period statistics, constructs portfolio weights, computes Shapley Values, compares TIC and MVO weights, performs robustness checks, and generates figures.

Main outputs:

output/weights_EqualWeight.csv
output/weights_MinVariance.csv
output/weights_MaxSharpe.csv
output/portfolio_performance.csv
output/sharpe_ratios_by_period.csv
output/shapley_values.csv
output/tic_shares_pct.csv
output/robustness_exclude_em.csv
output/robustness_exclude_single_em.csv
output/robustness_rf_sensitivity.csv
output/figures
check_tic_holdings_subperiods.py

This script independently checks the TIC holdings calculations and validates the sub-period average TIC weights.

Main outputs:

data/tic_check_subperiods/
output/deviation_analysis.py

This script analyses deviations between actual TIC weights and MVO-implied optimal weights.

The deviation is defined as:

Deviation = TIC weight − MVO-implied weight

The script relates these deviations to market capitalization, market-cap-implied benchmark weights, and emerging market classification.

Main outputs:

output/marketcap_clean.csv
output/deviation_table.csv
output/correlation_table.csv
output/regression_table.csv
output/regression_results.txt
output/fig_scatter_deviation.png

The script uses World Bank market capitalization data. Taiwan market capitalization is added separately using Taiwan Stock Exchange data. If World Bank data are unavailable within a sub-period, the closest available annual observation is used.

6. Important Assumptions

The analysis uses the following assumptions:

The MSCI files contain Standard Gross Total Return indices in U.S. dollars.
Each country is represented by one MSCI country index.
The United States is excluded.
Kuwait, Qatar, Saudi Arabia, and the United Arab Emirates are excluded because full-period MSCI data are unavailable.
Portfolios are long-only.
Portfolio weights sum to one.
No maximum country weight constraint is imposed in the baseline model.
TIC data are used only for the actual-versus-optimal comparison.
Missing internal TIC years are linearly interpolated.
Shapley Values are used as attribution measures.
The deviation analysis shows cross-sectional associations, not causal effects.
7. Interpretation of Results

The Maximum Sharpe Ratio Portfolio is interpreted as an ex-post theoretical benchmark. It shows which country allocation would have maximized historical risk-adjusted performance within each sub-period.

The results do not represent forward-looking investment recommendations. They should be interpreted as historical portfolio efficiency benchmarks under the assumptions of the mean-variance framework.

8. Summary

The Python workflow implements the full empirical analysis of the thesis. It prepares the data, estimates portfolio statistics, constructs optimized portfolios, calculates Shapley Value contributions, compares actual and optimal foreign equity allocations, performs robustness checks, and analyses deviations between TIC-based actual weights and MVO-implied optimal weights.
