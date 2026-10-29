"""
============================================================
train_rf_model.py — Random Forest Carbon & Fatigue Predictor
============================================================
PURPOSE:
    Trains a Random Forest model on historical 2010-2022 travel
    legs to predict:
    - Model A: Per-leg CO2e emissions
    - Model B: Travel fatigue burden score
    
    Uses Leave-One-Tournament-Out cross-validation (LOTO CV)
    so we train on 3 tournaments and test on the 4th.

OWNER: Prisha Kumar & Aryan Dalvi (M4: Days 10-12)

INPUT:  data/silver/silver_team_travel_legs.parquet
OUTPUT: data/gold/rf_leg_co2e_model.pkl
        data/gold/rf_model_evaluation.csv
============================================================
"""

import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score, mean_absolute_error, mean_squared_error
import joblib
import os

# ----------------------------------------------------------
# PATHS
# ----------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SILVER_DIR = os.path.join(PROJECT_ROOT, "data", "silver")
GOLD_DIR = os.path.join(PROJECT_ROOT, "data", "gold")


def prepare_features(legs):
    """
    Prepare the feature matrix (X) and target (y) for training.
    
    FEATURES (what the model sees):
    1. distance_km — the main driver of emissions
    2. rest_days — more rest = less fatigue
    3. stage_ordinal — later stages = higher stakes
    4. is_group_stage — binary: group stage or knockout?
    
    TARGET (what the model predicts):
    - team_co2e_kg — the carbon emission for each travel leg
    """
    print("\n--- Preparing Features ---")
    
    df = legs.copy()
    
    # --- Feature Engineering ---
    
    # Stage ordinal: convert stage name to a number
    stage_map = {
        "Group Stage": 1,
        "Round of 32": 2,
        "Round of 16": 3,
        "Quarter-finals": 4,
        "Semi-finals": 5,
        "Third-place": 6,
        "Final": 7,
    }
    df["stage_ordinal"] = df["stage"].map(stage_map).fillna(1)
    
    # Binary feature: is this a group stage match?
    df["is_group_stage"] = (df["stage"] == "Group Stage").astype(int)
    
    # Fill any missing values with 0 (simple approach)
    feature_columns = [
        "distance_km",
        "rest_days",
        "stage_ordinal",
        "is_group_stage",
        "stadium_distance_km",
        "burden_ratio",
    ]
    
    # Keep only rows that have the target variable
    df = df[df["team_co2e_kg"].notna()].copy()
    
    # Keep only columns that exist
    available_features = [c for c in feature_columns if c in df.columns]
    
    X = df[available_features].fillna(0)
    y = df["team_co2e_kg"]
    
    print(f"  Features used: {available_features}")
    print(f"  Training samples: {len(X)}")
    print(f"  Target: team_co2e_kg (mean = {y.mean():,.0f}, std = {y.std():,.0f})")
    
    return X, y, df["tournament_year"], available_features


def loto_cross_validation(X, y, years, feature_names):
    """
    Leave-One-Tournament-Out Cross-Validation (LOTO CV).
    
    HOW IT WORKS:
    - Fold 1: Train on 2014+2018+2022, Test on 2010
    - Fold 2: Train on 2010+2018+2022, Test on 2014
    - Fold 3: Train on 2010+2014+2022, Test on 2018
    - Fold 4: Train on 2010+2014+2018, Test on 2022
    
    WHY LOTO?
    Normal random train/test splits might leak information
    across tournaments. LOTO ensures we're testing the model
    on a completely unseen tournament — the hardest possible test.
    
    Returns:
        dict with evaluation metrics and the best model
    """
    print("\n--- LOTO Cross-Validation ---")
    
    unique_years = sorted(years.unique())
    fold_results = []
    best_model = None
    best_r2 = -999
    
    print(f"\n  {'Fold':<6} {'Test Year':<11} {'Train N':<9} {'Test N':<8} {'R²':<8} {'MAE':<12} {'RMSE':<12}")
    print("  " + "-" * 66)
    
    for fold, test_year in enumerate(unique_years, 1):
        # Split data
        train_mask = years != test_year
        test_mask = years == test_year
        
        X_train = X[train_mask]
        y_train = y[train_mask]
        X_test = X[test_mask]
        y_test = y[test_mask]
        
        if len(X_test) == 0 or len(X_train) == 0:
            continue
        
        # Train Random Forest
        rf = RandomForestRegressor(
            n_estimators=300,
            max_depth=20,
            min_samples_leaf=5,
            random_state=42,
            n_jobs=-1,  # Use all CPU cores
        )
        rf.fit(X_train, y_train)
        
        # Predict
        y_pred = rf.predict(X_test)
        
        # Evaluate
        r2 = r2_score(y_test, y_pred)
        mae = mean_absolute_error(y_test, y_pred)
        rmse = np.sqrt(mean_squared_error(y_test, y_pred))
        
        fold_results.append({
            "fold": fold,
            "test_year": test_year,
            "train_size": len(X_train),
            "test_size": len(X_test),
            "r2": r2,
            "mae": mae,
            "rmse": rmse,
        })
        
        print(f"  {fold:<6} {test_year:<11} {len(X_train):<9} {len(X_test):<8} {r2:<8.4f} {mae:<12,.0f} {rmse:<12,.0f}")
        
        # Keep the best model
        if r2 > best_r2:
            best_r2 = r2
            best_model = rf
    
    # Summary statistics
    results_df = pd.DataFrame(fold_results)
    mean_r2 = results_df["r2"].mean()
    mean_mae = results_df["mae"].mean()
    std_r2 = results_df["r2"].std()
    
    print(f"\n  LOTO CV Summary:")
    print(f"    Mean R² = {mean_r2:.4f} ± {std_r2:.4f}")
    print(f"    Mean MAE = {mean_mae:,.0f} kg CO2e")
    
    return best_model, results_df


