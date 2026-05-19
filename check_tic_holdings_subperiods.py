r"""
Independent TIC sub-period checker for Bachelor thesis.

This script parses the official TIC historical country file:

    C:\Users\JinX\Documents\Bachelorarbeit\raw_data\shchistdat.txt

and reproduces TIC equity holdings for the SAME sub-periods used in the thesis:

    2001-2009
    2010-2019
    2020-2024

Main purpose
------------
This is an independent cross-check of the TIC side of the bachelor thesis:
- U.S. foreign equity holdings by country
- TIC weights within the same 42-country MSCI universe
- sub-period average TIC weights, matching the thesis logic

Important
---------
The TIC file contains survey years, not every calendar year. In the uploaded file,
2002 is missing. To match the thesis' continuous annual sub-period logic, this script
linearly interpolates missing annual holdings between available survey years.

The script also exports the raw survey-year data separately, so you can compare:
- survey-year-only values
- interpolated annual values used for sub-period averages

Values are in USD millions.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd


# ============================================================
# PATH CONFIGURATION
# ============================================================

# Your project folder.
BASE_DIR = Path(r"C:\Users\JinX\Documents\Bachelorarbeit")

# The TIC historical country-level file.
RAW_FILE = BASE_DIR / "raw_data" / "shchistdat.txt"

# Output folder.
OUT_DIR = BASE_DIR / "data" / "tic_check_subperiods"


# ============================================================
# THESIS CONFIGURATION
# ============================================================

START_YEAR = 2001
END_YEAR = 2024

SUBPERIODS: Dict[str, Tuple[int, int]] = {
    "2001-2009": (2001, 2009),
    "2010-2019": (2010, 2019),
    "2020-2024": (2020, 2024),
}

# Same final MSCI country universe used in the thesis.
# Left side = thesis/MSCI label. Right side = country name in TIC file after cleaning footnotes.
THESIS_COUNTRY_TO_TIC = {
    "Australia": "Australia",
    "Austria": "Austria",
    "Belgium": "Belgium",
    "Brazil": "Brazil",
    "Canada": "Canada",
    "Chile": "Chile",
    "China": "China",
    "Colombia": "Colombia",
    "Czech": "Czech Republic",
    "Denmark": "Denmark",
    "Egypt": "Egypt",
    "Finland": "Finland",
    "France": "France",
    "Germany": "Germany",
    "Greece": "Greece",
    "HongKong": "Hong Kong",
    "Hungary": "Hungary",
    "India": "India",
    "Indonesia": "Indonesia",
    "Ireland": "Ireland",
    "Israel": "Israel",
    "Italy": "Italy",
    "Japan": "Japan",
    "Korea": "Korea, South",
    "Malaysia": "Malaysia",
    "Mexico": "Mexico",
    "Netherlands": "Netherlands",
    "NewZealand": "New Zealand",
    "Norway": "Norway",
    "Peru": "Peru",
    "Philippines": "Philippines",
    "Poland": "Poland",
    "Portugal": "Portugal",
    "Singapore": "Singapore",
    "SouthAfrica": "South Africa",
    "Spain": "Spain",
    "Sweden": "Sweden",
    "Switzerland": "Switzerland",
    "Taiwan": "Taiwan",
    "Thailand": "Thailand",
    "Turkey": "Turkey",
    "UK": "United Kingdom",
}


# ============================================================
# PARSING HELPERS
# ============================================================

def clean_country_name(name: str) -> str:
    """Remove quotes, extra spaces, and TIC footnote markers like '(2)'."""
    s = str(name).replace('"', "").strip()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\s*\(\d+\)\s*$", "", s).strip()
    return s


def parse_tic_number(value: str) -> float:
    """
    Convert TIC values to float.

    TIC conventions:
    - comma-separated numbers: "1,234"
    - * = small value, treated as 0.0 for this thesis check
    - n.a. = missing, treated as NaN
    """
    if value is None:
        return np.nan

    s = str(value).replace('"', "").replace(",", "").strip()

    if s == "":
        return np.nan

    if s.lower() in {"n.a.", "na", "n/a"}:
        return np.nan

    if s == "*":
        return 0.0

    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]

    try:
        return float(s)
    except ValueError:
        return np.nan


def read_tab_file(path: Path) -> List[List[str]]:
    """Read the TIC tab-separated text file while preserving quoted country names."""
    rows: List[List[str]] = []
    with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.reader(f, delimiter="\t", quotechar='"')
        for row in reader:
            rows.append(row)
    return rows


def find_header_rows(rows: List[List[str]]) -> Tuple[int, int]:
    """
    Locate:
    - year row: contains many year entries such as 2024, 2023, ...
    - type row: begins with Country code, Country, Total, Equity, ...
    """
    year_row_idx = None
    type_row_idx = None

    for i, row in enumerate(rows):
        year_count = sum(1 for cell in row if re.fullmatch(r"\d{4}", str(cell).strip()))
        if year_count >= 8:
            year_row_idx = i
            break

    for i, row in enumerate(rows):
        first_two = [str(x).strip().lower() for x in row[:2]]
        if len(first_two) >= 2 and first_two[0] == "country code" and first_two[1] == "country":
            type_row_idx = i
            break

    if year_row_idx is None or type_row_idx is None:
        raise RuntimeError("Could not identify TIC year/type header rows in shchistdat.txt.")

    return year_row_idx, type_row_idx


def parse_tic_file(path: Path) -> pd.DataFrame:
    """
    Parse shchistdat.txt into a long dataframe:
    year, country_code, tic_country, measure, value_musd
    """
    if not path.exists():
        raise FileNotFoundError(f"Could not find TIC file: {path}")

    rows = read_tab_file(path)
    year_idx, type_idx = find_header_rows(rows)

    years_row = rows[year_idx]
    types_row = rows[type_idx]

    # Normalize row lengths.
    max_len = max(len(years_row), len(types_row))
    years_row = years_row + [""] * (max_len - len(years_row))
    types_row = types_row + [""] * (max_len - len(types_row))

    column_meta = []
    for col_idx in range(2, max_len):
        year_raw = str(years_row[col_idx]).strip()
        type_raw = str(types_row[col_idx]).strip()

        if re.fullmatch(r"\d{4}", year_raw) and type_raw in {"Total", "Equity", "LT Debt", "ST Debt"}:
            column_meta.append((col_idx, int(year_raw), type_raw))

    if not column_meta:
        raise RuntimeError("No TIC data columns detected after parsing headers.")

    records = []

    for row in rows[type_idx + 1:]:
        if len(row) < 3:
            continue

        country_code = str(row[0]).strip()
        country_raw = str(row[1]).strip()

        if not country_code.isdigit():
            continue

        tic_country = clean_country_name(country_raw)

        # Pad row if shorter than header.
        if len(row) < max_len:
            row = row + [""] * (max_len - len(row))

        for col_idx, year, measure in column_meta:
            value = parse_tic_number(row[col_idx])
            records.append(
                {
                    "year": year,
                    "country_code": country_code,
                    "tic_country": tic_country,
                    "measure": measure,
                    "value_musd": value,
                }
            )

    long_df = pd.DataFrame(records)

    if long_df.empty:
        raise RuntimeError("Parsed TIC dataframe is empty.")

    return long_df


# ============================================================
# THESIS UNIVERSE OUTPUTS
# ============================================================

def build_equity_wide(long_df: pd.DataFrame) -> pd.DataFrame:
    """Build survey-year equity holdings for the thesis 42-country universe."""
    equity = long_df[long_df["measure"] == "Equity"].copy()

    # Keep only requested thesis countries.
    tic_to_thesis = {tic: thesis for thesis, tic in THESIS_COUNTRY_TO_TIC.items()}
    equity = equity[equity["tic_country"].isin(tic_to_thesis.keys())].copy()
    equity["country"] = equity["tic_country"].map(tic_to_thesis)

    wide = (
        equity
        .pivot_table(index="year", columns="country", values="value_musd", aggfunc="first")
        .sort_index()
    )

    # Enforce exact thesis column order.
    wide = wide.reindex(columns=list(THESIS_COUNTRY_TO_TIC.keys()))

    # Keep thesis analysis years only.
    wide = wide[(wide.index >= START_YEAR) & (wide.index <= END_YEAR)].copy()

    return wide


def interpolate_annual_holdings(survey_wide: pd.DataFrame) -> pd.DataFrame:
    """
    Create continuous annual holdings from START_YEAR to END_YEAR.

    Missing years inside the range are linearly interpolated country by country.
    This mainly fills 2002 in the current TIC historical file.
    """
    annual_index = pd.Index(range(START_YEAR, END_YEAR + 1), name="year")
    annual = survey_wide.reindex(annual_index)
    annual = annual.interpolate(method="linear", axis=0, limit_area="inside")
    return annual


def calculate_yearly_weights_pct(annual_holdings: pd.DataFrame) -> pd.DataFrame:
    """Convert annual equity holdings into annual TIC country weights in percent."""
    totals = annual_holdings.sum(axis=1, skipna=True)
    weights = annual_holdings.div(totals, axis=0) * 100
    return weights


def calculate_subperiod_outputs(
    annual_holdings: pd.DataFrame,
    annual_weights_pct: pd.DataFrame,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Calculate:
    - sub-period average annual TIC weights, in percent
    - sub-period average annual equity holdings, in USD millions
    - top holdings by sub-period
    """
    subperiod_weights = {}
    subperiod_holdings = {}
    top_rows = []

    for label, (start, end) in SUBPERIODS.items():
        years = list(range(start, end + 1))

        w = annual_weights_pct.loc[years]
        h = annual_holdings.loc[years]

        avg_w = w.mean(axis=0, skipna=True)
        avg_h = h.mean(axis=0, skipna=True)

        subperiod_weights[label] = avg_w
        subperiod_holdings[label] = avg_h

        ranked = (
            pd.DataFrame(
                {
                    "country": avg_w.index,
                    "avg_tic_weight_pct": avg_w.values,
                    "avg_equity_holdings_musd": avg_h.reindex(avg_w.index).values,
                }
            )
            .sort_values("avg_tic_weight_pct", ascending=False)
            .reset_index(drop=True)
        )
        ranked["rank"] = ranked.index + 1
        ranked.insert(0, "subperiod", label)

        top_rows.append(ranked)

    # Rows = subperiods, columns = thesis countries.
    subperiod_weights_df = pd.DataFrame(subperiod_weights).T
    subperiod_holdings_df = pd.DataFrame(subperiod_holdings).T

    top_df = pd.concat(top_rows, ignore_index=True)
    top_df = top_df[["subperiod", "rank", "country", "avg_tic_weight_pct", "avg_equity_holdings_musd"]]

    return subperiod_weights_df, subperiod_holdings_df, top_df


