

import os
import re
import pandas as pd
import numpy as np


TIC_INPUT   = "raw_data/shchistdat.txt"
MSCI_DM_DIR = "raw_data/MSCI DM"
MSCI_EM_DIR = "raw_data/MSCI EM"
OUTPUT_PATH = "data/tic_equity_holdings.csv"


MSCI_TO_TIC = {
    # ── Developed Markets ──────────────────────────────────────────────────────
    "australia":          "Australia",
    "austria":            "Austria",
    "belgium":            "Belgium",
    "canada":             "Canada",
    "denmark":            "Denmark",
    "finland":            "Finland",
    "france":             "France",
    "germany":            "Germany",
    "hong kong":          "Hong Kong",
    "ireland":            "Ireland",
    "israel":             "Israel",
    "italy":              "Italy",
    "japan":              "Japan",
    "netherlands":        "Netherlands",
    "new zealand":        "New Zealand",
    "norway":             "Norway",
    "portugal":           "Portugal",
    "singapore":          "Singapore",
    "spain":              "Spain",
    "sweden":             "Sweden",
    "switzerland":        "Switzerland",
    "united kingdom":     "United Kingdom (4)",
    "uk":                 "United Kingdom (4)",
    # ── Emerging Markets ───────────────────────────────────────────────────────
    "brazil":             "Brazil",
    "chile":              "Chile",
    "china":              "China",
    "colombia":           "Colombia",
    "czech republic":     "Czech Republic",
    "czech":              "Czech Republic",
    "egypt":              "Egypt",
    "greece":             "Greece",
    "hungary":            "Hungary",
    "india":              "India",
    "indonesia":          "Indonesia",
    "korea":              "Korea, South",
    "south korea":        "Korea, South",
    "kuwait":             "Kuwait",
    "malaysia":           "Malaysia",
    "mexico":             "Mexico",
    "peru":               "Peru",
    "philippines":        "Philippines",
    "poland":             "Poland",
    "qatar":              "Qatar",
    "saudi arabia":       "Saudi Arabia",
    "saudi":              "Saudi Arabia",
    "south africa":       "South Africa",
    "southafrica":        "South Africa",
    "sar":                "South Africa",   # MSCI code SAR used in some files
    "taiwan":             "Taiwan",
    "thailand":           "Thailand",
    "turkey":             "Turkey",
    "united arab emirates": "United Arab Emirates",
    "uae":                "United Arab Emirates",
}

# MSCI-Dateicode 
CODE_TO_NAME = {
    # DM
    "au":  "Australia",   "aus": "Australia",
    "at":  "Austria",     "aut": "Austria",
    "be":  "Belgium",     "bel": "Belgium",
    "can": "Canada",
    "dk":  "Denmark",     "dnk": "Denmark",
    "fi":  "Finland",     "fin": "Finland",
    "fr":  "France",      "fra": "France",
    "ge":  "Germany",     "deu": "Germany",
    "hk":  "Hong Kong",   "hkg": "Hong Kong",
    "ie":  "Ireland",     "irl": "Ireland",
    "il":  "Israel",      "isr": "Israel",
    "it":  "Italy",       "ita": "Italy",
    "jp":  "Japan",       "jpn": "Japan",
    "nl":  "Netherlands", "nld": "Netherlands",
    "nz":  "New Zealand", "nzl": "New Zealand",
    "no":  "Norway",      "nor": "Norway",
    "pt":  "Portugal",    "prt": "Portugal",
    "sg":  "Singapore",   "sgp": "Singapore",
    "es":  "Spain",       "esp": "Spain",
    "se":  "Sweden",      "swe": "Sweden",
    "ch":  "Switzerland", "che": "Switzerland",
    "uk":  "United Kingdom",
    # EM
    "br":  "Brazil",      "bra": "Brazil",
    "cl":  "Chile",       "chl": "Chile",
    "cn":  "China",       "chn": "China",
    "co":  "Colombia",    "col": "Colombia",
    "cz":  "Czech Republic", "cze": "Czech Republic",
    "eg":  "Egypt",       "egy": "Egypt",
    "gr":  "Greece",      "grc": "Greece",
    "hu":  "Hungary",     "hun": "Hungary",
    "in":  "India",       "ind": "India",
    "id":  "Indonesia",   "idn": "Indonesia",
    "kr":  "South Korea", "kor": "South Korea",
    "kw":  "Kuwait",      "kwt": "Kuwait",
    "my":  "Malaysia",    "mys": "Malaysia",
    "mx":  "Mexico",      "mex": "Mexico",
    "pe":  "Peru",        "per": "Peru",
    "ph":  "Philippines", "phl": "Philippines",
    "pl":  "Poland",      "pol": "Poland",
    "qa":  "Qatar",       "qat": "Qatar",
    "sa":  "Saudi Arabia","sau": "Saudi Arabia",
    "sar": "South Africa",
    "za":  "South Africa","zaf": "South Africa",
    "tw":  "Taiwan",      "twn": "Taiwan",
    "th":  "Thailand",    "tha": "Thailand",
    "tr":  "Turkey",      "tur": "Turkey",
    "ae":  "UAE",         "are": "UAE",
}

