# README: Python Implementation for the Bachelor Thesis

## 1. Project Overview

This repository contains the Python implementation for the bachelor thesis **“The Evolution of Optimal International Portfolio Allocation Across Countries from a U.S. Investor Perspective.”**

The code implements the empirical workflow used in the thesis. The workflow processes MSCI country index data, Treasury International Capital (TIC) foreign equity holdings, and the U.S. 3-month Treasury bill rate. The scripts then estimate country-level return and risk measures, construct mean-variance optimized portfolios, compute Shapley Value contributions, compare optimal portfolio weights with actual U.S. foreign equity holdings, and perform robustness checks.

The empirical analysis uses a foreign-only equity universe. The United States is excluded because the observed allocation benchmark is based on TIC data on U.S. residents’ foreign securities holdings. The final country universe consists of 42 developed and emerging market countries with complete MSCI Standard Gross Total Return data in U.S. dollars from December 2000 to December 2024.

The analysis is conducted separately for three sub-periods:

- 2001–2009
- 2010–2019
- 2020–2024

The main portfolio model is the Maximum Sharpe Ratio Portfolio. The Equal-Weight Portfolio and the Minimum-Variance Portfolio serve as benchmark strategies.

---

## 2. Repository Structure

The project uses the following directory structure:

```text
project_folder/
│
├── raw_data/
│   ├── MSCI DM/
│   │   └── MSCI Developed Market country index files (.xls or .xlsx)
│   ├── MSCI EM/
│   │   └── MSCI Emerging Market country index files (.xls or .xlsx)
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
│   ├── portfolio results
│   ├── Shapley Value results
│   ├── robustness results
│   └── figures
│
├── prepare_data.py
├── parse_tic_official.py
├── portfolio_analysis_v2.py
└── check_tic_holdings_subperiods.py
```

The folder raw_data/ stores the original input data. The folder data/ stores cleaned and intermediate datasets. The folder output/ stores final tables, figures, robustness checks, and serialized Python objects.

3. Required Python Packages

The scripts require the following Python packages:

pandas
numpy
scipy
matplotlib
seaborn
openpyxl
xlrd
requests

The packages can be installed with:

pip install pandas numpy scipy matplotlib seaborn openpyxl xlrd requests
4. Recommended Execution Order

The scripts should be executed in the following order:

python prepare_data.py
python parse_tic_official.py
python portfolio_analysis_v2.py
python check_tic_holdings_subperiods.py

The first two scripts prepare the input datasets. The third script performs the main empirical analysis. The fourth script provides an independent validation of the TIC sub-period calculations.

5. Program Documentation
5.1 prepare_data.py
Purpose

The script prepare_data.py prepares the MSCI country index data and the U.S. 3-month Treasury bill rate series for the main empirical analysis.

The script scans the raw MSCI Developed Market and Emerging Market folders, identifies the country represented by each Excel file, validates the index
metadata, reads the monthly index levels, and combines all country series into one standardized dataset. It also prepares the risk-free rate series used in the portfolio analysis.

Main Inputs

The script expects the following input folders and files:

raw_data/MSCI DM/
raw_data/MSCI EM/
raw_data/TB3MS.csv

The MSCI folders must contain one Excel file per country. The Treasury bill file must contain the FRED TB3MS time series.

Main Outputs

The script creates the following output files:

data/msci_indices.csv
data/TB3MS.csv

The file msci_indices.csv contains monthly MSCI country index levels in U.S. dollars. The file TB3MS.csv contains the U.S. 3-month Treasury bill rate.

Code Logic

The script defines the project paths, the required analysis period, the expected number of countries, and the excluded countries.
The required index coverage starts in December 2000 because the first monthly return in the analysis is January 2001.
The required end date is December 2024. The expected final country universe contains 42 countries.

The script excludes the United States because the thesis studies foreign equity allocation from a U.S. investor perspective.
It also excludes Kuwait, Qatar, Saudi Arabia, and the United Arab Emirates because these countries are not part of the final full-period analysis universe.

The script identifies countries in two steps. First, it tries to read the first sheet name of each Excel file.
If the sheet name is generic, such as “Performance Data” or “Sheet1”, the script uses the file name as a fallback.
Second, it maps the detected country name or country code to a canonical country label used throughout the analysis.
Examples include UK, HongKong, NewZealand, SouthAfrica, and Czech.

