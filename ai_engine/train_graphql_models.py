"""
Train ML models for the AI-Powered API Monitoring & Self-Healing Platform.

Two API types are handled separately:

  REST API  (data/metrics.csv)
  ─────────────────────────────────────────────────────────────────────
  Features : response_time_ms, status_code, success, endpoint (OHE)
  Models   :
    rest_iforest.pkl          IsolationForest  — anomaly detection
    rest_rf_latency.pkl       RandomForest     — latency prediction
    rest_logreg_success.pkl   LogisticReg.     — success/failure classification

  GraphQL API  (data/graphql_results_generated.csv)
  ─────────────────────────────────────────────────────────────────────
  Features : estimated_cost, response_size_bytes, field_count, op_code
  Models   :
    gql_iforest.pkl           IsolationForest  — anomaly detection
    gql_rf_latency.pkl        RandomForest     — latency prediction
    gql_gbr_latency.pkl       GradientBoosting — latency prediction (comparison)

All models are saved to ai_engine/models/.

Usage:
    python ai_engine/train_graphql_models.py          # train all
    python ai_engine/train_graphql_models.py --api-type rest
    python ai_engine/train_graphql_models.py --api-type graphql
"""

from __future__ import annotations

import argparse
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    GradientBoostingRegressor,
    IsolationForest,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    classification_report,
    mean_absolute_error,
    mean_squared_error,
    precision_recall_fscore_support,
    r2_score,
)
from sklearn.model_selection import cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GQL_DATA = ROOT / "data" / "graphql_results_generated.csv"
DEFAULT_REST_DATA = ROOT / "data" / "metrics.csv"
DEFAULT_OUT_DIR = ROOT / "ai_engine" / "models"

# Features expected by POST /ml/infer/graphql
GQL_FEATURES = ["estimated_cost", "response_size_bytes", "field_count", "op_code"]
# Features expected by POST /ml/infer/rest
REST_NUM_FEATURES = ["response_time_ms", "status_code", "success"]
REST_CAT_FEATURES = ["endpoint"]


# ── Helpers ──────────────────────────────────────────────────────────────────

def _rmse(y_true, y_pred) -> float:
    return float(np.sqrt(mean_squared_error(y_true, y_pred)))


def _cat_pipeline() -> Pipeline:
    return Pipeline([
        ("imp", SimpleImputer(strategy="most_frequent")),
        ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])


def _save(model, path: Path) -> None:
    joblib.dump(model, path)
    size_kb = path.stat().st_size / 1024
    print(f"               Saved  -> {path.name}  ({size_kb:.1f} KB)")


# ── Data loading ─────────────────────────────────────────────────────────────

