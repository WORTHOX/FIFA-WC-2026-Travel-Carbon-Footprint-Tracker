"""
============================================================
extract_all.py — Master Bronze Ingestion & Provenance Logger
============================================================
PURPOSE:
    Takes ALL raw data files (Kaggle CSV, FIFA 2026 schedule,
    OpenFlights airports/routes) and converts them to Parquet
    format in the Bronze layer.
    
    Also creates a provenance_log.csv that records:
    - File name, SHA-256 hash, row count, column count
    - Timestamp of ingestion
    This lets us prove our data hasn't been tampered with.

OWNER: Prisha Kumar (M1: Days 1-3)

INPUT:  data/raw/*.csv, data/raw/*.dat
OUTPUT: data/bronze/*.parquet + data/bronze/provenance_log.csv
============================================================
"""

import pandas as pd
import hashlib
import os
from datetime import datetime

# ----------------------------------------------------------
# PATHS
# ----------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW_DIR = os.path.join(PROJECT_ROOT, "data", "raw")
BRONZE_DIR = os.path.join(PROJECT_ROOT, "data", "bronze")
REFERENCE_DIR = os.path.join(PROJECT_ROOT, "data", "reference")


def calculate_sha256(filepath):
    """
    Calculate SHA-256 hash of a file.
    
    WHY: SHA-256 is a cryptographic fingerprint. If even one
    byte of the file changes, the hash changes completely.
    This proves our raw data hasn't been modified.
    
    Parameters:
        filepath (str): Path to the file
    
    Returns:
        str: 64-character hex hash string
    """
    sha256_hash = hashlib.sha256()
    
    with open(filepath, "rb") as f:
        # Read file in small chunks (so it works for large files too)
        for chunk in iter(lambda: f.read(4096), b""):
            sha256_hash.update(chunk)
    
    return sha256_hash.hexdigest()