The function read_msci_file() reads each MSCI Excel file.
It locates the row containing the Date header, reads the date and index value columns, removes metadata rows, converts dates into monthly timestamps,
and converts index values into numeric form.

The function validate_index_type() checks the metadata of each MSCI file for the keywords Gross, USD, and Standard. This validation step verifies whether
the input files correspond to MSCI Standard Gross Total Return indices denominated in U.S. dollars.

The function build_msci_csv() combines all country-level index series into one DataFrame. It sorts the columns alphabetically, checks the
required date coverage, checks missing values in the analysis period, and saves the final country index dataset.

The function build_tbill_csv() prepares the U.S. 3-month Treasury bill rate series and saves it to the data folder.

Scientific Role in the Thesis

This script implements the data construction step for the MSCI return dataset. It ensures that all countries enter the analysis through comparable
monthly USD Gross Total Return index levels. This step is necessary because the subsequent return calculations, covariance estimation, portfolio optimization, and
Shapley Value Decomposition all depend on a consistent and complete country-level index panel.

5.2 parse_tic_official.py
Purpose

The script parse_tic_official.py processes the official Treasury International Capital country-level holdings file. It extracts U.S. foreign equity holdings by
country and maps the TIC country names to the MSCI country universe used in the thesis.

The script creates the TIC-based dataset used to compare actual U.S. foreign equity holdings with model-implied optimal portfolio weights.

Main Inputs

The script expects the official TIC historical country file:

raw_data/shchistdat.txt

The script also scans the MSCI folders:

raw_data/MSCI DM/
raw_data/MSCI EM/

The MSCI folders are used to identify the country universe for which TIC holdings should be extracted.

Main Outputs

The script creates the following output files:

data/tic_equity_holdings_survey_years_only.csv
data/tic_equity_holdings.csv

The file tic_equity_holdings_survey_years_only.csv contains only original TIC survey-year observations. The file tic_equity_holdings.csv contains an annual interpolated version of the same holdings data.

The holdings are reported in billions of U.S. dollars.

Code Logic

The script defines mappings between MSCI country labels and TIC country names. These mappings are necessary because the two data sources use different naming conventions.
For example, the MSCI label UK corresponds to the TIC label United Kingdom (4), and the MSCI label Korea corresponds to Korea, South.

The function scan_msci_dirs() scans the MSCI Developed Market and Emerging Market folders. It identifies the country represented by each MSCI file and returns the TIC country names corresponding to the MSCI universe.
The function excludes the United States and selected Gulf countries that are outside the final analysis universe.

The function parse_value() converts TIC values from text into numeric values. It removes quotes and commas, treats missing or suppressed values as missing, and converts valid strings into floating-point numbers.

The function parse_tic() reads the TIC text file. It locates the year header row, identifies the equity column for each survey year, and extracts the equity holdings for all target countries.
The TIC file contains several security-type columns for each year, including Total, Equity, Long-Term Debt, and Short-Term Debt. The script specifically selects the Equity column because the thesis
compares equity index portfolios with actual U.S. foreign equity holdings.

The script converts the extracted TIC values from millions of U.S. dollars into billions of U.S. dollars. It then renames TIC columns to match the MSCI country labels used in msci_indices.csv.

The script saves two versions of the TIC dataset. The first version preserves only the original survey years. The second version linearly interpolates missing years between survey observations, which
creates a continuous annual holdings series.

Scientific Role in the Thesis

This script constructs the observed allocation benchmark. TIC data are not used as inputs into the portfolio optimization. They are used only after the
optimization to compare actual U.S. foreign equity weights with model-implied optimal weights. This separation ensures that the theoretical portfolio benchmark remains independent from the observed holdings data.

5.3 portfolio_analysis_v2.py
Purpose

The script portfolio_analysis_v2.py performs the main empirical analysis of the thesis.

It loads the processed MSCI index data, the TIC holdings data, and the risk-free rate. It then computes returns, estimates sub-period statistics, constructs three
portfolio strategies, computes Shapley Value contributions, generates figures, compares actual and optimal allocations, and performs robustness checks.

Main Inputs

The script expects the following files in the data/ folder:

data/msci_indices.csv
data/tic_equity_holdings.csv
data/TB3MS.csv

If data/TB3MS.csv is unavailable, the script attempts to download the TB3MS series from FRED. If that download fails, it uses approximate fallback values.

Main Outputs

The script creates several output files in the output/ folder.

Main statistical outputs:

