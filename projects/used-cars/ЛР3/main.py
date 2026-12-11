# %% 0
import os

CPU_THREADS = 4
os.environ["OMP_NUM_THREADS"] = str(CPU_THREADS)
os.environ["OPENBLAS_NUM_THREADS"] = str(CPU_THREADS)

from pathlib import Path
from time import perf_counter
import json

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.base import clone
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, median_absolute_error, r2_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler
from threadpoolctl import threadpool_limits
from IPython.display import display
import joblib

SEED = 42
ZERO = 0
ONE = 1
DECIMALS = 3
SCATTER_SAMPLE = 8000
PERMUTATION_SAMPLE = 5000
PERMUTATION_REPEATS = 2
MIN_ERROR_GROUP = 100
TOP_ERRORS = 10
TOP_FEATURES = 5
HISTOGRAM_BINS = 40
FIGURE_DPI = 140
FIGURE_WIDE = (13, 5)
PAIR_COLUMNS = 2
DOT_SIZE = 8
DOT_ALPHA = 0.25
PLOT_COLOR = "#3978a8"
TEST_FRACTION = 0.2
VALIDATION_FRACTION = 0.2
CV_FOLDS = 3
RIDGE_ALPHA = 10.0
RIDGE_TOLERANCE = 0.001
MAX_CATEGORIES = 40
MIN_CATEGORY_FREQUENCY = 30
UNKNOWN_CODE = -1
BOOST_ITERATIONS = 120
BOOST_LEAVES = 31
BOOST_BINS = 128
BOOST_LEARNING_RATE = 0.08
BOOST_L2 = 1.0
ERROR_QUANTILE = 0.9
LOW_DIAGNOSTIC_QUANTILE = 0.01
HIGH_DIAGNOSTIC_QUANTILE = 0.99
JSON_INDENT = 2
CSV_ENCODING = "utf-8-sig"
UNKNOWN = "unknown"
VIN_PATTERN = r"[A-HJ-NPR-Z0-9]{17}"
MODEL_NUMERIC = ["year", "odometer", "lat", "long", "description_length", "posting_month"]
MODEL_CATEGORICAL = ["region", "manufacturer", "model", "condition", "cylinders", "fuel", "title_status", "transmission", "drive", "size", "type", "paint_color", "state"]
MODEL_FEATURES = MODEL_NUMERIC + MODEL_CATEGORICAL
FORBIDDEN_FEATURES = ["price", "price_iqr_flag", "id", "source_row_id", "VIN", "vin_repeated"]

ROOT = Path(__file__).resolve().parent
INPUT_PATH = ROOT / "data" / "vehicles_clean.csv"
PROJECT_OUTPUT = ROOT / "results"

plt.rcParams["font.family"] = "DejaVu Sans"


# %% 1
def make_groups(frame):
    vin = frame["VIN"].astype("string").str.strip().str.upper()
    known = vin.str.fullmatch(VIN_PATTERN, na=False)
    groups = "ad:" + frame["id"].astype("string")
    groups.loc[known] = "vin:" + vin.loc[known]
    return groups.astype(str)


def make_split(frame):
    groups = make_groups(frame)
    first = GroupShuffleSplit(n_splits=ONE, test_size=TEST_FRACTION, random_state=SEED)
    development, test = next(first.split(frame, groups=groups))
    validation_share = VALIDATION_FRACTION / (ONE - TEST_FRACTION)
    second = GroupShuffleSplit(n_splits=ONE, test_size=validation_share, random_state=SEED)
    train_local, validation_local = next(second.split(frame.iloc[development], groups=groups.iloc[development]))
    return development[train_local], development[validation_local], test, groups

def regression_metrics(actual, predicted):
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if actual.size == ZERO or actual.shape != predicted.shape:
        raise ValueError("Пустые или несовпадающие массивы")
    if not np.isfinite(actual).all() or not np.isfinite(predicted).all() or (actual <= ZERO).any():
        raise ValueError("Цены должны быть положительными, прогнозы конечными")
    predicted = np.maximum(predicted, ZERO)
    errors = np.abs(actual - predicted)
    return {"mae": float(mean_absolute_error(actual, predicted)),
            "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
            "median_ae": float(median_absolute_error(actual, predicted)),
            "p90_ae": float(np.quantile(errors, ERROR_QUANTILE)),
            "mae_log": float(mean_absolute_error(np.log1p(actual), np.log1p(predicted))),
            "r2": float(r2_score(actual, predicted))}