def build_report(
    survey_wide: pd.DataFrame,
    annual_holdings: pd.DataFrame,
    annual_weights_pct: pd.DataFrame,
    subperiod_weights: pd.DataFrame,
    top_df: pd.DataFrame,
) -> str:
    found_countries = survey_wide.columns[~survey_wide.isna().all()].tolist()
    missing_countries = [c for c in THESIS_COUNTRY_TO_TIC if c not in found_countries]

    survey_years = sorted(int(y) for y in survey_wide.index.tolist())
    annual_years = list(range(START_YEAR, END_YEAR + 1))
    missing_survey_years = [y for y in annual_years if y not in survey_years]

    lines = []
    lines.append("INDEPENDENT TIC SUB-PERIOD CHECK")
    lines.append("=" * 72)
    lines.append(f"Input file: {RAW_FILE}")
    lines.append(f"Output dir: {OUT_DIR}")
    lines.append("")
    lines.append("Detected TIC survey years within thesis range:")
    lines.append(str(survey_years))
    lines.append("")
    lines.append("Missing annual years filled by linear interpolation:")
    lines.append(str(missing_survey_years))
    lines.append("")
    lines.append(f"Thesis countries found: {len(found_countries)}/42")
    if missing_countries:
        lines.append("Missing thesis countries:")
        lines.append(", ".join(missing_countries))
    else:
        lines.append("Missing thesis countries: none")
    lines.append("")
    lines.append("Sub-periods:")
    for label, (start, end) in SUBPERIODS.items():
        lines.append(f"- {label}: {start}-{end}")
    lines.append("")
    lines.append("Method:")
    lines.append("1. Extract TIC Equity holdings for the 42-country MSCI thesis universe.")
    lines.append("2. Create continuous annual holdings for 2001-2024.")
    lines.append("3. Fill missing internal years, especially 2002, by linear interpolation.")
    lines.append("4. Convert each year into TIC country weights within the 42-country universe.")
    lines.append("5. Average those annual TIC weights within each thesis sub-period.")
    lines.append("")
    lines.append("Top 10 TIC weights by thesis sub-period:")
    for label in SUBPERIODS:
        lines.append("")
        lines.append(label)
        lines.append("-" * 72)
        sub = top_df[top_df["subperiod"] == label].head(10)
        for _, r in sub.iterrows():
            lines.append(
                f"{int(r['rank']):>2}. {r['country']:<15} "
                f"{r['avg_tic_weight_pct']:>7.2f}% "
                f"({r['avg_equity_holdings_musd']:>12,.0f} USD mn)"
            )

    lines.append("")
    lines.append("Files created:")
    lines.append("- tic_survey_year_equity_holdings_42_musd.csv")
    lines.append("- tic_annual_interpolated_equity_holdings_42_musd.csv")
    lines.append("- tic_annual_interpolated_weights_42_pct.csv")
    lines.append("- tic_subperiod_average_weights_42_pct.csv")
    lines.append("- tic_subperiod_average_holdings_42_musd.csv")
    lines.append("- tic_subperiod_top_weights.csv")
    lines.append("- tic_subperiod_report.txt")
    lines.append("=" * 72)

    return "\n".join(lines)