# Länder die grundsätzlich ausgeschlossen werden (TIC-Namen)
# USA = US-Investor selbst; Kuwait/Qatar/Saudi/UAE = nicht im Analyseuniversum
EXCLUDED_TIC_NAMES = {
    "USA", "United States", "US",
    "Kuwait",
    "Qatar",
    "Saudi Arabia",
    "United Arab Emirates",
}

# TIC-Ländername → MSCI-Spaltenname (wie in msci_indices.csv)
# Nur Länder die abweichen; alle anderen behalten ihren TIC-Namen
TIC_TO_MSCI_COL = {
    "United Kingdom (4)": "UK",
    "South Africa":        "SouthAfrica",
    "Korea, South":        "Korea",
    "Hong Kong":           "HongKong",
    "New Zealand":         "NewZealand",
    "Czech Republic":      "Czech",
}

# MSCI-Blattnamen die KEIN Ländername sind → werden ignoriert, Fallback auf Dateiname
NON_COUNTRY_SHEETS = {
    "performance data", "index data", "data", "prices", "returns",
    "sheet1", "sheet", "msci", "gross return", "total return",
}


# =============================================================================
# MSCI-Verzeichnisse scannen → Länderliste aufbauen
# =============================================================================

def get_sheet_name(path: str) -> str | None:
    """
    Liest den ersten Blattnamen aus einer Excel-Datei.
    Gibt None zurück wenn der Blattname generisch ist (z.B. 'Performance Data').
    """
    try:
        import xlrd
        wb = xlrd.open_workbook(path)
        name = wb.sheet_names()[0].strip()
    except Exception:
        try:
            from openpyxl import load_workbook
            wb = load_workbook(path, read_only=True)
            name = wb.sheetnames[0].strip()
        except Exception:
            return None
    # Generische Sheet-Namen ignorieren → Fallback auf Dateiname
    if name.lower() in NON_COUNTRY_SHEETS or re.match(r'^sheet\d*$', name.lower()):
        return None
    return name


def country_from_filename(filename: str) -> str | None:
    """
    Versucht den Ländernamen aus einem MSCI-Dateinamen zu extrahieren.
    Beispiele: MSCI_GE.xls, 1997-2024_MSCI_UK.xls, MSCI_South_Africa.xlsx
    """
    stem = os.path.splitext(filename)[0]
    # Entferne gängige Präfixe/Ziffern
    stem = re.sub(r'^\d{4}-\d{4}_', '', stem)
    stem = re.sub(r'^MSCI[_ ]?', '', stem, flags=re.IGNORECASE)
    stem = stem.replace('_', ' ').strip().lower()
    return stem if stem else None


def resolve_country(raw_name: str) -> str | None:
    """
    Gibt den normalisierten Ländernamen zurück (wie in MSCI_TO_TIC linke Seite).
    Prüft direkte Treffer, dann Code-Mapping.
    """
    if not raw_name:
        return None
    key = raw_name.strip().lower()
    # Direkter Treffer
    if key in MSCI_TO_TIC:
        return key
    # Code-Treffer → Klarname → nochmal Lookup
    if key in CODE_TO_NAME:
        clear = CODE_TO_NAME[key].lower()
        if clear in MSCI_TO_TIC:
            return clear
    # Teilstring-Suche
    for pattern in MSCI_TO_TIC:
        if pattern in key or key in pattern:
            return pattern
    return None