output/sharpe_ratios_by_period.csv
output/mean_returns_by_period.csv
output/volatility_by_period.csv
output/portfolio_performance.csv
output/tic_shares_pct.csv

Portfolio weight outputs:

output/weights_EqualWeight.csv
output/weights_MinVariance.csv
output/weights_MaxSharpe.csv

Shapley Value output:

output/shapley_values.csv

Robustness check outputs:

output/robustness_exclude_em.csv
output/robustness_exclude_single_em.csv
output/robustness_rf_sensitivity.csv

Figure outputs:

output/fig1_correlation_heatmaps.pdf
output/fig2_weights_MaxSharpe.pdf
output/fig2_weights_MinVariance.pdf
output/fig2_weights_EqualWeight.pdf
output/fig3_sharpe_heatmap.pdf
output/fig4_efficient_frontiers_all.pdf
output/fig5_shapley_values.pdf
output/fig6_actual_vs_optimal.pdf
output/fig7_performance_comparison.pdf

Serialized intermediate outputs:

output/period_stats.pkl
output/optimization_results.pkl
output/shapley_results.pkl

The .pkl files store Python objects for computational convenience. They are not required for interpreting the empirical results.

Code Logic

The script first defines the empirical sub-periods:

2001–2009
2010–2019
2020–2024

It also defines the risk-free rate ticker, the no-short-selling condition, the data folder, the output folder, the Shapley computation parameters, and the classification of countries into developed and emerging markets.

The function load_risk_free_rate() loads the U.S. 3-month Treasury bill rate. If a local TB3MS file exists, the function reads it and converts the values from percent into decimal form.
If no local file exists, the function attempts to download the series from FRED. If the download fails, the function creates an approximate risk-free rate series.

The function load_msci_indices() loads the processed MSCI country index data. It excludes the United States, keeps only numeric columns, removes countries with only missing values, and restricts the index panel to the relevant analysis period.

The function load_tic_holdings() loads the processed TIC equity holdings file. It maps TIC country names to the MSCI country labels, keeps countries that overlap with
the MSCI universe, and converts equity holdings into annual TIC country weights in percent.

The function compute_returns() calculates monthly USD returns as percentage changes in MSCI index levels. These monthly returns form the basis for all return, risk, covariance, and portfolio calculations.

The function annualized_to_monthly_rf() converts the annualized risk-free rate into a monthly risk-free rate using a geometric conversion.

The function compute_period_stats() estimates all country-level statistics separately for each sub-period. It calculates annualized arithmetic mean returns, annualized
volatilities, Sharpe ratios, annualized covariance matrices, and correlation matrices. Countries with fewer than 24 monthly observations within a sub-period are excluded from that sub-period’s calculations.

The function portfolio_performance() calculates the return and volatility of a portfolio from a weight vector, an expected return vector, and a covariance matrix.

The function equal_weight_portfolio() constructs a naive equal-weight benchmark portfolio. Each country receives the same portfolio weight.

The function minimum_variance_portfolio() solves the long-only minimum-variance optimization problem. The objective function minimizes portfolio
variance subject to two constraints: all weights must sum to one, and short selling is not allowed.

The function maximum_sharpe_portfolio() solves the long-only Maximum Sharpe Ratio optimization problem. The objective function maximizes excess return per unit of volatility.
The script implements this as a minimization of the negative Sharpe ratio. It uses Sequential Least Squares Programming and multiple starting values to reduce dependence on a single initial portfolio.

The function optimize_all_periods() applies the three portfolio strategies to each sub-period. It stores portfolio weights and performance statistics for the Equal-Weight, Minimum-Variance, and Maximum Sharpe Ratio portfolios.

The Shapley Value section treats each country as a participant in a cooperative portfolio game.
The value of a coalition is defined as the Sharpe ratio of the optimized portfolio constructed from the countries in that coalition. The function _coalition_sharpe() computes this coalition value.
The function shapley_exact() computes exact Shapley Values when the number of countries is small. T
he function shapley_monte_carlo() approximates Shapley Values when the country universe is too large for exact enumeration. For the 42-country universe, the script uses 3,000 Monte Carlo samples.

The visualization functions generate the empirical figures used in the thesis. They include correlation heatmaps, optimal portfolio weight charts, Sharpe
ratio heatmaps, simulated efficient frontiers, Shapley Value bar charts, actual-versus-optimal allocation comparisons, and portfolio performance comparisons.