def ingest_csv_to_parquet(input_path, output_name, description, provenance_records):
    """
    Read a CSV file and save it as Parquet in the Bronze layer.
    Also record its provenance (hash, row count, etc.).
    
    Parameters:
        input_path (str): Full path to the raw CSV file
        output_name (str): Name for the output Parquet file (without extension)
        description (str): Human-readable description
        provenance_records (list): List to append provenance info to
    
    Returns:
        DataFrame or None if file not found
    """
    if not os.path.exists(input_path):
        print(f"  ⚠ SKIPPED (file not found): {input_path}")
        return None
    
    print(f"\n  Ingesting: {os.path.basename(input_path)}")
    
    # Calculate hash BEFORE reading (to get hash of original file)
    file_hash = calculate_sha256(input_path)
    
    # Read the CSV file
    df = pd.read_csv(input_path)
    
    # Save as Parquet (smaller file size, faster reads)
    output_path = os.path.join(BRONZE_DIR, f"{output_name}.parquet")
    df.to_parquet(output_path, index=False)
    
    # Record provenance
    file_size_kb = os.path.getsize(input_path) / 1024
    provenance_records.append({
        "file_name": os.path.basename(input_path),
        "output_parquet": f"{output_name}.parquet",
        "description": description,
        "sha256_hash": file_hash,
        "row_count": len(df),
        "column_count": len(df.columns),
        "columns": ", ".join(df.columns.tolist()),
        "file_size_kb": round(file_size_kb, 1),
        "ingested_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    })
    
    print(f"    ✓ Rows: {len(df):,} | Columns: {len(df.columns)} | Size: {file_size_kb:.1f} KB")
    print(f"    ✓ SHA-256: {file_hash[:32]}...")
    print(f"    ✓ Saved to: {output_path}")
    
    return df


def ingest_openflights_dat(input_path, output_name, column_names, description, provenance_records):
    """
    Read an OpenFlights .dat file (which is CSV without headers)
    and save it as Parquet.
    
    OpenFlights .dat files don't have column headers, so we need
    to provide the column names ourselves.
    
    Parameters:
        input_path (str): Path to the .dat file
        output_name (str): Name for output Parquet
        column_names (list): List of column names to assign
        description (str): Human-readable description
        provenance_records (list): List to append provenance info to
    
    Returns:
        DataFrame or None
    """
    if not os.path.exists(input_path):
        print(f"  ⚠ SKIPPED (file not found): {input_path}")
        return None
    
    print(f"\n  Ingesting: {os.path.basename(input_path)}")
    
    file_hash = calculate_sha256(input_path)
    
    # Read .dat file (CSV format but no headers)
    df = pd.read_csv(input_path, header=None, names=column_names, na_values="\\N")
    
    # Save as Parquet
    output_path = os.path.join(BRONZE_DIR, f"{output_name}.parquet")
    df.to_parquet(output_path, index=False)
    
    file_size_kb = os.path.getsize(input_path) / 1024
    provenance_records.append({
        "file_name": os.path.basename(input_path),
        "output_parquet": f"{output_name}.parquet",
        "description": description,
        "sha256_hash": file_hash,
        "row_count": len(df),
        "column_count": len(df.columns),
        "columns": ", ".join(df.columns.tolist()),
        "file_size_kb": round(file_size_kb, 1),
        "ingested_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    })
    
    print(f"    ✓ Rows: {len(df):,} | Columns: {len(df.columns)} | Size: {file_size_kb:.1f} KB")
    print(f"    ✓ SHA-256: {file_hash[:32]}...")
    print(f"    ✓ Saved to: {output_path}")
    
    return df


def run_extraction():
    """
    Main function: Ingest all raw datasets into Bronze Parquet files.
    """
    print("╔══════════════════════════════════════════════════════════╗")
    print("║  Master Bronze Extractor & Provenance Logger            ║")
    print("║  Owner: Prisha Kumar | Step 2b of 8                     ║")
    print("╚══════════════════════════════════════════════════════════╝")
    
    os.makedirs(BRONZE_DIR, exist_ok=True)
    provenance_records = []
    
    # ----------------------------------------------------------
    # 1. Kaggle International Football Results
    # ----------------------------------------------------------
    ingest_csv_to_parquet(
        input_path=os.path.join(RAW_DIR, "results.csv"),
        output_name="kaggle_results",
        description="Kaggle International Football Results (1872-2024)",
        provenance_records=provenance_records
    )
    
    # ----------------------------------------------------------
    # 2. FIFA 2026 Match Schedule
    #    (User needs to save the FIFA schedule as a CSV file)
    # ----------------------------------------------------------
    ingest_csv_to_parquet(
        input_path=os.path.join(RAW_DIR, "fifa_2026_schedule.csv"),
        output_name="fifa_2026_schedule",
        description="FIFA World Cup 2026 Official Match Schedule (104 matches)",
        provenance_records=provenance_records
    )
    
    # ----------------------------------------------------------
    # 3. OpenFlights Airports
    # ----------------------------------------------------------
    airport_columns = [
        "airport_id", "name", "city", "country", "iata", "icao",
        "latitude", "longitude", "altitude", "timezone", "dst",
        "tz_database", "type", "source"
    ]
    ingest_openflights_dat(
        input_path=os.path.join(RAW_DIR, "airports.dat"),
        output_name="openflights_airports",
        column_names=airport_columns,
        description="OpenFlights Airport Database (IATA codes + coordinates)",
        provenance_records=provenance_records
    )
    
    # ----------------------------------------------------------
    # 4. OpenFlights Routes
    # ----------------------------------------------------------
    route_columns = [
        "airline", "airline_id", "source_airport", "source_airport_id",
        "dest_airport", "dest_airport_id", "codeshare", "stops", "equipment"
    ]
    ingest_openflights_dat(
        input_path=os.path.join(RAW_DIR, "routes.dat"),
        output_name="openflights_routes",
        column_names=route_columns,
        description="OpenFlights Route Database (direct flight routes)",
        provenance_records=provenance_records
    )
    
    # ----------------------------------------------------------
    # 5. Reference tables (already built, just record provenance)
    # ----------------------------------------------------------
    for ref_file, desc in [
        ("dim_worldcup_venues_2010_2026.csv", "Hand-built 58-row venue-to-airport lookup"),
        ("dim_emission_factors.csv", "Clean DEFRA/EPA emission factor lookup"),
        ("dim_tournament_macro.csv", "5-tournament macro benchmark table")
    ]:
        ref_path = os.path.join(REFERENCE_DIR, ref_file)
        if os.path.exists(ref_path):
            file_hash = calculate_sha256(ref_path)
            ref_df = pd.read_csv(ref_path)
            provenance_records.append({
                "file_name": ref_file,
                "output_parquet": "reference (CSV)",
                "description": desc,
                "sha256_hash": file_hash,
                "row_count": len(ref_df),
                "column_count": len(ref_df.columns),
                "columns": ", ".join(ref_df.columns.tolist()),
                "file_size_kb": round(os.path.getsize(ref_path) / 1024, 1),
                "ingested_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            })
            print(f"\n  ✓ Reference logged: {ref_file} ({len(ref_df)} rows)")
    
    # ----------------------------------------------------------
    # Save Provenance Log
    # ----------------------------------------------------------
    provenance_df = pd.DataFrame(provenance_records)
    provenance_path = os.path.join(BRONZE_DIR, "provenance_log.csv")
    provenance_df.to_csv(provenance_path, index=False)
    
    print("\n" + "=" * 60)
    print("  BRONZE LAYER INGESTION COMPLETE ✓")
    print("=" * 60)
    print(f"  Files ingested: {len(provenance_records)}")
    print(f"  Provenance log: {provenance_path}")
    print("\n  Provenance Summary:")
    for _, rec in provenance_df.iterrows():
        print(f"    {rec['file_name']:<45} {rec['row_count']:>8,} rows")
    print("=" * 60)


# ----------------------------------------------------------
# RUN
# ----------------------------------------------------------
if __name__ == "__main__":
    run_extraction()