def predict_prices(estimator, features):
    prediction = np.asarray(estimator.predict(features), dtype=float)
    if not np.isfinite(prediction).all():
        raise ValueError("Модель выдала неконечный прогноз")
    return np.maximum(prediction, ZERO)

def negative_log_mae(estimator, features, target):
    prediction = predict_prices(estimator, features)
    return -mean_absolute_error(np.log1p(target), np.log1p(prediction))

def build_models():
    numeric = Pipeline([("missing", SimpleImputer(strategy="median", keep_empty_features=True)),
                        ("scale", StandardScaler())])
    categories_onehot = Pipeline([
        ("missing", SimpleImputer(strategy="constant", fill_value=UNKNOWN, keep_empty_features=True)),
        ("encoding", OneHotEncoder(handle_unknown="ignore", min_frequency=MIN_CATEGORY_FREQUENCY,
                                   max_categories=MAX_CATEGORIES))])
    linear_preparation = ColumnTransformer([
        ("numeric", numeric, MODEL_NUMERIC), ("categories", categories_onehot, MODEL_CATEGORICAL)])
    categories_native = Pipeline([
        ("missing", SimpleImputer(strategy="constant", fill_value=UNKNOWN, keep_empty_features=True)),
        ("encoding", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=UNKNOWN_CODE,
                                   min_frequency=MIN_CATEGORY_FREQUENCY, max_categories=MAX_CATEGORIES))])
    tree_preparation = ColumnTransformer([
        ("numeric", SimpleImputer(strategy="median", keep_empty_features=True), MODEL_NUMERIC),
        ("categories", categories_native, MODEL_CATEGORICAL)])
    categorical_mask = [False] * len(MODEL_NUMERIC) + [True] * len(MODEL_CATEGORICAL)
    linear = Pipeline([("prepare", linear_preparation),
                       ("regression", Ridge(alpha=RIDGE_ALPHA, solver="lsqr", tol=RIDGE_TOLERANCE))])
    boosting = Pipeline([("prepare", tree_preparation),
                         ("regression", HistGradientBoostingRegressor(
                             categorical_features=categorical_mask, max_bins=BOOST_BINS,
                             max_iter=BOOST_ITERATIONS, max_leaf_nodes=BOOST_LEAVES,
                             learning_rate=BOOST_LEARNING_RATE, l2_regularization=BOOST_L2,
                             early_stopping=False, random_state=SEED))])
    return {"Median": DummyRegressor(strategy="median"),
            "Ridge_log": TransformedTargetRegressor(regressor=linear, func=np.log1p, inverse_func=np.expm1),
            "HistGB_log": TransformedTargetRegressor(regressor=boosting, func=np.log1p, inverse_func=np.expm1)}