The robustness section implements three checks. First, the script repeats the Maximum Sharpe Ratio optimization using only developed markets. Second, it excludes
selected emerging markets one at a time. Third, it repeats the optimization under alternative risk-free rate assumptions of 0 percent, 2.5 percent per year, and the actual historical Treasury bill rate.

Scientific Role in the Thesis

This script implements the core empirical methodology. It transforms the processed MSCI data into monthly returns, estimates sub-period risk-return characteristics, constructs theoretical portfolio benchmarks, attributes portfolio performance using Shapley Values, and compares optimized weights with actual TIC-based foreign equity holdings.

The script treats the Maximum Sharpe Ratio Portfolio as an ex-post theoretical benchmark. It does not produce a forward-looking investment recommendation.
The optimized weights show which country allocation would have maximized historical risk-adjusted performance within each sub-period under the assumptions of the mean-variance framework.

5.4 check_tic_holdings_subperiods.py
Purpose

The script check_tic_holdings_subperiods.py provides an independent validation of the TIC side of the thesis.

It parses the official TIC historical country file independently from parse_tic_official.py. It reconstructs the 42-country TIC equity holdings dataset, interpolates missing annual holdings, calculates annual TIC country weights, and computes sub-period average TIC weights.

Main Inputs

The script expects the TIC historical country file:

raw_data/shchistdat.txt

In the uploaded version, the path is defined through the Windows base directory:

C:\Users\JinX\Documents\Bachelorarbeit

This path may need to be adjusted if the script is executed on another computer.

Main Outputs

The script creates the following files in:

data/tic_check_subperiods/

Output files:

tic_raw_long_all_countries_all_measures.csv
tic_survey_year_equity_holdings_42_musd.csv
tic_annual_interpolated_equity_holdings_42_musd.csv
tic_annual_interpolated_weights_42_pct.csv
tic_subperiod_average_weights_42_pct.csv
tic_subperiod_average_holdings_42_musd.csv
tic_subperiod_top_weights.csv
tic_subperiod_report.txt

The holdings are reported in millions of U.S. dollars. The weights are reported in percent.

Code Logic

The script defines the thesis period from 2001 to 2024 and the three sub-periods used in the thesis. It also defines the exact 42-country mapping between the MSCI thesis labels and the TIC country names.

The function clean_country_name() standardizes TIC country names. It removes quotation marks, extra spaces, and footnote markers such as (2).

The function parse_tic_number() converts TIC values into numeric values. It converts comma-separated numbers, treats suppressed small values marked with * as zero for this checking exercise, treats missing values as NaN, and handles negative values written in parentheses.

The function read_tab_file() reads the TIC text file as a tab-separated file while preserving quoted country names.

The function find_header_rows() locates the year header row and the measure header row. The measure row contains the security categories, including Total, Equity, Long-Term Debt, and Short-Term Debt.

The function parse_tic_file() converts the TIC file into a long-format dataset with the variables year, country_code, tic_country, measure, and value_musd.

The function build_equity_wide() filters the long TIC dataset to equity holdings, keeps only the 42 thesis countries, maps TIC names to thesis country labels, and creates a wide country-by-year holdings table.

The function interpolate_annual_holdings() creates a continuous annual holdings series from 2001 to 2024. It fills missing internal years by linear interpolation. This is relevant because the TIC file contains survey years rather than a complete annual time series, and the uploaded file misses 2002.

The function calculate_yearly_weights_pct() converts annual equity holdings into annual TIC country weights. It divides each country’s holdings by total holdings across the 42-country universe.

The function calculate_subperiod_outputs() averages annual TIC weights and annual TIC holdings within each thesis sub-period. It also ranks countries by their average TIC weight in each sub-period.

The function build_report() creates a text report that documents the detected TIC survey years, interpolated years, country coverage, sub-period definitions, method, top TIC weights, and output files.

Scientific Role in the Thesis

This script acts as a reproducibility and validation tool. It verifies that the TIC sub-period averages used in the thesis can be reproduced from the raw TIC file. It also separates original survey-year observations from interpolated annual observations, which improves transparency in the construction of TIC-based country weights.

6. Methodological Summary

The empirical workflow follows five main steps.

First, the MSCI index files are cleaned and combined into a monthly country-level index panel. Each country enters the analysis through one MSCI Standard Gross Total Return index denominated in U.S. dollars.

Second, the TIC country-level holdings file is parsed. The code extracts U.S. foreign equity holdings by country and maps them to the MSCI country universe.

