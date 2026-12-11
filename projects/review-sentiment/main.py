# %% 0
from pathlib import Path
from urllib.request import urlretrieve
from html import unescape
import hashlib
import json
import re

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from IPython.display import display
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
from sklearn.metrics import accuracy_score, classification_report, f1_score, ConfusionMatrixDisplay

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RESULTS_DIR = ROOT / "results"
INPUT_PATH = DATA_DIR / "rureviews.csv"
SOURCE_URL = "https://raw.githubusercontent.com/sismetanin/rureviews/2f6e61d30dc6c58ba47dce72e5803e1f0a3f38a7/women-clothing-accessories.3-class.balanced.csv"
SOURCE_SHA256 = "db226708d966a1506560136ef85b33ea326eaf6119465d4b1edb5bf9395330fd"
SEED = 42
CLASS_SAMPLE = 3000
TEST_SHARE = 0.2
CV_FOLDS = 3
CLASSES = ["negative", "neutral", "positive"]
LABEL_REPLACEMENTS = {"neautral": "neutral"}
CLASS_NAMES = ["Отрицательный", "Нейтральный", "Положительный"]
ZERO = 0
ONE = 1
MIN_DF = 2
MAX_DF = 0.95
MAX_FEATURES = 20000
NGRAM_RANGE = (1, 2)
TFIDF_NORM = "l2"
LOGISTIC_C = 1.0
MAX_ITERATIONS = 1000
NB_ALPHA = 1.0
EXAMPLE_COUNT = 3
TOP_WORDS = 12
HASH_BLOCK_BYTES = 1024 * 1024
JSON_INDENT = 2
CSV_ENCODING = "utf-8-sig"
FIGURE_DPI = 140
FIGURE_SIZE = (8, 5)
PROBABILITY_DIGITS = 4
MIN_ANALYZED_ERRORS = 5
ERROR_NOTES = {
    19843: "Отрицание и смешанная оценка: не плохой, но перечислены дефекты. Возможна потеря общего негативного вывода.",
    21111: "Оценка доставки: текст описывает сроки без явных слов о качестве товара. Возможна недостаточная связь этих слов с негативным классом.",
    1241: "Смешанная оценка: быстрое получение противопоставлено дырке и повреждению кармана.",
    84077: "Смешанная оценка: носочки понравились, но отмечены долгая доставка и неправильная пятка.",
    41995: "Неоднозначная автоматическая метка: неполучение товара и спор сочетаются с возвратом денег, метка neutral.",
    56859: "Короткое описание размера: после удаления цифр потеряна часть информации; явное слово мал сочетается с меткой neutral.",
    42361: "Возможное несоответствие текста автоматической метке: дырка и запах описаны отрицательно, а метка neutral.",
    22315: "Слишком короткий текст: только сообщение о несовпадении размера, мало контекста для различения negative и neutral.",
}
STOP_WORDS = set("и в во на с со к ко у о об от до из за по при для а но или же бы то это как так что чтобы который которая которое которые я ты он она оно мы вы они мой твой свой наш ваш его ее их мне тебе нам вам меня тебя нас вас есть был была было были быть уже еще очень тоже только даже вот там тут где когда если чем тем этот эта эти того того этой этих тому потому тогда также все всего всю весь ли да ну".split())
CUSTOM_TEXTS = [
    ("явно положительный", "Платье отличное, ткань приятная, швы ровные. Очень довольна покупкой!", "positive"),
    ("явно отрицательный", "Ужасное качество, ткань порвалась, швы кривые. Деньги потрачены зря.", "negative"),
    ("нейтральный", "Заказала синюю футболку размера М. Посылка пришла в пакете.", "neutral"),
    ("отрицание", "Не рекомендую покупать: ткань не понравилась, размер не подошел.", "negative"),
    ("смешанная оценка", "Ткань приятная и цвет красивый, но швы кривые и размер не подошел.", "neutral"),
    ("сложное отрицание", "Не вижу ничего плохого: платье удобное, качество хорошее.", "positive"),
    ("сарказм", "Прекрасная покупка: после первой стирки можно одевать только куклу.", "negative"),
]


# %% 1
def clean_text(text):
    if pd.isna(text):
        return ""
    text = unescape(str(text)).lower().replace("ё", "е")
    text = re.sub(r"<[^>]*>", " ", text)
    text = re.sub(r"https?://\S+|www\.\S+", " ", text)
    text = re.sub(r"\b[\w.+-]+@[\w.-]+\.[a-zа-я]+\b", " ", text)
    tokens = re.findall(r"[а-яa-z]+", text)
    return " ".join(token for token in tokens if token not in STOP_WORDS)


def load_data():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not INPUT_PATH.exists():
        urlretrieve(SOURCE_URL, INPUT_PATH)
    digest = hashlib.sha256()
    with INPUT_PATH.open("rb") as source:
        for block in iter(lambda: source.read(HASH_BLOCK_BYTES), b""):
            digest.update(block)
    if digest.hexdigest() != SOURCE_SHA256:
        raise ValueError("Файл RuReviews отличается от зафиксированной версии")
    return pd.read_csv(INPUT_PATH, sep="\t")