# ============================================================
# MAIN
# ============================================================

def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Parsing TIC file...")
    long_df = parse_tic_file(RAW_FILE)

    print("Building 42-country thesis TIC equity dataset...")
    survey_wide = build_equity_wide(long_df)

    print("Interpolating missing annual holdings...")
    annual_holdings = interpolate_annual_holdings(survey_wide)

    print("Calculating annual TIC weights...")
    annual_weights_pct = calculate_yearly_weights_pct(annual_holdings)

    print("Calculating thesis sub-period averages...")
    subperiod_weights, subperiod_holdings, top_df = calculate_subperiod_outputs(
        annual_holdings,
        annual_weights_pct,
    )

    # Save outputs.
    long_df.to_csv(OUT_DIR / "tic_raw_long_all_countries_all_measures.csv", index=False)
    survey_wide.to_csv(OUT_DIR / "tic_survey_year_equity_holdings_42_musd.csv", float_format="%.6f")
    annual_holdings.to_csv(OUT_DIR / "tic_annual_interpolated_equity_holdings_42_musd.csv", float_format="%.6f")
    annual_weights_pct.to_csv(OUT_DIR / "tic_annual_interpolated_weights_42_pct.csv", float_format="%.6f")
    subperiod_weights.to_csv(OUT_DIR / "tic_subperiod_average_weights_42_pct.csv", float_format="%.6f")
    subperiod_holdings.to_csv(OUT_DIR / "tic_subperiod_average_holdings_42_musd.csv", float_format="%.6f")
    top_df.to_csv(OUT_DIR / "tic_subperiod_top_weights.csv", index=False, float_format="%.6f")

    report = build_report(
        survey_wide=survey_wide,
        annual_holdings=annual_holdings,
        annual_weights_pct=annual_weights_pct,
        subperiod_weights=subperiod_weights,
        top_df=top_df,
    )

    (OUT_DIR / "tic_subperiod_report.txt").write_text(report, encoding="utf-8")

    print()
    print(report)
    print()
    print("Done.")


if __name__ == "__main__":
    main()