def load_graphql_data(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    if "latency_ms" in df.columns and "response_time_ms" not in df.columns:
        df = df.rename(columns={"latency_ms": "response_time_ms"})
    for col in ["response_time_ms", "estimated_cost", "response_size_bytes", "field_count", "max_depth"]:
        df[col] = pd.to_numeric(df.get(col, 0), errors="coerce").fillna(0)
    df["op_code"] = pd.factorize(df.get("operation", "query"))[0]
    return df


def load_rest_data(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, on_bad_lines="skip", engine="python")
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
    df["success"] = df["success"].astype(str).str.lower().map(
        {"true": True, "1": True, "yes": True}
    ).fillna(False).astype(bool)
    df["status_code"] = pd.to_numeric(df["status_code"], errors="coerce").fillna(200).astype(int)
    df["endpoint"] = df["endpoint"].astype(str)
    df["response_time_ms"] = pd.to_numeric(df["response_time_ms"], errors="coerce").fillna(0)
    return df.sort_values("timestamp").reset_index(drop=True)


# ══════════════════════════════════════════════════════════════════════════════
#  REST models
# ══════════════════════════════════════════════════════════════════════════════

def train_rest_iforest(df: pd.DataFrame, out_dir: Path) -> Pipeline:
    """
    IsolationForest pipeline for REST anomaly detection.
    Input features: response_time_ms, status_code, success, endpoint
    """
    print("[REST] IsolationForest — anomaly detection")
    X = df[REST_NUM_FEATURES + REST_CAT_FEATURES].copy()
    X["success"] = X["success"].astype(int)

    preprocessor = ColumnTransformer([
        ("num", SimpleImputer(strategy="median"), REST_NUM_FEATURES),
        ("cat", _cat_pipeline(), REST_CAT_FEATURES),
    ])
    model = Pipeline([
        ("preprocess", preprocessor),
        ("model", IsolationForest(n_estimators=200, contamination=0.1, random_state=42)),
    ])
    model.fit(X)

    labels = model.predict(X)
    n_anom = (labels == -1).sum()
    y_pred = (labels == -1).astype(int)
    y_true = (~df["success"]).astype(int)
    prec, rec, f1, _ = precision_recall_fscore_support(y_true, y_pred, average="binary", zero_division=0)

    print(f"               {len(X)} samples — {n_anom} anomalies ({n_anom/len(labels):.1%})")
    print(f"               Precision={prec:.3f}  Recall={rec:.3f}  F1={f1:.3f}")
    _save(model, out_dir / "rest_iforest.pkl")
    return model


def train_rest_rf_latency(df: pd.DataFrame, out_dir: Path) -> Pipeline:
    """
    RandomForestRegressor pipeline for REST latency prediction.
    Input features: status_code, success, endpoint
    Target: response_time_ms
    """
    print("[REST] RandomForestRegressor — latency prediction")
    feature_cols = ["status_code", "success"] + REST_CAT_FEATURES
    X = df[feature_cols].copy()
    X["success"] = X["success"].astype(int)
    y = df["response_time_ms"].values

    preprocessor = ColumnTransformer([
        ("num", SimpleImputer(strategy="median"), ["status_code", "success"]),
        ("cat", _cat_pipeline(), REST_CAT_FEATURES),
    ])
    model = Pipeline([
        ("preprocess", preprocessor),
        ("model", RandomForestRegressor(n_estimators=200, max_depth=10, min_samples_leaf=3,
                                        random_state=42, n_jobs=-1)),
    ])

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)

    print(f"               RMSE={_rmse(y_test, y_pred):.3f}ms  "
          f"MAE={mean_absolute_error(y_test, y_pred):.3f}ms  "
          f"R²={r2_score(y_test, y_pred):.4f}")
    _save(model, out_dir / "rest_rf_latency.pkl")
    return model


def train_rest_logreg(df: pd.DataFrame, out_dir: Path) -> Pipeline:
    """
    LogisticRegression pipeline for REST success/failure classification.
    Input features: response_time_ms, status_code, endpoint
    Target: success (bool)
    """
    print("[REST] LogisticRegression — success/failure classification")
    feature_cols = ["response_time_ms", "status_code"] + REST_CAT_FEATURES
    X = df[feature_cols].copy()
    y = df["success"].astype(int)

    preprocessor = ColumnTransformer([
        ("num", Pipeline([
            ("imp", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]), ["response_time_ms", "status_code"]),
        ("cat", _cat_pipeline(), REST_CAT_FEATURES),
    ])
    model = Pipeline([
        ("preprocess", preprocessor),
        ("model", LogisticRegression(max_iter=1000, random_state=42, class_weight="balanced")),
    ])

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)

    cv = cross_val_score(model, X, y, cv=5, scoring="f1_weighted")
    print(f"               CV F1={cv.mean():.4f} ± {cv.std():.4f}")
    print(classification_report(y_test, y_pred, target_names=["failure", "success"], zero_division=0))
    _save(model, out_dir / "rest_logreg_success.pkl")
    return model


# ══════════════════════════════════════════════════════════════════════════════
#  GraphQL models
# ══════════════════════════════════════════════════════════════════════════════

def train_gql_iforest(df: pd.DataFrame, out_dir: Path) -> IsolationForest:
    """
    IsolationForest for GraphQL anomaly detection.
    Input features: estimated_cost, response_size_bytes, field_count, op_code
    """
    print("[GraphQL] IsolationForest — anomaly detection")
    X = df[GQL_FEATURES].values
    model = IsolationForest(n_estimators=200, contamination=0.05, max_samples="auto", random_state=42)
    model.fit(X)

    labels = model.predict(X)
    n_anom = (labels == -1).sum()
    print(f"               {len(X)} samples — {n_anom} anomalies ({n_anom/len(labels):.1%})")
    _save(model, out_dir / "gql_iforest.pkl")
    return model


def train_gql_rf(df: pd.DataFrame, out_dir: Path) -> RandomForestRegressor:
    """
    RandomForestRegressor for GraphQL latency prediction.
    Input features: estimated_cost, response_size_bytes, field_count, op_code
    """
    print("[GraphQL] RandomForestRegressor — latency prediction")
    X = df[GQL_FEATURES].values
    y = df["response_time_ms"].values
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    model = RandomForestRegressor(n_estimators=200, max_depth=10, min_samples_leaf=3,
                                   random_state=42, n_jobs=-1)
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)

    print(f"               RMSE={_rmse(y_test, y_pred):.3f}ms  "
          f"MAE={mean_absolute_error(y_test, y_pred):.3f}ms  "
          f"R²={r2_score(y_test, y_pred):.4f}")
    _save(model, out_dir / "gql_rf_latency.pkl")
    return model