def scan_msci_dirs() -> dict[str, str]:
    """
    Scannt DM- und EM-Verzeichnisse.
    Gibt {TIC-Name → Dateiname (nur Info)} zurück, USA excluded.
    """
    found: dict[str, str] = {}   # TIC-Name → Quelldatei
    skipped: list[str] = []

    for directory, label in [(MSCI_DM_DIR, "DM"), (MSCI_EM_DIR, "EM")]:
        if not os.path.isdir(directory):
            print(f"  ⚠️  Verzeichnis nicht gefunden: {directory}")
            continue

        files = [f for f in os.listdir(directory)
                 if f.lower().endswith(('.xls', '.xlsx'))]

        print(f"\n  [{label}] {len(files)} Dateien gefunden in: {directory}")

        for fname in sorted(files):
            path = os.path.join(directory, fname)

            # 1) Blattname versuchen, bei Scheitern Dateiname als Fallback
            sheet = get_sheet_name(path)
            resolved = resolve_country(sheet or "") if sheet else None
            if resolved is None:
                resolved = resolve_country(country_from_filename(fname) or "")

            if resolved is None:
                skipped.append(fname)
                sheet_str = str(sheet) if sheet else "None"
                print(f"    ⚠️  Kein Mapping für: {fname!r} (Blatt: {sheet_str:30}) — übersprungen")
                continue

            tic_name = MSCI_TO_TIC[resolved]

            # Ausgeschlossene Länder (USA + GCC-Staaten außerhalb Analyseuniversum)
            if tic_name in EXCLUDED_TIC_NAMES:
                print(f"    —  {fname} → {tic_name} (excluded)")
                continue

            if tic_name in found:
                print(f"    ⚠️  Duplikat: {fname!r} → {tic_name} (bereits via {found[tic_name]})")
            else:
                found[tic_name] = fname
                print(f"    ✓  {fname!r} → {tic_name}")

    if skipped:
        print(f"\n  Nicht gemappte Dateien ({len(skipped)}):")
        for s in skipped:
            print(f"    • {s}")
        print("  → Dateinamen zu MSCI_TO_TIC oder CODE_TO_NAME hinzufügen falls nötig.")

    return found


# =============================================================================
#  TIC-Datei parsen
# =============================================================================

def parse_value(s: str) -> float | None:
    """Wandelt TIC-Wert-String in Float um."""
    s = s.strip().replace('"', '').replace(',', '')
    if s in ('', 'n.a.', '*', 'N/A'):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_tic(filepath: str, target_tic_names: set[str]) -> pd.DataFrame:
    """
    Parst shchistdat.txt und extrahiert Equity-Holdings (in Mrd. USD)
    für alle Länder in target_tic_names.
    """
    print(f"\n  Lese TIC-Datei: {filepath}")

    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        lines = f.readlines()

    # Jahres-Header-Zeile finden
    year_row_idx = None
    for i, line in enumerate(lines):
        parts = [p.strip() for p in line.split('\t')]
        if len([p for p in parts
                if re.match(r'^\d{4}$', p) and 1990 <= int(p) <= 2030]) >= 10:
            year_row_idx = i
            break

    if year_row_idx is None:
        raise ValueError("Jahres-Header in TIC-Datei nicht gefunden!")

    col_row_idx = year_row_idx + 1
    year_parts  = [p.strip() for p in lines[year_row_idx].split('\t')]
    col_parts   = [p.strip() for p in lines[col_row_idx].split('\t')]

    # Jahres-Spalten-Mapping aufbauen
    year_at_col: dict[int, int] = {}
    current_year = None
    for j, val in enumerate(year_parts):
        if re.match(r'^\d{4}$', val) and 1990 <= int(val) <= 2030:
            current_year = int(val)
        if current_year is not None:
            year_at_col[j] = current_year

    # Erste Equity-Spalte je Jahr
    equity_cols: dict[int, int] = {}   # year → col_index
    year_type_count: dict[int, int] = {}
    TYPE_SEQ = ['Total', 'Equity', 'LT Debt', 'ST Debt']
    for j, col_name in enumerate(col_parts):
        if j not in year_at_col:
            continue
        yr = year_at_col[j]
        cnt = year_type_count.get(yr, 0)
        if cnt < len(TYPE_SEQ) and TYPE_SEQ[cnt] == 'Equity':
            equity_cols[yr] = j
        year_type_count[yr] = cnt + 1

    survey_years = sorted(equity_cols.keys())
    print(f"  Survey-Jahre: {survey_years}")

    # Länder-Daten extrahieren
    # Baue schnelle Lookup-Menge aus Zielnamen (für case-insensitive Prüfung)
    target_lower = {n.lower(): n for n in target_tic_names}

    results: dict[str, dict[int, float]] = {}
    data_start = col_row_idx + 1

    for line in lines[data_start:]:
        parts = [p.strip() for p in line.split('\t')]
        if len(parts) < 3:
            continue
        country_raw = parts[1].strip().replace('"', '').strip()
        if not country_raw:
            continue

        # Direkter Treffer (exakter Name inkl. Fußnotenziffer)
        matched_key = None
        if country_raw in target_tic_names:
            matched_key = country_raw
        elif country_raw.lower() in target_lower:
            matched_key = target_lower[country_raw.lower()]
        else:
            # Teilstring ohne Fußnotenziffer prüfen: "United Kingdom (4)" → "United Kingdom"
            stripped = re.sub(r'\s*\(\d+\)\s*$', '', country_raw).strip()
            if stripped in target_tic_names:
                matched_key = stripped
            elif stripped.lower() in target_lower:
                matched_key = target_lower[stripped.lower()]

        if matched_key is None:
            continue

        country_data: dict[int, float] = {}
        for yr, col_idx in equity_cols.items():
            if col_idx < len(parts):
                val = parse_value(parts[col_idx])
                if val is not None:
                    # TIC-Datei: Millionen USD → in Milliarden umrechnen
                    country_data[yr] = round(val / 1000.0, 2)

        if country_data:
            results[matched_key] = country_data

    return pd.DataFrame(results, dtype=float)


