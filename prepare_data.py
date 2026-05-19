# =============================================================================
# prepare_data.py  (v3 – vollständiges MSCI DM+EM Universum, auto-scan)
# Datenaufbereitung für die Bachelorarbeit
#
# Ausführen:  python prepare_data.py
# Benötigt:   pip install pandas xlrd openpyxl
#
# Erzeugt:
#   data/msci_indices.csv    ← MSCI Country Indices, 42 Länder, monatlich, USD GTR
#   data/TB3MS.csv           ← US 3-Month T-Bill Rate
#
# TIC-Daten werden separat über parse_tic_official.py erzeugt.
#
# Verzeichnisstruktur:
#   raw_data/MSCI DM/        ← MSCI Developed Market .xls/.xlsx Dateien
#   raw_data/MSCI EM/        ← MSCI Emerging Market .xls/.xlsx Dateien
#   raw_data/TB3MS.csv       ← FRED TB3MS Zeitreihe
# =============================================================================

import os
import re
import warnings
import pandas as pd
import numpy as np

warnings.filterwarnings("ignore", category=UserWarning)

# ── Pfade ──────────────────────────────────────────────────────────────────────
MSCI_DM_DIR = "raw_data/MSCI DM"
MSCI_EM_DIR = "raw_data/MSCI EM"
INPUT_DIR   = "raw_data/"
OUTPUT_DIR  = "data/"

# ── Analyse-Zeitraum ───────────────────────────────────────────────────────────
REQUIRED_START = pd.Period("2000-12", freq="M")   # für 1. Rendite Jan 2001
REQUIRED_END   = pd.Period("2024-12", freq="M")
EXPECTED_COUNTRIES = 42

# ── Ausgeschlossene Länder (kanonischer Name) ──────────────────────────────────
EXCLUDED_COUNTRIES = {"USA", "Kuwait", "Qatar", "SaudiArabia", "UAE"}

# ── Kanonische MSCI-Spaltennamen ───────────────────────────────────────────────
# Roher Name (lowercase) → Spaltenname in msci_indices.csv
# Muss zu den TIC_TO_MSCI_COL-Einträgen in parse_tic_official.py passen
CANONICAL = {
    # ── Developed Markets ──────────────────────────────────────────────────────
    "australia":          "Australia",
    "austria":            "Austria",
    "belgium":            "Belgium",
    "canada":             "Canada",
    "denmark":            "Denmark",
    "finland":            "Finland",
    "france":             "France",
    "germany":            "Germany",
    "hong kong":          "HongKong",
    "hongkong":           "HongKong",
    "ireland":            "Ireland",
    "israel":             "Israel",
    "italy":              "Italy",
    "japan":              "Japan",
    "netherlands":        "Netherlands",
    "new zealand":        "NewZealand",
    "newzealand":         "NewZealand",
    "norway":             "Norway",
    "portugal":           "Portugal",
    "singapore":          "Singapore",
    "spain":              "Spain",
    "sweden":             "Sweden",
    "switzerland":        "Switzerland",
    "united kingdom":     "UK",
    "uk":                 "UK",
    # ── Excluded DM ────────────────────────────────────────────────────────────
    "usa":                "USA",
    "united states":      "USA",
    # ── Emerging Markets ───────────────────────────────────────────────────────
    "brazil":             "Brazil",
    "chile":              "Chile",
    "china":              "China",
    "colombia":           "Colombia",
    "czech republic":     "Czech",
    "czechrepublic":      "Czech",
    "czech":              "Czech",
    "egypt":              "Egypt",
    "greece":             "Greece",
    "hungary":            "Hungary",
    "india":              "India",
    "indonesia":          "Indonesia",
    "korea":              "Korea",
    "south korea":        "Korea",
    "southkorea":         "Korea",
    # ── Excluded EM ────────────────────────────────────────────────────────────
    "kuwait":             "Kuwait",
    "malaysia":           "Malaysia",
    "mexico":             "Mexico",
    "peru":               "Peru",
    "philippines":        "Philippines",
    "poland":             "Poland",
    "qatar":              "Qatar",
    "saudi arabia":       "SaudiArabia",
    "saudiarabia":        "SaudiArabia",
    "south africa":       "SouthAfrica",
    "southafrica":        "SouthAfrica",
    "taiwan":             "Taiwan",
    "thailand":           "Thailand",
    "turkey":             "Turkey",
    "united arab emirates": "UAE",
    "uae":                "UAE",
}