def prepare_data(raw):
    if raw.empty or not {"review", "sentiment"}.issubset(raw.columns):
        raise ValueError("Нужна непустая таблица с review и sentiment")
    data = raw[["review", "sentiment"]].copy()
    data["source_row_id"] = np.arange(len(data))
    data["sentiment"] = data["sentiment"].astype("string").str.strip().str.lower().replace(LABEL_REPLACEMENTS)
    if not data["sentiment"].isin(CLASSES).all():
        raise ValueError("Найдена неизвестная метка тональности")
    audit = {"raw_rows": len(data), "raw_columns": len(raw.columns),
             "raw_balance": data["sentiment"].value_counts().to_dict()}
    empty = data["review"].isna() | data["review"].fillna("").str.strip().eq("")
    audit["empty_raw"] = int(empty.sum())
    data = data.loc[~empty].copy()
    duplicates = data.duplicated(["review", "sentiment"])
    audit["exact_duplicates"] = int(duplicates.sum())
    data = data.loc[~duplicates].copy()
    data["clean_text"] = data["review"].map(clean_text)
    empty_clean = data["clean_text"].eq("")
    audit["empty_after_cleaning"] = int(empty_clean.sum())
    data = data.loc[~empty_clean].copy()
    label_counts = data.groupby("clean_text")["sentiment"].nunique()
    conflicting = data["clean_text"].isin(label_counts[label_counts.gt(ONE)].index)
    audit["conflicting_rows"] = int(conflicting.sum())
    data = data.loc[~conflicting].copy()
    duplicates_clean = data.duplicated("clean_text")
    audit["normalized_duplicates"] = int(duplicates_clean.sum())
    data = data.loc[~duplicates_clean].copy()
    audit["available_balance"] = data["sentiment"].value_counts().to_dict()
    if any(data["sentiment"].eq(label).sum() < CLASS_SAMPLE for label in CLASSES):
        raise ValueError("Недостаточно уникальных отзывов для сбалансированной выборки")
    parts = []
    for label in CLASSES:
        parts.append(data.loc[data["sentiment"].eq(label)].sample(n=CLASS_SAMPLE, random_state=SEED))
    sample = pd.concat(parts).sample(frac=ONE, random_state=SEED).reset_index(drop=True)
    audit["sample_rows"] = len(sample)
    audit["sample_balance"] = sample["sentiment"].value_counts().to_dict()
    return sample, audit


# %% 2
def build_models():
    models = {}
    classifiers = {"LogisticRegression": LogisticRegression(C=LOGISTIC_C, max_iter=MAX_ITERATIONS,
                                                          random_state=SEED),
                   "MultinomialNB": MultinomialNB(alpha=NB_ALPHA)}
    for name, classifier in classifiers.items():
        models[name] = Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=NGRAM_RANGE, min_df=MIN_DF, max_df=MAX_DF,
                                     max_features=MAX_FEATURES, sublinear_tf=True,
                                     norm=TFIDF_NORM, token_pattern=r"(?u)\b\w+\b")),
            ("classifier", classifier),
        ])
    return models


