"""
Earnings Prediction Model

Trains and evaluates a model to predict a company's quarterly earnings
using financial and market features. Compares multiple approaches:
  1. Linear Regression (baseline)
  2. Random Forest
  3. Gradient Boosting (best performer)
"""

import os

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.preprocessing import StandardScaler

from generate_data import generate_company_data

TARGET = "earnings"

FEATURES = [
    "revenue",
    "cogs",
    "gross_profit",
    "rd_spend",
    "sga_expense",
    "operating_income",
    "interest_expense",
    "interest_rate",
    "market_index",
    "sector_sentiment",
    "prev_revenue",
    "prev_earnings",
    "prev_operating_income",
    "earnings_growth",
]


def prepare_data(df):
    """Split into time-based train/test sets (last 4 quarters = test)."""
    max_year = df["year"].max()
    max_q = df.loc[df["year"] == max_year, "quarter"].max()

    # Test set: last 4 quarters
    cutoff_q = (max_year * 4 + max_q) - 4
    cutoff_year = cutoff_q // 4
    cutoff_quarter = cutoff_q % 4 or 4
    if cutoff_q % 4 == 0:
        cutoff_year -= 1

    train = df[(df["year"] < cutoff_year) |
               ((df["year"] == cutoff_year) & (df["quarter"] <= cutoff_quarter))]
    test = df[(df["year"] > cutoff_year) |
              ((df["year"] == cutoff_year) & (df["quarter"] > cutoff_quarter))]

    X_train, y_train = train[FEATURES], train[TARGET]
    X_test, y_test = test[FEATURES], test[TARGET]

    return X_train, X_test, y_train, y_test


def evaluate_model(name, model, X_train, X_test, y_train, y_test):
    """Train a model and print evaluation metrics."""
    model.fit(X_train, y_train)
    preds = model.predict(X_test)

    metrics = {
        "MAE": mean_absolute_error(y_test, preds),
        "RMSE": np.sqrt(mean_squared_error(y_test, preds)),
        "R2": r2_score(y_test, preds),
    }

    print(f"\n{'=' * 50}")
    print(f"  {name}")
    print(f"{'=' * 50}")
    for metric, value in metrics.items():
        print(f"  {metric:>6}: {value:>12.4f}")

    return model, metrics, preds


def cross_validate(model, X, y, n_splits=5):
    """Run time-series cross-validation."""
    tscv = TimeSeriesSplit(n_splits=n_splits)
    scores = {"MAE": [], "RMSE": [], "R2": []}

    for train_idx, val_idx in tscv.split(X):
        X_tr, X_val = X.iloc[train_idx], X.iloc[val_idx]
        y_tr, y_val = y.iloc[train_idx], y.iloc[val_idx]

        model.fit(X_tr, y_tr)
        preds = model.predict(X_val)

        scores["MAE"].append(mean_absolute_error(y_val, preds))
        scores["RMSE"].append(np.sqrt(mean_squared_error(y_val, preds)))
        scores["R2"].append(r2_score(y_val, preds))

    print(f"\n  Cross-Validation (Time Series, {n_splits} splits):")
    for metric, vals in scores.items():
        print(f"    {metric:>6}: {np.mean(vals):.4f} (+/- {np.std(vals):.4f})")

    return scores


def show_feature_importance(model, feature_names, top_n=10):
    """Display top feature importances for tree-based models."""
    if not hasattr(model, "feature_importances_"):
        return
    importances = model.feature_importances_
    indices = np.argsort(importances)[::-1][:top_n]

    print(f"\n  Top {top_n} Feature Importances:")
    for rank, idx in enumerate(indices, 1):
        print(f"    {rank:>2}. {feature_names[idx]:<25} {importances[idx]:.4f}")


def main():
    # Generate or load data
    os.makedirs("data", exist_ok=True)
    data_path = "data/company_financials.csv"

    if os.path.exists(data_path):
        df = pd.read_csv(data_path)
        print(f"Loaded {len(df)} records from {data_path}")
    else:
        df = generate_company_data()
        df.to_csv(data_path, index=False)
        print(f"Generated and saved {len(df)} records")

    print(f"Companies: {df['company_id'].nunique()}")
    print(f"Date range: {df['year'].min()} Q1 - {df['year'].max()} Q{df['quarter'].max()}")
    print(f"Target stats: mean={df[TARGET].mean():.2f}, std={df[TARGET].std():.2f}")

    # Prepare data
    X_train, X_test, y_train, y_test = prepare_data(df)
    print(f"\nTrain size: {len(X_train)}, Test size: {len(X_test)}")

    # Scale features for linear regression
    scaler = StandardScaler()
    X_train_scaled = pd.DataFrame(
        scaler.fit_transform(X_train), columns=FEATURES, index=X_train.index
    )
    X_test_scaled = pd.DataFrame(
        scaler.transform(X_test), columns=FEATURES, index=X_test.index
    )

    # Model comparison
    models = {
        "Linear Regression": LinearRegression(),
        "Random Forest": RandomForestRegressor(
            n_estimators=200, max_depth=12, min_samples_leaf=5, random_state=42
        ),
        "Gradient Boosting": GradientBoostingRegressor(
            n_estimators=300, max_depth=5, learning_rate=0.05,
            subsample=0.8, random_state=42
        ),
    }

    results = {}
    best_model = None
    best_r2 = -np.inf

    for name, model in models.items():
        # Use scaled data for linear regression, raw for tree models
        X_tr = X_train_scaled if name == "Linear Regression" else X_train
        X_te = X_test_scaled if name == "Linear Regression" else X_test

        trained, metrics, preds = evaluate_model(name, model, X_tr, X_te, y_train, y_test)
        results[name] = metrics

        if metrics["R2"] > best_r2:
            best_r2 = metrics["R2"]
            best_model = (name, trained)

    # Show feature importances for the best tree-based model
    best_name, best = best_model
    print(f"\n{'#' * 50}")
    print(f"  Best Model: {best_name} (R2 = {best_r2:.4f})")
    print(f"{'#' * 50}")

    show_feature_importance(best, FEATURES)

    # Cross-validate the best model
    print(f"\n  {best_name} - Cross Validation:")
    cv_model = type(best)(**best.get_params())
    cross_validate(cv_model, X_train, y_train)

    # Summary table
    print(f"\n{'=' * 60}")
    print(f"  {'Model':<25} {'MAE':>10} {'RMSE':>10} {'R2':>8}")
    print(f"  {'-' * 55}")
    for name, metrics in results.items():
        marker = " *" if name == best_name else ""
        print(f"  {name:<25} {metrics['MAE']:>10.2f} {metrics['RMSE']:>10.2f} {metrics['R2']:>8.4f}{marker}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