def baseline_comparison(X, y, years):
    """
    Compare Random Forest against simpler baselines.
    
    Baseline 1: Linear Regression
    Baseline 2: Simple distance × factor lookup
    """
    print("\n--- Baseline Comparison ---")
    
    # Use 2022 as test set
    train_mask = years != 2022
    test_mask = years == 2022
    
    if test_mask.sum() == 0:
        print("  ⚠ No 2022 data for baseline comparison")
        return
    
    X_train, y_train = X[train_mask], y[train_mask]
    X_test, y_test = X[test_mask], y[test_mask]
    
    # Baseline 1: Linear Regression
    lr = LinearRegression()
    lr.fit(X_train, y_train)
    lr_pred = lr.predict(X_test)
    lr_r2 = r2_score(y_test, lr_pred)
    lr_mae = mean_absolute_error(y_test, lr_pred)
    
    # Baseline 2: Random Forest
    rf = RandomForestRegressor(n_estimators=300, max_depth=20, random_state=42, n_jobs=-1)
    rf.fit(X_train, y_train)
    rf_pred = rf.predict(X_test)
    rf_r2 = r2_score(y_test, rf_pred)
    rf_mae = mean_absolute_error(y_test, rf_pred)
    
    print(f"  {'Model':<25} {'R²':<10} {'MAE (kg)':<12}")
    print("  " + "-" * 47)
    print(f"  {'Linear Regression':<25} {lr_r2:<10.4f} {lr_mae:<12,.0f}")
    print(f"  {'Random Forest':<25} {rf_r2:<10.4f} {rf_mae:<12,.0f}")
    
    improvement = ((lr_mae - rf_mae) / lr_mae * 100) if lr_mae > 0 else 0
    print(f"\n  RF improves MAE by {improvement:.1f}% over Linear Regression")


def feature_importance(model, feature_names):
    """
    Show which features matter most (Gini importance).
    
    HOW IT WORKS:
    The Random Forest tracks how much each feature reduces
    prediction error across all 300 trees. Features that
    split the data more effectively get higher importance.
    """
    print("\n--- Feature Importance (Gini) ---")
    
    importances = model.feature_importances_
    sorted_idx = np.argsort(importances)[::-1]
    
    print(f"\n  {'Rank':<6} {'Feature':<25} {'Importance':<12}")
    print("  " + "-" * 43)
    for rank, idx in enumerate(sorted_idx, 1):
        bar = "█" * int(importances[idx] * 40)
        print(f"  {rank:<6} {feature_names[idx]:<25} {importances[idx]:<12.4f} {bar}")


def run_rf_trainer():
    """Main function: train Random Forest with LOTO CV."""
    print("╔══════════════════════════════════════════════════════════╗")
    print("║  Random Forest CO2e Predictor                           ║")
    print("║  Owner: Prisha & Aryan | Step 7c of 8                   ║")
    print("╚══════════════════════════════════════════════════════════╝")
    
    os.makedirs(GOLD_DIR, exist_ok=True)
    
    # Load data
    path = os.path.join(SILVER_DIR, "silver_team_travel_legs.parquet")
    if not os.path.exists(path):
        print("  ⚠ Silver data not found. Run bronze_to_silver.py first.")
        return
    
    legs = pd.read_parquet(path)
    
    # Keep only historical data for training
    historical = legs[legs["tournament_year"].isin([2010, 2014, 2018, 2022])].copy()
    print(f"\n  Historical training data: {len(historical)} legs")
    
    if len(historical) < 10:
        print("  ⚠ Not enough data to train model. Need historical legs.")
        return
    
    # Prepare features
    X, y, years, feature_names = prepare_features(historical)
    
    # Run LOTO CV
    best_model, cv_results = loto_cross_validation(X, y, years, feature_names)
    
    # Baseline comparison
    baseline_comparison(X, y, years)
    
    # Feature importance
    if best_model is not None:
        feature_importance(best_model, feature_names)
        
        # Save the model
        model_path = os.path.join(GOLD_DIR, "rf_leg_co2e_model.pkl")
        joblib.dump(best_model, model_path)
        print(f"\n  ✓ Model saved: {model_path}")
    
    # Save evaluation results
    eval_path = os.path.join(GOLD_DIR, "rf_model_evaluation.csv")
    cv_results.to_csv(eval_path, index=False)
    print(f"  ✓ Evaluation saved: {eval_path}")
    
    print("\n" + "=" * 60)
    print("  RANDOM FOREST TRAINING COMPLETE ✓")
    print("=" * 60)


if __name__ == "__main__":
    run_rf_trainer()
