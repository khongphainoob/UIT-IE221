"""Unit test thuần Python cho `SpendingAnomalyDetector` (không dùng DB)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import numpy as np
import pytest

from apps.finance.engines.anomaly_engine import SpendingAnomalyDetector
from apps.finance.engines.contracts import AnalysisStatus, VN_TZ


def _make_cat_records(
    amounts: list[int],
    *,
    category_id: str = "cat-food",
    category_name: str = "Ăn uống",
    start_day: date = date(2026, 11, 1),
    prefix: str = "tx",
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for idx, amt in enumerate(amounts):
        day = start_day + timedelta(days=idx % 20)
        records.append(
            {
                "id": f"{prefix}-{idx}",
                "amount": Decimal(str(amt)),
                "transaction_date": datetime(day.year, day.month, day.day, 12, idx % 50, tzinfo=VN_TZ),
                "category_id": category_id,
                "category__name": category_name,
                "category__is_essential": True,
            }
        )
    return records


def test_normal_data_no_flags() -> None:
    """20 khoản 35k–45k cùng danh mục -> không có giao dịch bất thường."""
    amounts = [35000 + (i % 11) * 1000 for i in range(20)]
    records = _make_cat_records(amounts)

    res = SpendingAnomalyDetector(reference_date=date(2026, 11, 25)).analyze(records)

    assert res.status == AnalysisStatus.OK
    assert res.total_analyzed == 20
    assert res.anomaly_count == 0
    assert res.anomalies == ()


def test_single_outlier_flagged_with_reason() -> None:
    """Q5.1: [37,38,39,40,40,41,42,43,950]k -> đúng 1 cờ, reason có trung vị 40.000đ và rào IQR 46.500đ."""
    amounts = [37000, 38000, 39000, 40000, 40000, 41000, 42000, 43000, 950000]
    records = _make_cat_records(amounts, category_name="Giải trí & Trà sữa")

    res = SpendingAnomalyDetector(reference_date=date(2026, 11, 25)).analyze(records)

    assert res.status == AnalysisStatus.OK
    assert res.anomaly_count == 1
    finding = res.anomalies[0]
    assert finding.amount == Decimal("950000")
    assert finding.robust_z == pytest.approx(306.9, abs=0.2)
    assert finding.upper_fence == Decimal("46500")
    assert "40,000đ" in finding.reason
    assert "46,500đ" in finding.reason


def test_masking_three_outliers_still_flagged() -> None:
    """F8 / CS07: 14 khoản 35–48k + 3 khoản 900k/950k/1.000k (z cổ điển < 2.5) -> cả 3 bị gắn cờ."""
    normal_14 = [35000, 36000, 37000, 38000, 39000, 40000, 41000, 42000, 43000, 44000, 45000, 46000, 47000, 48000]
    outliers = [900000, 950000, 1000000]
    all_amounts = normal_14 + outliers

    # Chứng minh lại hiện tượng masking của z-score cổ điển (ddof=0) trên chính bộ dữ liệu này:
    arr = np.array(all_amounts, dtype=float)
    classical_z = (arr[-3:] - arr.mean()) / arr.std(ddof=0)
    assert np.all(classical_z < 2.5)

    records = _make_cat_records(all_amounts)
    res = SpendingAnomalyDetector(reference_date=date(2026, 11, 25)).analyze(records)

    assert res.anomaly_count == 3
    flagged_amounts = [int(a.amount) for a in res.anomalies]
    assert sorted(flagged_amounts) == outliers
    for finding in res.anomalies:
        assert finding.upper_fence == Decimal("59000")
        assert finding.robust_z is not None and finding.robust_z > 140.0


def test_cross_category_no_false_positive() -> None:
    """CS09: Khoản học phí 1.050.000đ giữa các khoản học phí ~800k không bị gắn cờ oan vì so trong cùng danh mục."""
    food_20 = _make_cat_records(
        [35000 + (i % 6) * 2000 for i in range(20)],
        category_id="cat-food",
        category_name="Ăn uống",
        prefix="food",
    )
    tuition_9 = _make_cat_records(
        [680000, 720000, 760000, 800000, 820000, 860000, 900000, 940000, 1050000],
        category_id="cat-tuition",
        category_name="Học phí & Giáo trình",
        prefix="tuition",
    )
    # Kèm thêm 1 danh mục nhỏ (< 8 mẫu) nhưng user có >= 20 mẫu -> rơi về nhóm user_all (Q5.10a).
    small_cat = _make_cat_records(
        [40000, 45000, 50000, 42000],
        category_id="cat-misc",
        category_name="Khác",
        prefix="misc",
    )

    res = SpendingAnomalyDetector(reference_date=date(2026, 11, 25)).analyze(
        food_20 + tuition_9 + small_cat
    )

    assert res.status == AnalysisStatus.OK
    assert res.anomaly_count == 0
    assert any(g.comparison_group == "user_all" for g in res.groups)


@pytest.mark.parametrize("n_samples", [0, 1, 3, 7])
def test_small_sample_never_flags(n_samples: int) -> None:
    """F5 / Q5.10b: Nhóm nhỏ (0, 1, 3, 7 mẫu) và tổng < 20 -> INSUFFICIENT_DATA, 0 cờ."""
    amounts = [40000] * max(n_samples - 1, 0) + ([2000000] if n_samples > 0 else [])
    records = _make_cat_records(amounts)

    res = SpendingAnomalyDetector(reference_date=date(2026, 11, 25)).analyze(records)

    assert res.status == AnalysisStatus.INSUFFICIENT_DATA
    assert res.anomaly_count == 0
    assert res.anomalies == ()


def test_mad_zero_fallback() -> None:
    """Q5.8 / F9: 15 x 40.000đ + 200.000đ -> MAD=0 -> dùng luật dự phòng và ghi warning mad_zero_fallback."""
    records = _make_cat_records([40000] * 15 + [200000])

    res = SpendingAnomalyDetector(reference_date=date(2026, 11, 25)).analyze(records)

    assert res.status == AnalysisStatus.OK
    assert res.anomaly_count == 1
    assert "mad_zero_fallback" in res.meta.warnings
    assert res.anomalies[0].amount == Decimal("200000")
    assert res.anomalies[0].robust_z is None


def test_fixed_cost_ignored() -> None:
    """Khoản cố định KTX 450.000đ không bao giờ bị xét gắn cờ anomaly."""
    records = _make_cat_records([40000] * 12)
    records.append(
        {
            "id": "ktx-1",
            "amount": Decimal("450000"),
            "transaction_date": datetime(2026, 11, 5, 14, 0, tzinfo=VN_TZ),
            "category_id": "cat-ktx",
            "category__name": "Tiền phòng KTX",
        }
    )

    res = SpendingAnomalyDetector(
        reference_date=date(2026, 11, 25),
        fixed_category_ids=frozenset({"cat-ktx"}),
    ).analyze(records)

    assert res.total_analyzed == 12
    assert res.anomaly_count == 0


def test_below_min_amount_not_flagged() -> None:
    """Khoản 60.000đ (< min_amount 100.000đ) giữa các khoản 10.000đ và khoản 5.000đ đuôi dưới không bị cờ."""
    records = _make_cat_records([10000] * 10 + [12000, 11000, 9000, 5000, 60000])

    res = SpendingAnomalyDetector(reference_date=date(2026, 11, 25)).analyze(records)

    assert res.anomaly_count == 0


def test_stability_shuffle_and_append_normal() -> None:
    """Đảo thứ tự input hay thêm 1 giao dịch bình thường không làm thay đổi tập cờ; real-time không tự nhiễm."""
    base = _make_cat_records([37000, 38000, 39000, 40000, 40000, 41000, 42000, 43000, 950000])
    detector = SpendingAnomalyDetector(reference_date=date(2026, 11, 25))

    res_orig = detector.analyze(base)
    res_shuffled = detector.analyze(list(reversed(base)))
    assert [f.id for f in res_orig.anomalies] == [f.id for f in res_shuffled.anomalies]

    with_extra_normal = base + _make_cat_records([40000], start_day=date(2026, 11, 18), prefix="extra")
    res_extra = detector.analyze(with_extra_normal)
    assert [f.id for f in res_extra.anomalies] == [f.id for f in res_orig.anomalies]

    # Đường real-time: lịch sử 9 món, bỏ phần tử trùng ID vẫn còn 8 mẫu trong danh mục (Q5.14).
    normal_history = _make_cat_records(
        [38000, 39000, 40000, 40000, 41000, 42000, 43000, 39000, 950000]
    )
    candidate = {
        "id": "tx-8",  # Trùng ID với khoản 950k trong history -> evaluate_candidate phải tự loại bỏ (chống tự nhiễm).
        "amount": Decimal("950000"),
        "transaction_date": datetime(2026, 11, 20, 19, 0, tzinfo=VN_TZ),
        "category_id": "cat-food",
        "category__name": "Ăn uống",
    }
    eval_res = detector.evaluate_candidate(normal_history, candidate)
    assert eval_res.is_anomaly is True
    assert eval_res.comparison_group == "category"
    assert eval_res.reason is not None
