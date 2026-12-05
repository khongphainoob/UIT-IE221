"""Huấn luyện & đánh giá mô hình rủi ro tài chính trên dữ liệu ngân hàng thật Berka (PKDD'99).

Bài toán: từ dòng tiền 60 ngày TRƯỚC ngày vay của một tài khoản, dự đoán khoản vay đó có vỡ nợ không
(`status` B/D = vỡ nợ, A/C = tốt). Chỉ dùng giao dịch trước ngày vay để tránh rò rỉ thời gian:
nếu dùng cả giao dịch sau ngày vay, riêng luật "số dư từng âm" đã tách tốt/xấu gần như 100%.

Đặc trưng được tính bằng CHÍNH hàm `compute_risk_features()` mà API dùng khi serving, để không có
lệch giữa lúc huấn luyện và lúc chạy thật.

Quy trình:
    1. Đọc `data/external/berka/{loan,trans}.csv` (tạo bằng `berka_export.py`).
    2. Với mỗi khoản vay: dựng records giống app (INCOME/EXPENSE, khoản cố định = SIPO/UVER/POJISTNE),
       số dư hiện tại = số dư giao dịch cuối cùng trước ngày vay, `reference_date` = ngày vay − 1.
    3. So sánh 4 cách bằng `RepeatedStratifiedKFold(5 fold × 10 lần, random_state=221)`:
       luật 1 đặc trưng (chọn trên fold train), LogisticRegression, RandomForest, HistGradientBoosting.
    4. Ngưỡng cảnh báo lấy từ dự đoán out-of-fold của RandomForest:
       `high` = ngưỡng có F1 cao nhất; `warning` = ngưỡng lớn nhất vẫn bắt được >= 80% khoản vỡ nợ.
    5. Huấn luyện RandomForest cuối trên toàn bộ 682 khoản vay, lưu
       `artifacts/risk_rf_berka.joblib` + `artifacts/risk_rf_berka.manifest.json` (có sha256).

Cách chạy:
    .venv/Scripts/python.exe -X utf8 scripts/research/train_risk_berka.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from apps.finance.engines.contracts import VN_TZ  # noqa: E402
from apps.finance.engines.ml_risk import DEFAULT_RISK_MODEL_NAME  # noqa: E402
from apps.finance.engines.risk_features import (  # noqa: E402
    DEFAULT_RISK_WINDOW_DAYS,
    RISK_FEATURE_NAMES,
    compute_risk_features,
)
from apps.finance.engines.validation import validate_transactions  # noqa: E402

DATA_DIR = ROOT / "data" / "external" / "berka"
ARTIFACT_DIR = ROOT / "artifacts"
RANDOM_STATE = 221
BAD_STATUSES = frozenset({"B", "D"})
# k_symbol của Berka tương ứng "khoản chi cố định" trong app: SIPO = hóa đơn gia đình,
# UVER = trả nợ, POJISTNE = bảo hiểm (giống tiền phòng KTX / 4G định kỳ của sinh viên).
FIXED_K_SYMBOLS = frozenset({"SIPO", "UVER", "POJISTNE"})
WARNING_MIN_RECALL = 0.80


def build_dataset() -> tuple[pd.DataFrame, pd.Series]:
    """Tính 9 đặc trưng cho từng khoản vay bằng đúng pipeline của engine."""
    loans = pd.read_csv(DATA_DIR / "loan.csv", parse_dates=["date"])
    trans = pd.read_csv(DATA_DIR / "trans.csv", parse_dates=["date"])
    n_zero = int((trans["amount"] <= 0).sum())
    trans = trans[trans["amount"] > 0].sort_values(["account_id", "date", "trans_id"])
    trans["transaction_type"] = np.where(trans["type"].eq("PRIJEM"), "INCOME", "EXPENSE")
    trans["category_id"] = trans["k_symbol"].fillna("").astype(str).str.strip()
    by_account = dict(tuple(trans.groupby("account_id")))

    rows: list[dict[str, float]] = []
    labels: list[int] = []
    for loan in loans.itertuples():
        history = by_account[loan.account_id]
        history = history[history["date"] < loan.date]
        reference_date: date = (loan.date - timedelta(days=1)).date()
        records = [
            {
                "id": str(r.trans_id),
                "amount": float(r.amount),
                "transaction_date": r.date.strftime("%Y-%m-%d"),
                "transaction_type": r.transaction_type,
                "category_id": r.category_id,
            }
            for r in history.itertuples()
        ]
        df = validate_transactions(records, {"id", "amount", "transaction_date", "transaction_type"}, tz=VN_TZ)
        features = compute_risk_features(
            df,
            current_balance=float(history["balance"].iloc[-1]),
            reference_date=reference_date,
            tz=VN_TZ,
            window_days=DEFAULT_RISK_WINDOW_DAYS,
            fixed_category_ids=FIXED_K_SYMBOLS,
        )
        rows.append(dict(features.values))
        labels.append(int(loan.status in BAD_STATUSES))
    print(f"Bỏ {n_zero} giao dịch amount <= 0. Tạo {len(rows)} mẫu đặc trưng.")
    return pd.DataFrame(rows, columns=list(RISK_FEATURE_NAMES)), pd.Series(labels, name="bad")


def make_models() -> dict[str, object]:
    return {
        "logistic_regression": make_pipeline(
            StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000)
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=400,
            min_samples_leaf=5,
            class_weight="balanced_subsample",
            random_state=RANDOM_STATE,
            n_jobs=-1,
        ),
        "hist_gradient_boosting": HistGradientBoostingClassifier(
            max_depth=3, learning_rate=0.05, max_iter=200, class_weight="balanced", random_state=RANDOM_STATE
        ),
    }


def evaluate(X: pd.DataFrame, y: pd.Series) -> dict[str, dict[str, float]]:
    """Cross-validation lặp: mọi lựa chọn (kể cả luật 1 ngưỡng) chỉ được học trên fold train."""
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=10, random_state=RANDOM_STATE)
    scores: dict[str, dict[str, list[float]]] = {
        name: {"roc_auc": [], "pr_auc": []} for name in ["single_feature_rule", *make_models()]
    }
    for train_idx, test_idx in cv.split(X, y):
        X_tr, X_te, y_tr, y_te = X.iloc[train_idx], X.iloc[test_idx], y.iloc[train_idx], y.iloc[test_idx]
        # Luật 1 đặc trưng: chọn cột + chiều có AUC cao nhất trên fold train.
        best_col, best_sign, best_auc = None, 1.0, -1.0
        for col in X.columns:
            auc = roc_auc_score(y_tr, X_tr[col])
            sign = 1.0 if auc >= 0.5 else -1.0
            if max(auc, 1 - auc) > best_auc:
                best_col, best_sign, best_auc = col, sign, max(auc, 1 - auc)
        rule_score = best_sign * X_te[best_col]
        scores["single_feature_rule"]["roc_auc"].append(roc_auc_score(y_te, rule_score))
        scores["single_feature_rule"]["pr_auc"].append(average_precision_score(y_te, rule_score))
        for name, model in make_models().items():
            fitted = clone(model).fit(X_tr, y_tr)
            proba = fitted.predict_proba(X_te)[:, 1]
            scores[name]["roc_auc"].append(roc_auc_score(y_te, proba))
            scores[name]["pr_auc"].append(average_precision_score(y_te, proba))
    return {
        name: {
            "roc_auc_mean": round(float(np.mean(v["roc_auc"])), 4),
            "roc_auc_std": round(float(np.std(v["roc_auc"])), 4),
            "pr_auc_mean": round(float(np.mean(v["pr_auc"])), 4),
            "pr_auc_std": round(float(np.std(v["pr_auc"])), 4),
        }
        for name, v in scores.items()
    }


def choose_thresholds(X: pd.DataFrame, y: pd.Series) -> dict[str, float]:
    """Chọn ngưỡng từ xác suất out-of-fold (mô hình chưa từng thấy mẫu đó khi dự đoán)."""
    oof = cross_val_predict(
        make_models()["random_forest"],
        X,
        y,
        cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE),
        method="predict_proba",
    )[:, 1]
    precision, recall, thresholds = precision_recall_curve(y, oof)
    precision, recall = precision[:-1], recall[:-1]
    f1 = 2 * precision * recall / np.clip(precision + recall, 1e-12, None)
    i_high = int(np.argmax(f1))
    ok = np.where(recall >= WARNING_MIN_RECALL)[0]
    i_warn = int(ok.max()) if len(ok) else 0
    high, warning = float(thresholds[i_high]), float(thresholds[i_warn])
    warning = min(warning, high)
    return {
        "warning": round(warning, 4),
        "high": round(high, 4),
        "high_precision_oof": round(float(precision[i_high]), 4),
        "high_recall_oof": round(float(recall[i_high]), 4),
        "warning_precision_oof": round(float(precision[i_warn]), 4),
        "warning_recall_oof": round(float(recall[i_warn]), 4),
    }


def main() -> None:
    X, y = build_dataset()
    print(f"Mẫu: {len(y)} khoản vay, vỡ nợ: {int(y.sum())} ({y.mean():.1%}).")

    metrics = evaluate(X, y)
    print("\n| Phương pháp | ROC-AUC | PR-AUC |\n| :-- | --: | --: |")
    for name, m in metrics.items():
        print(f"| {name} | {m['roc_auc_mean']:.3f} ± {m['roc_auc_std']:.3f} | {m['pr_auc_mean']:.3f} ± {m['pr_auc_std']:.3f} |")

    thresholds = choose_thresholds(X, y)
    print(f"\nNgưỡng: {thresholds}")

    final_model = make_models()["random_forest"].fit(X, y)
    importances = dict(zip(RISK_FEATURE_NAMES, (round(float(v), 4) for v in final_model.feature_importances_)))
    info = {
        "algorithm": "random_forest",
        "model_name": DEFAULT_RISK_MODEL_NAME,
        "trained_on": "Berka PKDD'99 (ngân hàng Séc, 1993–1998) — 682 khoản vay, nhãn B/D = vỡ nợ",
        "data_source": "https://relational.fel.cvut.cz/dataset/Financial",
        "label": "Khoản vay vỡ nợ (status B/D) — dùng làm nhãn gần đúng cho 'khó khăn tài chính'",
        "window_days": DEFAULT_RISK_WINDOW_DAYS,
        "n_samples": int(len(y)),
        "n_positive": int(y.sum()),
        "cv": "RepeatedStratifiedKFold(5 fold x 10 lần, random_state=221)",
        "cv_roc_auc": metrics["random_forest"]["roc_auc_mean"],
        "cv_pr_auc": metrics["random_forest"]["pr_auc_mean"],
        "sklearn_version": sklearn.__version__,
        "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    bundle = {
        "model": final_model,
        "feature_names": list(RISK_FEATURE_NAMES),
        "thresholds": {"warning": thresholds["warning"], "high": thresholds["high"]},
        "good_medians": {k: round(float(v), 4) for k, v in X[y == 0].median().items()},
        "bad_medians": {k: round(float(v), 4) for k, v in X[y == 1].median().items()},
        "feature_importances": importances,
        "info": info,
    }

    ARTIFACT_DIR.mkdir(exist_ok=True)
    artifact_path = ARTIFACT_DIR / f"{DEFAULT_RISK_MODEL_NAME}.joblib"
    joblib.dump(bundle, artifact_path, compress=3)
    manifest = {
        "artifact": artifact_path.name,
        "sha256": hashlib.sha256(artifact_path.read_bytes()).hexdigest(),
        "features": list(RISK_FEATURE_NAMES),
        "feature_importances": importances,
        "thresholds": thresholds,
        "cv_metrics": metrics,
        "good_medians": bundle["good_medians"],
        "bad_medians": bundle["bad_medians"],
        **info,
    }
    manifest_path = ARTIFACT_DIR / f"{DEFAULT_RISK_MODEL_NAME}.manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nĐã lưu {artifact_path.name} ({artifact_path.stat().st_size / 1024:.0f} KB) và {manifest_path.name}.")


if __name__ == "__main__":
    main()