Third, monthly USD returns are calculated from the MSCI index levels. For each sub-period, the code estimates annualized returns, annualized volatilities, covariance matrices, correlation matrices, and Sharpe ratios.

Fourth, the code constructs three portfolio strategies. The Equal-Weight Portfolio serves as a naive diversification benchmark. The Minimum-Variance Portfolio minimizes portfolio volatility. The Maximum Sharpe Ratio Portfolio maximizes excess return per unit of risk and serves as the main ex-post optimal portfolio.

Fifth, the code compares the Maximum Sharpe Ratio weights with TIC-based actual U.S. foreign equity weights. It also computes Shapley Values to attribute portfolio efficiency to individual countries and performs robustness checks to assess the sensitivity of the results.

7. Reproducibility Notes

The scripts support reproducibility by separating the empirical workflow into distinct stages. The data preparation scripts create standardized input files. The main analysis script uses these standardized files to estimate all empirical results. The TIC checking script independently reconstructs the TIC sub-period weights.

The code uses fixed random seeds in the Monte Carlo and portfolio simulation components. This improves the reproducibility of the Shapley Value estimates and efficient frontier simulations.

The analysis uses an ex-post design. The portfolio weights are estimated from realized returns, volatilities, and covariances within each sub-period. The results therefore describe historical optimal allocations under the mean-variance framework. They do not represent forward-looking investment recommendations.

8. Important Assumptions

The implementation relies on the following assumptions:

The MSCI files contain Standard Gross Total Return indices denominated in U.S. dollars.
Each country is represented by one broad MSCI country index.
The United States is excluded because the empirical comparison uses U.S. foreign holdings.
Kuwait, Qatar, Saudi Arabia, and the United Arab Emirates are excluded from the final full-period sample.
Portfolios are long-only in the baseline model.
Portfolio weights must sum to one.
No maximum country weight constraint is imposed in the baseline optimization.
TIC equity holdings are used only for the actual-versus-optimal comparison.
Missing internal TIC years are linearly interpolated for the calculation of annual and sub-period average TIC weights.
Shapley Values are interpreted as attribution measures, not as a separate portfolio construction method.
9. Interpretation of Outputs

The output files in output/ provide the empirical results used in the thesis.

The files mean_returns_by_period.csv, volatility_by_period.csv, and sharpe_ratios_by_period.csv report country-level risk-return statistics. The files weights_EqualWeight.csv, weights_MinVariance.csv, and weights_MaxSharpe.csv report portfolio weights by sub-period. The file portfolio_performance.csv reports the return, volatility, and Sharpe ratio of each portfolio strategy.

The file shapley_values.csv reports each country’s estimated marginal contribution to the optimized portfolio’s Sharpe ratio. The file tic_shares_pct.csv reports actual TIC-based U.S. foreign equity weights. The file fig6_actual_vs_optimal.pdf compares these TIC weights with Maximum Sharpe Ratio portfolio weights.

The robustness files report how the main results change when the country universe or the risk-free rate assumption is modified.

10. Limitations of the Code Implementation

The code estimates ex-post optimal portfolios. It does not perform a rolling out-of-sample backtest. The optimized weights therefore show historical mean-variance efficiency within each sub-period, not predictive investment performance.

The Maximum Sharpe Ratio Portfolio is sensitive to expected return estimates. Since expected returns are estimated from realized historical returns, the optimizer may produce concentrated corner solutions. This concentration is a known feature of unconstrained long-only mean-variance optimization.

The baseline model does not include transaction costs, liquidity constraints, country caps, benchmark-relative limits, turnover limits, taxes, or currency hedging. The optimized portfolios therefore represent theoretical benchmarks rather than directly implementable institutional portfolios.

The TIC data are reported as market values. Changes in TIC weights may reflect active allocation decisions, valuation effects, exchange rate movements, or changes in market accessibility. The TIC comparison therefore identifies deviations between actual and MVO-implied weights, but it does not identify the causal reasons for those deviations.

11. Summary

The Python workflow implements the full empirical pipeline of the thesis. The script prepare_data.py constructs the MSCI country index dataset and prepares the risk-free rate. The script parse_tic_official.py constructs the TIC foreign equity holdings dataset. The script portfolio_analysis_v2.py performs the main portfolio optimization, Shapley Value Decomposition, actual-versus-optimal comparison, visualization, and robustness checks. The script check_tic_holdings_subperiods.py independently verifies the TIC sub-period weight calculations.