def main():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    raw = load_data()
    display(raw.head(EXAMPLE_COUNT))
    data, audit = prepare_data(raw)
    data.to_csv(DATA_DIR / "reviews_clean.csv", index=False, encoding=CSV_ENCODING)
    display(pd.Series(audit))
    display(data[["review", "clean_text"]].head(EXAMPLE_COUNT))
    data[["review", "clean_text"]].head(EXAMPLE_COUNT).to_csv(
        RESULTS_DIR / "before_after.csv", index=False, encoding=CSV_ENCODING)
    figure, axis = plt.subplots(figsize=FIGURE_SIZE)
    data["sentiment"].value_counts().reindex(CLASSES).plot.bar(ax=axis, color="steelblue", rot=ZERO)
    axis.set_xticklabels(CLASS_NAMES)
    axis.set_title("Тональности в рабочей выборке")
    axis.set_xlabel("Класс")
    axis.set_ylabel("Количество отзывов")
    figure.tight_layout()
    figure.savefig(RESULTS_DIR / "class_balance.png", dpi=FIGURE_DPI)
    plt.show()
    plt.close(figure)

    train, test = train_test_split(data, test_size=TEST_SHARE, stratify=data["sentiment"], random_state=SEED)
    assert set(train["clean_text"]).isdisjoint(test["clean_text"])
    membership = data[["source_row_id", "sentiment"]].copy()
    membership.loc[train.index, "part"] = "train"
    membership.loc[test.index, "part"] = "test"
    membership.to_csv(RESULTS_DIR / "split.csv", index=False, encoding=CSV_ENCODING)
    cv = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=SEED)
    models = build_models()
    cv_rows = []
    for name, model in models.items():
        scores = cross_val_score(model, train["clean_text"], train["sentiment"], cv=cv,
                                 scoring="f1_macro", n_jobs=ONE)
        cv_rows.append({"model": name, "macro_f1_mean": float(scores.mean()),
                        "macro_f1_std": float(scores.std()), "fold_scores": scores.tolist()})
    cv_table = pd.DataFrame(cv_rows).sort_values("macro_f1_mean", ascending=False).reset_index(drop=True)
    best_name = cv_table.loc[ZERO, "model"]
    cv_table.to_csv(RESULTS_DIR / "cross_validation.csv", index=False, encoding=CSV_ENCODING)
    display(cv_table)

    metric_rows = []
    class_reports = []
    predictions = test[["source_row_id", "review", "clean_text", "sentiment"]].copy()
    for name, model in models.items():
        model.fit(train["clean_text"], train["sentiment"])
        prediction = model.predict(test["clean_text"])
        predictions[name] = prediction
        report = classification_report(test["sentiment"], prediction, labels=CLASSES,
                                       output_dict=True, zero_division=ZERO)
        metric_rows.append({"model": name, "accuracy": accuracy_score(test["sentiment"], prediction),
                            "precision_macro": report["macro avg"]["precision"],
                            "recall_macro": report["macro avg"]["recall"],
                            "macro_f1": f1_score(test["sentiment"], prediction, average="macro")})
        for label in CLASSES:
            class_reports.append({"model": name, "class": label, **report[label]})
        vocabulary = set(model.named_steps["tfidf"].vocabulary_)
        all_train_tokens = set(" ".join(train["clean_text"]).split())
        assert all(" " in token or token in all_train_tokens for token in vocabulary)
    metrics = pd.DataFrame(metric_rows)
    display(metrics)
    metrics.to_csv(RESULTS_DIR / "metrics.csv", index=False, encoding=CSV_ENCODING)
    pd.DataFrame(class_reports).to_csv(RESULTS_DIR / "class_metrics.csv", index=False, encoding=CSV_ENCODING)
    predictions.to_csv(RESULTS_DIR / "test_predictions.csv", index=False, encoding=CSV_ENCODING)
    best = models[best_name]
    figure, axis = plt.subplots(figsize=FIGURE_SIZE)
    ConfusionMatrixDisplay.from_predictions(test["sentiment"], predictions[best_name], labels=CLASSES,
                                           display_labels=CLASS_NAMES, ax=axis, cmap="Blues", colorbar=False)
    axis.set_title("Матрица ошибок: " + best_name)
    axis.set_xlabel("Предсказанный класс")
    axis.set_ylabel("Метка набора данных")
    figure.tight_layout()
    figure.savefig(RESULTS_DIR / "confusion_matrix.png", dpi=FIGURE_DPI)
    plt.show()
    plt.close(figure)
    mistakes = predictions.loc[predictions[best_name].ne(predictions["sentiment"])].copy()
    mistakes.to_csv(RESULTS_DIR / "errors.csv", index=False, encoding=CSV_ENCODING)
    display(mistakes.head(TOP_WORDS))
    analyzed = mistakes.loc[mistakes["source_row_id"].isin(ERROR_NOTES)].copy()
    analyzed["possible_reason"] = analyzed["source_row_id"].map(ERROR_NOTES)
    assert len(analyzed) >= MIN_ANALYZED_ERRORS
    analyzed.to_csv(RESULTS_DIR / "analyzed_errors.csv", index=False, encoding=CSV_ENCODING)
    display(analyzed[["review", "sentiment", best_name, "possible_reason"]])

    linear = models["LogisticRegression"]
    features = linear.named_steps["tfidf"].get_feature_names_out()
    words = []
    for label, coefficients in zip(linear.classes_, linear.named_steps["classifier"].coef_):
        indices = np.argsort(coefficients)[-TOP_WORDS:][::-ONE]
        for position, index in enumerate(indices, start=ONE):
            words.append({"class": label, "rank": position, "term": features[index],
                          "coefficient": float(coefficients[index])})
    words_table = pd.DataFrame(words)
    words_table.to_csv(RESULTS_DIR / "top_terms.csv", index=False, encoding=CSV_ENCODING)
    display(words_table)
    custom = pd.DataFrame(CUSTOM_TEXTS, columns=["type", "review", "intended_class"])
    custom["clean_text"] = custom["review"].map(clean_text)
    custom["prediction"] = best.predict(custom["clean_text"])
    probabilities = best.predict_proba(custom["clean_text"])
    for index, label in enumerate(best.classes_):
        custom["p_" + label] = probabilities[:, index]
    custom.to_csv(RESULTS_DIR / "custom_predictions.csv", index=False, encoding=CSV_ENCODING)
    display(custom.round(PROBABILITY_DIGITS))
    assert np.allclose(probabilities.sum(axis=ONE), ONE)
    summary = {"source_url": SOURCE_URL, "source_sha256": SOURCE_SHA256, "seed": SEED,
               "audit": audit, "train_rows": len(train), "test_rows": len(test),
               "best_model_by_train_cv": best_name, "cv": cv_rows,
               "test_metrics": metric_rows, "errors": len(mistakes),
               "vocabulary_size": len(best.named_steps["tfidf"].vocabulary_),
               "train_test_text_overlap": ZERO}
    (RESULTS_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=JSON_INDENT),
                                             encoding="utf-8")


if __name__ == "__main__":
    main()