def main():
    PROJECT_OUTPUT.mkdir(parents=True, exist_ok=True)
    data = pd.read_csv(INPUT_PATH, low_memory=False)
    assert not set(MODEL_FEATURES) & set(FORBIDDEN_FEATURES)
    X = data[MODEL_FEATURES].copy()
    for column in MODEL_NUMERIC:
        X[column] = pd.to_numeric(X[column], errors="coerce").replace([np.inf, -np.inf], np.nan)
    for column in MODEL_CATEGORICAL:
        X[column] = X[column].astype("string").fillna(UNKNOWN).astype(object)
    y = data["price"].astype(float)
    train_index, validation_index, test_index, groups = make_split(data)
    partitions = {"train": train_index, "validation": validation_index, "test": test_index}
    split_rows = []
    for name, indices in partitions.items():
        split_rows.append({"part": name, "rows": len(indices), "groups": groups.iloc[indices].nunique()})
    group_sets = {name: set(groups.iloc[index]) for name, index in partitions.items()}
    assert not group_sets["train"] & group_sets["validation"]
    assert not group_sets["train"] & group_sets["test"]
    assert not group_sets["validation"] & group_sets["test"]
    split_table = pd.DataFrame(split_rows)
    display(split_table)
    split_table.to_csv(PROJECT_OUTPUT / "split_summary.csv", index=False, encoding=CSV_ENCODING)
    membership = pd.DataFrame({"source_row_id": data["source_row_id"], "group": groups})
    for name, indices in partitions.items():
        membership.loc[indices, "part"] = name
    membership.to_csv(PROJECT_OUTPUT / "split_membership.csv", index=False, encoding=CSV_ENCODING)

    models = build_models()
    cv = GroupKFold(n_splits=CV_FOLDS)
    cv_rows = []
    validation_rows = []
    fitted_models = {}
    X_train, y_train = X.iloc[train_index], y.iloc[train_index]
    X_validation, y_validation = X.iloc[validation_index], y.iloc[validation_index]
    train_groups = groups.iloc[train_index]
    for name, model in models.items():
        started = perf_counter()
        for fold, (fit_index, holdout_index) in enumerate(cv.split(X_train, y_train, train_groups), start=ONE):
            fitted = clone(model)
            with threadpool_limits(limits=CPU_THREADS):
                fitted.fit(X_train.iloc[fit_index], y_train.iloc[fit_index])
                prediction = predict_prices(fitted, X_train.iloc[holdout_index])
            metrics = regression_metrics(y_train.iloc[holdout_index], prediction)
            cv_rows.append({"model": name, "fold": fold, **metrics})
        fitted = clone(model)
        with threadpool_limits(limits=CPU_THREADS):
            fitted.fit(X_train, y_train)
            prediction = predict_prices(fitted, X_validation)
        fitted_models[name] = fitted
        metrics = regression_metrics(y_validation, prediction)
        validation_rows.append({"model": name, **metrics, "seconds": perf_counter() - started})
        print(name, "валидация MAE:", round(metrics["mae"], DECIMALS), flush=True)
    cv_table = pd.DataFrame(cv_rows)
    cv_summary = cv_table.groupby("model")[["mae", "mae_log"]].agg(["mean", "std"])
    validation_table = pd.DataFrame(validation_rows).sort_values("mae").reset_index(drop=True)
    best_name = validation_table.loc[ZERO, "model"]
    display(cv_summary)
    display(validation_table)
    print("Выбрана по валидационной MAE:", best_name)
    cv_table.to_csv(PROJECT_OUTPUT / "cross_validation.csv", index=False, encoding=CSV_ENCODING)
    validation_table.to_csv(PROJECT_OUTPUT / "validation.csv", index=False, encoding=CSV_ENCODING)

    importance_index = X_validation.sample(n=min(PERMUTATION_SAMPLE, len(X_validation)), random_state=SEED).index
    with threadpool_limits(limits=CPU_THREADS):
        importance = permutation_importance(fitted_models[best_name], X.loc[importance_index], y.loc[importance_index],
                                           scoring=negative_log_mae, n_repeats=PERMUTATION_REPEATS,
                                           random_state=SEED, n_jobs=ONE)
    importance_table = pd.DataFrame({"feature": MODEL_FEATURES, "increase_log_mae": importance.importances_mean,
                                     "std": importance.importances_std}).sort_values("increase_log_mae", ascending=False)
    display(importance_table)
    importance_table.to_csv(PROJECT_OUTPUT / "feature_importance.csv", index=False, encoding=CSV_ENCODING)

    development_index = np.concatenate([train_index, validation_index])
    final_model = clone(models[best_name])
    baseline_model = DummyRegressor(strategy="median")
    with threadpool_limits(limits=CPU_THREADS):
        final_model.fit(X.iloc[development_index], y.iloc[development_index])
        baseline_model.fit(X.iloc[development_index], y.iloc[development_index])
        test_prediction = predict_prices(final_model, X.iloc[test_index])
        baseline_prediction = predict_prices(baseline_model, X.iloc[test_index])
    test_rows = [{"model": best_name, **regression_metrics(y.iloc[test_index], test_prediction)},
                 {"model": "Median", **regression_metrics(y.iloc[test_index], baseline_prediction)}]
    test_table = pd.DataFrame(test_rows)
    display(test_table)
    test_table.to_csv(PROJECT_OUTPUT / "test_metrics.csv", index=False, encoding=CSV_ENCODING)
    errors = data.iloc[test_index][["source_row_id", "id", "price", "year", "manufacturer", "model", "condition", "odometer"]].copy()
    errors["predicted_price"] = test_prediction
    errors["absolute_error"] = np.abs(errors["price"] - errors["predicted_price"])
    errors["signed_error"] = errors["predicted_price"] - errors["price"]
    errors.to_csv(PROJECT_OUTPUT / "test_predictions.csv", index=False, encoding=CSV_ENCODING)
    joblib.dump(final_model, PROJECT_OUTPUT / "price_model.joblib")
    reloaded = joblib.load(PROJECT_OUTPUT / "price_model.joblib")
    assert np.allclose(predict_prices(reloaded, X.iloc[test_index[:TOP_ERRORS]]), test_prediction[:TOP_ERRORS])

    display(errors.nlargest(TOP_ERRORS, "absolute_error"))
    error_groups = errors.groupby("manufacturer", observed=True)["absolute_error"].agg(["size", "mean", "median"])
    error_groups = error_groups.loc[error_groups["size"].ge(MIN_ERROR_GROUP)].sort_values("median", ascending=False)
    display(error_groups.head(TOP_ERRORS))
    error_groups.to_csv(PROJECT_OUTPUT / "error_groups.csv", encoding=CSV_ENCODING)
    low_price, high_price = y_train.quantile([LOW_DIAGNOSTIC_QUANTILE, HIGH_DIAGNOSTIC_QUANTILE])
    central_mask = y.iloc[test_index].between(low_price, high_price).to_numpy()
    diagnostic_rows = []
    for name, prediction in [(best_name, test_prediction), ("Median", baseline_prediction)]:
        diagnostic_rows.append({"model": name, "lower": float(low_price), "upper": float(high_price),
                                "rows": int(central_mask.sum()), "coverage": float(central_mask.mean()),
                                **regression_metrics(y.iloc[test_index].to_numpy()[central_mask], prediction[central_mask])})
    diagnostic_table = pd.DataFrame(diagnostic_rows)
    display(diagnostic_table)
    diagnostic_table.to_csv(PROJECT_OUTPUT / "central_range_diagnostic.csv", index=False, encoding=CSV_ENCODING)
    error_scatter = errors.sample(n=min(SCATTER_SAMPLE, len(errors)), random_state=SEED)
    figure, axes = plt.subplots(ONE, PAIR_COLUMNS, figsize=FIGURE_WIDE)
    axes[ZERO].scatter(np.log1p(error_scatter["price"]), np.log1p(error_scatter["predicted_price"]),
                       s=DOT_SIZE, alpha=DOT_ALPHA, color=PLOT_COLOR)
    max_log = max(np.log1p(error_scatter["price"]).max(), np.log1p(error_scatter["predicted_price"]).max())
    axes[ZERO].plot([ZERO, max_log], [ZERO, max_log], color="black", linestyle="--", label="Точный прогноз")
    axes[ZERO].set_xlabel("log1p(указанная цена)")
    axes[ZERO].set_ylabel("log1p(прогноз)")
    axes[ZERO].set_title("Прогноз и указанная цена")
    axes[ZERO].legend()
    axes[ONE].hist(np.log1p(errors["absolute_error"]), bins=HISTOGRAM_BINS, color=PLOT_COLOR)
    axes[ONE].set_xlabel("log1p(абсолютная ошибка)")
    axes[ONE].set_ylabel("Количество объявлений")
    axes[ONE].set_title("Распределение ошибок на всём тесте")
    figure.tight_layout()
    figure.savefig(PROJECT_OUTPUT / "test_errors.png", dpi=FIGURE_DPI)
    plt.show()
    plt.close(figure)


    summary = {"rows": len(data), "split": split_table.to_dict(orient="records"), "best_model": best_name,
               "validation": validation_table.drop(columns="seconds").to_dict(orient="records"),
               "test": test_table.to_dict(orient="records"),
               "central_diagnostic": diagnostic_table.to_dict(orient="records"),
               "top_features": importance_table.head(TOP_FEATURES).to_dict(orient="records"),
               "test_group_overlap": ZERO, "features": MODEL_FEATURES, "seed": SEED}
    (PROJECT_OUTPUT / "summary_lr3.json").write_text(json.dumps(summary, ensure_ascii=False, indent=JSON_INDENT), encoding="utf-8")


if __name__ == "__main__":
    main()