# Dateicode → kanonischer Name (für reine Code-basierte Dateinamen)
CODE_TO_CANONICAL = {
    # DM
    "au": "Australia",  "aus": "Australia",
    "at": "Austria",    "aut": "Austria",
    "be": "Belgium",    "bel": "Belgium",
    "can": "Canada",
    "dk": "Denmark",    "dnk": "Denmark",
    "fi": "Finland",    "fin": "Finland",
    "fr": "France",     "fra": "France",
    "ge": "Germany",    "deu": "Germany",
    "hk": "HongKong",   "hkg": "HongKong",
    "ie": "Ireland",    "irl": "Ireland",
    "il": "Israel",     "isr": "Israel",
    "it": "Italy",      "ita": "Italy",
    "jp": "Japan",      "jpn": "Japan",
    "nl": "Netherlands","nld": "Netherlands",
    "nz": "NewZealand", "nzl": "NewZealand",
    "no": "Norway",     "nor": "Norway",
    "pt": "Portugal",   "prt": "Portugal",
    "sg": "Singapore",  "sgp": "Singapore",
    "es": "Spain",      "esp": "Spain",
    "se": "Sweden",     "swe": "Sweden",
    "ch": "Switzerland","che": "Switzerland",
    "uk": "UK",         "gbr": "UK",
    "usa": "USA",       "us": "USA",
    # EM
    "br": "Brazil",     "bra": "Brazil",
    "cl": "Chile",      "chl": "Chile",
    "cn": "China",      "chn": "China",
    "co": "Colombia",   "col": "Colombia",
    "cz": "Czech",      "cze": "Czech",
    "eg": "Egypt",      "egy": "Egypt",
    "gr": "Greece",     "grc": "Greece",
    "hu": "Hungary",    "hun": "Hungary",
    "in": "India",      "ind": "India",
    "id": "Indonesia",  "idn": "Indonesia",
    "kr": "Korea",      "kor": "Korea",
    "kw": "Kuwait",     "kwt": "Kuwait",
    "my": "Malaysia",   "mys": "Malaysia",
    "mx": "Mexico",     "mex": "Mexico",
    "pe": "Peru",       "per": "Peru",
    "ph": "Philippines","phl": "Philippines",
    "pl": "Poland",     "pol": "Poland",
    "qa": "Qatar",      "qat": "Qatar",
    "sa": "SaudiArabia","sau": "SaudiArabia",
    "sar": "SouthAfrica",
    "za": "SouthAfrica","zaf": "SouthAfrica",
    "tw": "Taiwan",     "twn": "Taiwan",
    "th": "Thailand",   "tha": "Thailand",
    "tr": "Turkey",     "tur": "Turkey",
    "ae": "UAE",        "are": "UAE",
}

# Sheet-Namen die KEIN Ländername sind → Fallback auf Dateiname
NON_COUNTRY_SHEETS = {
    "performance data", "index data", "data", "prices", "returns",
    "sheet1", "sheet", "msci", "gross return", "total return",
    "nav", "price", "index levels",
}

# Keywords die in Metadaten-Zeilen auf USD Gross Standard hinweisen
VALIDATE_KEYWORDS = {
    "gross":    "Gross Total Return",
    "usd":      "USD denomination",
    "standard": "Standard (Large+Mid Cap)",
}


# =============================================================================
# HILFSFUNKTIONEN: Ländererkennung
# =============================================================================

