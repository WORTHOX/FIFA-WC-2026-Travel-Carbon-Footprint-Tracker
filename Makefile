.PHONY: all reference extract silver gold eda spectator model test app optimize clean

# ============================================================
# FIFA WC2026 Carbon Tracker — One-Command Pipeline
# Usage: make all    (runs full pipeline)
#        make clean  (deletes generated files)
#        make app    (launches Streamlit)
# ============================================================

all: reference extract silver gold eda spectator model test
	@echo "\n=== ✓ Pipeline complete. All steps finished. ==="

reference:
	@echo ">>> [1/8] Validating reference tables (venues, factors, macro)..."
	python src/extract/build_reference_tables.py

extract:
	@echo ">>> [2/8] Enriching Kaggle data & ingesting all raw sources into Bronze..."
	python src/extract/stage_group_enricher.py
	python src/extract/extract_all.py

silver:
	@echo ">>> [3/8] Running LAG(), Haversine, Hybrid Mode Switcher → Silver..."
	python src/transform/bronze_to_silver.py

gold:
	@echo ">>> [4/8] Building Gold Kimball Star Schema (DuckDB + Parquet)..."
	python src/transform/silver_to_gold.py

eda:
	@echo ">>> [5/8] Running longitudinal statistical validation (2010-2026)..."
	python src/eda/statistical_checks.py

spectator:
	@echo ">>> [6/8] Running spectator travel model & Monte Carlo..."
	python src/models/spectator_model.py

model:
	@echo ">>> [7/8] Training Random Forest & running 2026 scenario optimizer..."
	python src/models/knockout_simulator.py
	python src/models/scenario_optimizer.py
	python src/models/train_rf_model.py

test:
	@echo ">>> [8/8] Running data validation tests..."
	python -m pytest tests/ -v --tb=short

app:
	@echo ">>> Launching WC26 Carbon Telemetry Cockpit..."
	python3 -m app.server

streamlit:
	@echo ">>> Launching Legacy Streamlit Prototype..."
	streamlit run app/streamlit_app.py

optimize:
	@echo ">>> Running the fixed-host 2026 venue assignment optimizer..."
	python3 venue_optimizer.py

clean:
	rm -rf data/bronze/*.parquet data/silver/*.parquet data/gold/*.parquet data/gold/*.duckdb
	rm -f data/bronze/provenance_log.csv
	@echo "✓ Cleaned all generated files."