# =============================================================================
# Nicht-gefundene Länder melden
# =============================================================================

def report_missing(target: dict[str, str], parsed: pd.DataFrame) -> None:
    found_in_tic = set(parsed.columns)
    missing = {tic: src for tic, src in target.items() if tic not in found_in_tic}
    if missing:
        print(f"\n  ⚠️  {len(missing)} Länder im TIC nicht gefunden:")
        for tic, src in sorted(missing.items()):
            print(f"    • {tic}  (MSCI-Quelle: {src})")
        print("  → Möglicherweise anderer Name in TIC-Datei. Mapping prüfen.")
    else:
        print(f"\n  ✅ Alle {len(target)} Länder in TIC gefunden.")


# =============================================================================
# MAIN
# =============================================================================

def main():
    os.makedirs("data", exist_ok=True)

    print("\n" + "=" * 60)
    print("  TIC EQUITY HOLDINGS — VOLLSTÄNDIGES MSCI UNIVERSUM")
    print("=" * 60)

    # 1. MSCI-Verzeichnisse scannen
    print("\n[1/3] MSCI-Dateien scannen ...")
    country_map = scan_msci_dirs()   # {TIC-Name → Quelldatei}

    if not country_map:
        print("\n✗ Keine Länder gefunden. Bitte Verzeichnispfade prüfen.")
        return

    print(f"\n  → {len(country_map)} Länder für TIC-Extraktion identifiziert.")

    # 2. TIC-Datei parsen
    print("\n[2/3] TIC-Datei parsen ...")
    if not os.path.exists(TIC_INPUT):
        print(f"\n✗ TIC-Datei nicht gefunden: {TIC_INPUT}")
        print("  → Herunterladen von:")
        print("    https://ticdata.treasury.gov/resource-center/data-chart-center/"
              "tic/Documents/shchistdat.txt")
        return

    df = parse_tic(TIC_INPUT, set(country_map.keys()))

    if df.empty:
        print("✗ Keine Daten extrahiert.")
        return

    # 3. Fehlende Länder melden
    report_missing(country_map, df)

    # 4. Nachbearbeitung
    df.index.name = 'Year'
    df = df.sort_index()

    # TIC-Spaltennamen → MSCI-Spaltennamen (für direkten Match mit msci_indices.csv)
    df = df.rename(columns=TIC_TO_MSCI_COL)

    # Spalten alphabetisch sortieren
    df = df.reindex(sorted(df.columns), axis=1)

    # Nicht-interpolierte Version speichern (nur echte Survey-Jahre)
    raw_path = OUTPUT_PATH.replace(".csv", "_survey_years_only.csv")
    df.to_csv(raw_path)
    print(f"\n  ✅ Survey-only gespeichert: {raw_path}")
    print(f"     {df.shape[0]} Survey-Jahre, {df.shape[1]} Länder")

    # Lücken zwischen Survey-Jahren linear interpolieren (z.B. 2002 fehlt)
    all_years = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1)
    df = df.reindex(all_years).interpolate(method='linear').round(2)
    df.index.name = 'Year'

    # 5. Ergebnis anzeigen und speichern
    n_countries = df.shape[1]
    print(f"\n[3/3] Ergebnis: {df.shape[0]} Jahre × {n_countries} Länder")
    print(f"  Länder: {list(df.columns)}")

    print(f"\n  Erste Zeilen (Equity in Mrd. USD):")
    print(df.head(6).to_string())

    df.to_csv(OUTPUT_PATH)
    print(f"\n  ✅ Gespeichert (interpoliert): {OUTPUT_PATH}")
    print(f"     {df.shape[0]} Jahre ({int(df.index.min())}–{int(df.index.max())})")

    # 6. Länderanzahl-Check
    EXPECTED_COUNTRIES = 42
    if n_countries == EXPECTED_COUNTRIES:
        print(f"\n  ✅ Länder-Check: {n_countries} Länder — wie erwartet.")
    else:
        print(f"\n  ⚠️  Länder-Check FEHLGESCHLAGEN: {n_countries} Länder gefunden, "
              f"{EXPECTED_COUNTRIES} erwartet.")
        print("     Bitte MSCI-Verzeichnisse und Exclusion-Liste prüfen.")
        diff = EXPECTED_COUNTRIES - n_countries
        print(f"     Differenz: {diff:+d} Länder")

    print("\n  Nächster Schritt: python portfolio_analysis_v2.py")
    print("=" * 60)


if __name__ == "__main__":
    main()