def get_sheet_name(path: str) -> str | None:
    """
    Liest den ersten Blattnamen aus einer Excel-Datei.
    Gibt None zurück wenn der Name generisch ist (z.B. 'Performance Data').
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
    if name.lower() in NON_COUNTRY_SHEETS or re.match(r'^sheet\d*$', name.lower()):
        return None
    return name


def country_from_filename(filename: str) -> str | None:
    """
    Extrahiert den Ländernamen aus einem MSCI-Dateinamen.
    Beispiele: 1997-2024_MSCI_UK.xls → 'uk'
               MSCI_South_Africa.xlsx → 'south africa'
    """
    stem = os.path.splitext(filename)[0]
    stem = re.sub(r'^\d{4}-\d{4}[_\s]', '', stem)
    stem = re.sub(r'^MSCI[_\s]?', '', stem, flags=re.IGNORECASE)
    stem = stem.replace('_', ' ').strip().lower()
    return stem if stem else None


def resolve_canonical(raw: str | None) -> str | None:
    """
    Gibt den kanonischen Spaltennamen zurück.
    Prüft: direkt → Code-Mapping → Teilstring.
    """
    if not raw:
        return None
    key = raw.strip().lower()
    if key in CANONICAL:
        return CANONICAL[key]
    if key in CODE_TO_CANONICAL:
        canon = CODE_TO_CANONICAL[key]
        return canon
    # Teilstring-Suche (z.B. 'korea south' findet 'south korea')
    for pattern, canon in CANONICAL.items():
        if pattern in key or key in pattern:
            return canon
    return None


def detect_country(path: str, fname: str) -> str | None:
    """
    Erkennt Ländername: zuerst Sheet-Name, dann Dateiname als Fallback.
    Gibt kanonischen Spaltennamen zurück (z.B. 'UK', 'SouthAfrica').
    """
    sheet = get_sheet_name(path)
    canon = resolve_canonical(sheet) if sheet else None
    if canon is None:
        canon = resolve_canonical(country_from_filename(fname))
    return canon


# =============================================================================
# HILFSFUNKTION: MSCI-Datei lesen
# =============================================================================

def read_msci_file(path: str, country: str) -> pd.Series | None:
    """
    Liest eine MSCI-Excel-Datei (XLS oder XLSX).
    Sucht die Zeile mit 'Date' als Spaltenheader, liest Date + Value.
    Gibt monatliche Indexwerte als Series zurück.
    """
    ext = os.path.splitext(path)[1].lower()
    engine = "xlrd" if ext == ".xls" else "openpyxl"

    try:
        raw = pd.read_excel(path, engine=engine, header=None)
    except Exception as e:
        print(f"    ⚠️  Lesefehler {path}: {e}")
        return None

    # Zeile mit 'Date' im ersten String-Feld finden
    hrow = None
    for i, row in raw.iterrows():
        if str(row.iloc[0]).strip() == "Date":
            hrow = i
            break
    if hrow is None:
        # Fallback: Spalte die 'Date' enthält
        for i, row in raw.iterrows():
            if any("Date" in str(v) for v in row.values):
                hrow = i
                break
    if hrow is None:
        print(f"    ⚠️  'Date'-Header nicht gefunden: {path}")
        return None

    try:
        df = pd.read_excel(path, engine=engine, header=None, skiprows=hrow + 1)
    except Exception as e:
        print(f"    ⚠️  Lesefehler ab Header {path}: {e}")
        return None

    df.columns = range(len(df.columns))
    df = df[[0, 1]].copy()
    df.columns = ["Date", "Value"]

    # Metadaten-/Copyright-Zeilen entfernen
    df = df[df["Date"].apply(
        lambda x: isinstance(x, str)
        and len(str(x)) > 5
        and "Copyright" not in str(x)
        and "MSCI" not in str(x)
        and "Source" not in str(x)
    )].copy()

    df["Date"]  = pd.to_datetime(df["Date"], format="%b %d, %Y", errors="coerce")
    df["Value"] = pd.to_numeric(
        df["Value"].astype(str).str.replace(",", ""), errors="coerce"
    )
    df = df.dropna()

    if df.empty:
        print(f"    ⚠️  Keine gültigen Daten in: {path}")
        return None

    s = df.set_index("Date")["Value"]
    s.name = country
    return s


# =============================================================================
# HILFSFUNKTION: USD/Gross/Standard Validierung
# =============================================================================

def validate_index_type(path: str, country: str) -> list[str]:
    """
    Liest die ersten ~20 Zeilen einer MSCI-Datei und prüft ob
    'Gross', 'USD' und 'Standard' in den Metadaten auftauchen.
    Gibt eine Liste von Warnungen zurück (leer = alles OK).
    """
    warnings_out = []
    ext = os.path.splitext(path)[1].lower()
    engine = "xlrd" if ext == ".xls" else "openpyxl"

    try:
        raw = pd.read_excel(path, engine=engine, header=None, nrows=20)
        metadata = " ".join(
            str(v).lower()
            for row in raw.values
            for v in row
            if pd.notna(v)
        )
        for kw, label in VALIDATE_KEYWORDS.items():
            if kw not in metadata:
                warnings_out.append(f"{country}: '{label}' nicht in Metadaten gefunden")
    except Exception:
        pass  # Wenn Lesen scheitert, überspringen
    return warnings_out


# =============================================================================
#  MSCI-Daten kombinieren
# =============================================================================

def build_msci_csv() -> pd.DataFrame | None:
    print("\n▶  SCHRITT 1/2: MSCI-Daten kombinieren")
    print("-" * 60)

    dfs: dict[str, pd.Series] = {}
    excluded_log: list[str]   = []
    skipped_log:  list[str]   = []
    validation_warnings: list[str] = []

    for directory, label in [(MSCI_DM_DIR, "DM"), (MSCI_EM_DIR, "EM")]:
        if not os.path.isdir(directory):
            print(f"    ⚠️  Verzeichnis nicht gefunden: {directory}")
            continue

        files = sorted([
            f for f in os.listdir(directory)
            if f.lower().endswith((".xls", ".xlsx"))
        ])
        print(f"\n  [{label}] {len(files)} Dateien in: {directory}")

        for fname in files:
            path = os.path.join(directory, fname)

            # 1. Ländernamen erkennen
            country = detect_country(path, fname)
            if country is None:
                skipped_log.append(f"{fname} (kein Mapping)")
                print(f"    ⚠️  Kein Mapping: {fname!r} → übersprungen")
                continue

            # 2. Ausschluss prüfen
            if country in EXCLUDED_COUNTRIES:
                excluded_log.append(country)
                print(f"    —   {fname!r} → {country} (excluded)")
                continue

            # 3. Duplikat prüfen
            if country in dfs:
                print(f"    ⚠️  Duplikat: {fname!r} → {country} (bereits geladen)")
                continue

            # 4. USD/Gross/Standard validieren
            warns = validate_index_type(path, country)
            validation_warnings.extend(warns)

            # 5. Daten lesen
            s = read_msci_file(path, country)
            if s is None:
                skipped_log.append(f"{fname} (Lesefehler)")
                continue

            dfs[country] = s
            print(
                f"    ✓  {fname!r} → {country}: "
                f"{len(s)} Monate "
                f"({s.index.min().strftime('%Y-%m')} – {s.index.max().strftime('%Y-%m')})"
            )

    if not dfs:
        print("\n  ✗ Keine Daten geladen. Verzeichnispfade prüfen.")
        return None

    # ── DataFrame zusammensetzen ──────────────────────────────────────────────
    combined = pd.DataFrame(dfs)
    combined.index = pd.DatetimeIndex(combined.index).to_period("M").to_timestamp("M")
    combined = combined.sort_index()
    combined.index.name = "Date"
    combined = combined.reindex(sorted(combined.columns), axis=1)

    # ── Validierungswarnungen ausgeben ────────────────────────────────────────
    if validation_warnings:
        print(f"\n  ⚠️  Validierungswarnungen ({len(validation_warnings)}):")
        for w in validation_warnings:
            print(f"    • {w}")
    else:
        print("\n  ✅ Alle Dateien enthalten Gross/USD/Standard-Hinweise.")

    # ── Datumsprüfung ─────────────────────────────────────────────────────────
    print("\n  Datumsprüfung:")
    idx_p = combined.index.to_period("M")
    for country in combined.columns:
        col = combined[country].dropna()
        if col.empty:
            continue
        col_p = col.index.to_period("M")
        if col_p.min() > REQUIRED_START:
            print(f"    ⚠️  {country}: Daten starten erst {col_p.min()} "
                  f"(benötigt: ≤ {REQUIRED_START})")
        if col_p.max() < REQUIRED_END:
            print(f"    ⚠️  {country}: Daten enden bei {col_p.max()} "
                  f"(benötigt: ≥ {REQUIRED_END})")

    # ── Missing-Value-Prüfung im Analysezeitraum ──────────────────────────────
    analysis_mask = (
        (idx_p >= pd.Period("2001-01", freq="M")) &
        (idx_p <= REQUIRED_END)
    )
    analysis_data = combined.loc[analysis_mask]
    missing_cols  = analysis_data.columns[analysis_data.isna().any()].tolist()
    if missing_cols:
        print(f"\n  ⚠️  Fehlende Werte im Analysezeitraum 2001–2024:")
        for c in missing_cols:
            n = analysis_data[c].isna().sum()
            print(f"    • {c}: {n} fehlende Monatswerte")
    else:
        print("  ✅ Keine fehlenden Monatswerte im Analysezeitraum (2001-01 – 2024-12).")

    # ── Speichern ─────────────────────────────────────────────────────────────
    out = os.path.join(OUTPUT_DIR, "msci_indices.csv")
    combined.to_csv(out, date_format="%Y-%m")

    n = len(combined.columns)
    print(f"\n  Gespeichert: {out}")
    print(f"    {combined.shape[0]} Monate × {n} Länder")
    print(f"    Zeitraum: {combined.index.min().strftime('%Y-%m')} – "
          f"{combined.index.max().strftime('%Y-%m')}")
    print(f"    Länder: {list(combined.columns)}")

    # ── 42-Länder-Check ───────────────────────────────────────────────────────
    if n == EXPECTED_COUNTRIES:
        print(f"\n  ✅ Länder-Check: {n} Länder — wie erwartet.")
    else:
        diff = n - EXPECTED_COUNTRIES
        print(f"\n  ⚠️  Länder-Check FEHLGESCHLAGEN: {n} gefunden, "
              f"{EXPECTED_COUNTRIES} erwartet (Differenz: {diff:+d}).")
        if skipped_log:
            print(f"     Nicht gemappt/übersprungen: {skipped_log}")
        print("     MSCI-Verzeichnisse und Exclusion-Liste prüfen.")

    if excluded_log:
        excl_unique = sorted(set(excluded_log))
        print(f"\n  Ausgeschlossene Länder: {excl_unique}")
    if skipped_log:
        print(f"  Übersprungene Dateien:  {skipped_log}")

    return combined


# =============================================================================
# T-Bill Rate
# =============================================================================

def build_tbill_csv() -> pd.DataFrame | None:
    print("\n▶  SCHRITT 2/2: T-Bill Rate (TB3MS)")
    print("-" * 60)

    path = os.path.join(INPUT_DIR, "TB3MS.csv")
    if not os.path.exists(path):
        print(f"    ⚠️  Nicht gefunden: {path}")
        print("       → Bitte von https://fred.stlouisfed.org/series/TB3MS herunterladen")
        return None

    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]

    date_col = next((c for c in df.columns if "date" in c.lower()), None)
    val_col  = next(
        (c for c in df.columns if "TB3MS" in c.upper() or "rate" in c.lower()),
        None
    )
    if date_col is None or val_col is None:
        print(f"    ⚠️  Spalten DATE/TB3MS nicht erkannt. Gefunden: {list(df.columns)}")
        return None

    df = df[[date_col, val_col]].copy()
    df.columns = ["DATE", "TB3MS"]
    df["DATE"]  = pd.to_datetime(df["DATE"])
    df["TB3MS"] = pd.to_numeric(df["TB3MS"], errors="coerce")
    df = df.dropna().sort_values("DATE")

    out = os.path.join(OUTPUT_DIR, "TB3MS.csv")
    df.to_csv(out, index=False)

    print(f"    ✅ Gespeichert: {out}")
    print(f"       {len(df)} Monate "
          f"({df['DATE'].min().date()} – {df['DATE'].max().date()})")
    return df


# =============================================================================
# MAIN
# =============================================================================

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("\n" + "=" * 60)
    print("  DATENAUFBEREITUNG – BACHELORARBEIT PORTFOLIOALLOKATION")
    print("  MSCI DM+EM Universum (42 Länder, USD GTR, 2001–2024)")
    print("=" * 60)
    print(f"  MSCI DM:  {os.path.abspath(MSCI_DM_DIR)}")
    print(f"  MSCI EM:  {os.path.abspath(MSCI_EM_DIR)}")
    print(f"  Output:   {os.path.abspath(OUTPUT_DIR)}")
    print(f"  Excluded: {sorted(EXCLUDED_COUNTRIES)}")

    msci = build_msci_csv()
    tb   = build_tbill_csv()

    print("\n" + "=" * 60)
    print("  ZUSAMMENFASSUNG")
    print("=" * 60)

    if msci is not None:
        n = len(msci.columns)
        status = "✅" if n == EXPECTED_COUNTRIES else "⚠️ "
        print(f"  {status} MSCI: {n}/{EXPECTED_COUNTRIES} Länder exportiert")
    else:
        print("  ✗  MSCI: keine Daten erzeugt")

    if tb is not None:
        print(f"  ✅ TB3MS: {len(tb)} Monate geladen")
    else:
        print("  ⚠️  TB3MS: nicht gefunden (wird in portfolio_analysis_v2.py von FRED geladen)")

    print()
    print("  TIC-Daten: → python parse_tic_official.py")
    print("  Analyse:   → python portfolio_analysis_v2.py")
    print("=" * 60)


if __name__ == "__main__":
    main()