def train_gql_gbr(df: pd.DataFrame, out_dir: Path) -> GradientBoostingRegressor:
    """
    GradientBoostingRegressor for GraphQL latency prediction (comparison model).
    Input features: estimated_cost, response_size_bytes, field_count, op_code
    """
    print("[GraphQL] GradientBoostingRegressor — latency prediction (comparison)")
    X = df[GQL_FEATURES].values
    y = df["response_time_ms"].values
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    model = GradientBoostingRegressor(n_estimators=200, learning_rate=0.05, max_depth=5, random_state=42)
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)

    print(f"               RMSE={_rmse(y_test, y_pred):.3f}ms  "
          f"MAE={mean_absolute_error(y_test, y_pred):.3f}ms  "
          f"R²={r2_score(y_test, y_pred):.4f}")
    _save(model, out_dir / "gql_gbr_latency.pkl")
    return model


# ══════════════════════════════════════════════════════════════════════════════
#  Entry point
# ══════════════════════════════════════════════════════════════════════════════

def train_all(rest_data: Path, gql_data: Path, out_dir: Path, api_type: str = "all") -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    if api_type in ("rest", "all"):
        print()
        print("=" * 60)
        print("  REST API models")
        print("=" * 60)
        df_rest = load_rest_data(rest_data)
        print(f"  Dataset : {rest_data.name}  ({len(df_rest)} rows)")
        print(f"  Endpoints: {sorted(df_rest['endpoint'].unique())}")
        print(f"  Success rate: {df_rest['success'].mean():.1%}")
        print()
        train_rest_iforest(df_rest, out_dir)
        print()
        train_rest_rf_latency(df_rest, out_dir)
        print()
        train_rest_logreg(df_rest, out_dir)

    if api_type in ("graphql", "all"):
        print()
        print("=" * 60)
        print("  GraphQL API models")
        print("=" * 60)
        df_gql = load_graphql_data(gql_data)
        print(f"  Dataset : {gql_data.name}  ({len(df_gql)} rows)")
        print(f"  Operations: {df_gql['operation'].value_counts().to_dict()}")
        print()
        train_gql_iforest(df_gql, out_dir)
        print()
        train_gql_rf(df_gql, out_dir)
        print()
        train_gql_gbr(df_gql, out_dir)

    print()
    print("=" * 60)
    print("  Summary — ai_engine/models/")
    print("=" * 60)
    rest_models = ["rest_iforest.pkl", "rest_rf_latency.pkl", "rest_logreg_success.pkl"]
    gql_models  = ["gql_iforest.pkl", "gql_rf_latency.pkl", "gql_gbr_latency.pkl"]
    print("  REST API:")
    for name in rest_models:
        p = out_dir / name
        tag = f"{p.stat().st_size/1024:>8.1f} KB" if p.exists() else "   MISSING"
        print(f"    {name:<35} {tag}")
    print("  GraphQL API:")
    for name in gql_models:
        p = out_dir / name
        tag = f"{p.stat().st_size/1024:>8.1f} KB" if p.exists() else "   MISSING"
        print(f"    {name:<35} {tag}")
    print("=" * 60)


def main() -> None:
    parser = argparse.ArgumentParser(description="Train ML models for REST and GraphQL API monitoring.")
    parser.add_argument("--rest-data", type=str, default=str(DEFAULT_REST_DATA),
                        help="Path to metrics.csv (REST data)")
    parser.add_argument("--gql-data", type=str, default=str(DEFAULT_GQL_DATA),
                        help="Path to graphql_results_generated.csv")
    parser.add_argument("--out-dir", type=str, default=str(DEFAULT_OUT_DIR),
                        help="Output directory for .pkl files")
    parser.add_argument("--api-type", choices=["rest", "graphql", "all"], default="all",
                        help="Which API type to train models for (default: all)")
    args = parser.parse_args()

    train_all(
        rest_data=Path(args.rest_data),
        gql_data=Path(args.gql_data),
        out_dir=Path(args.out_dir),
        api_type=args.api_type,
    )


if __name__ == "__main__":
    main()
