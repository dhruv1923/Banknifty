import json
import math
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.api.services import screen_banks
from app.portfolio.analytics import (
    compute_return_series_metrics,
    compute_sortino_metrics,
)

client = TestClient(app)


def _assert_strict_json(payload) -> None:
    dumped = json.dumps(payload, allow_nan=False)
    assert "NaN" not in dumped
    assert "Infinity" not in dumped


def _ref_sortino(returns, periods_per_year: float, mar_annual: float):
    mar_p = ((1.0 + mar_annual) ** (1.0 / periods_per_year)) - 1.0
    excess = [r - mar_p for r in returns]
    dd_p = math.sqrt(sum(min(0.0, e) ** 2 for e in excess) / len(returns))
    if dd_p <= 1e-10:
        return None, 0.0
    dd_ann_pct = round(dd_p * math.sqrt(periods_per_year) * 100.0, 2)
    sortino = round((sum(excess) / len(returns) / dd_p) * math.sqrt(periods_per_year), 3)
    return sortino, dd_ann_pct


# ---------------------------------------------------------------------------
# Task A, B, C: Stock Screener Search, Bounds, Pagination
# ---------------------------------------------------------------------------


def test_screener_search_name_ticker_case_insensitive_and_empty():
    by_name = client.get("/screener?search=State%20Bank").json()
    by_ticker_lower = client.get("/screener?search=sbin").json()
    by_ticker_upper = client.get("/screener?search=SBIN.NS").json()

    _assert_strict_json(by_name)
    assert [r["symbol"] for r in by_name["results"]] == ["SBIN.NS"]
    assert [r["symbol"] for r in by_ticker_lower["results"]] == ["SBIN.NS"]
    assert [r["symbol"] for r in by_ticker_upper["results"]] == ["SBIN.NS"]

    # Case-insensitive equivalence
    hdfc_lower = client.get("/screener?search=hdfc").json()
    hdfc_upper = client.get("/screener?search=HDFC").json()
    assert [r["symbol"] for r in hdfc_lower["results"]] == [r["symbol"] for r in hdfc_upper["results"]]
    assert hdfc_lower["matched_count"] >= 1

    # Unknown / nonexistent search must return empty cleanly, never fabricated data
    none_res = client.get("/screener?search=NONEXISTENT_XYZ_BANK")
    assert none_res.status_code == 200
    none_data = none_res.json()
    assert none_data["matched_count"] == 0
    assert none_data["results"] == []


def test_screener_numerical_bounds_validation_and_missing_values():
    combined = client.get(
        "/screener?min_roe=10&max_roe=22&min_roa=1.0&max_gnpa=5.0&min_crar=15&page_size=25"
    )
    assert combined.status_code == 200
    c_data = combined.json()
    _assert_strict_json(c_data)
    assert c_data["matched_count"] >= 1
    for row in c_data["results"]:
        assert 10.0 <= row["roe"] <= 22.0
        assert row["roa"] >= 1.0
        assert row["gnpa_ratio"] <= 5.0
        assert row["crar"] >= 15.0

    # Min > Max must return HTTP 422
    assert client.get("/screener?min_roe=20&max_roe=10").status_code == 422
    assert client.get("/screener?min_pb=8&max_pb=2").status_code == 422
    assert client.get("/screener?sort_by=not_a_column").status_code == 422
    assert client.get("/screener?as_of_date=bad-date").status_code == 422

    # Missing metric values must NEVER be silently converted to 0 to pass max_gnpa <= 3.0
    mock_db = MagicMock()
    mock_db.fetch_df.return_value = pd.DataFrame(
        [
            {
                "symbol": "HDFCBANK.NS",
                "company_name": "HDFC Bank Ltd",
                "as_of_date": "2025-09-30",
                "reporting_period": "Q2_FY2026",
                "active_from": "2016-01-01",
                "active_to": None,
                "roe": 16.0,
                "roa": 1.6,
                "nim": 4.0,
                "gnpa_ratio": 2.0,
                "nnpa_ratio": 0.6,
                "provision_coverage_ratio": 70.0,
                "crar": 18.0,
                "casa_ratio": 42.0,
                "cost_to_income_ratio": 45.0,
                "loan_growth_yoy": 15.0,
                "deposit_growth_yoy": 14.0,
                "pb_ratio": 2.5,
                "pe_ratio": 18.0,
                "composite_f_score": 0.8,
            },
            {
                "symbol": "YESBANK.NS",
                "company_name": "Yes Bank Ltd",
                "as_of_date": "2025-09-30",
                "reporting_period": "Q2_FY2026",
                "active_from": "2016-01-01",
                "active_to": "2020-03-19",
                "roe": None,
                "roa": 0.5,
                "nim": 2.8,
                "gnpa_ratio": None,
                "nnpa_ratio": 1.5,
                "provision_coverage_ratio": 60.0,
                "crar": 15.0,
                "casa_ratio": 32.0,
                "cost_to_income_ratio": 60.0,
                "loan_growth_yoy": 5.0,
                "deposit_growth_yoy": 4.0,
                "pb_ratio": 1.2,
                "pe_ratio": 22.0,
                "composite_f_score": -0.4,
            },
        ]
    )
    res_missing = screen_banks(mock_db, max_gnpa=3.0)
    assert [r["symbol"] for r in res_missing["results"]] == ["HDFCBANK.NS"]


def test_screener_pagination_and_stable_sorting():
    p1 = client.get("/screener?sort_by=roe&sort_dir=desc&page=1&page_size=5").json()
    p2 = client.get("/screener?sort_by=roe&sort_dir=desc&page=2&page_size=5").json()
    p3 = client.get("/screener?sort_by=roe&sort_dir=desc&page=3&page_size=5").json()
    full = client.get("/screener?sort_by=roe&sort_dir=desc&page=1&page_size=25").json()

    assert p1["total_universe"] == 14
    assert p1["matched_count"] == 14
    assert p1["total_pages"] == 3
    assert p1["has_prev"] is False and p1["has_next"] is True
    assert p2["has_prev"] is True and p2["has_next"] is True
    assert p3["has_prev"] is True and p3["has_next"] is False

    combined_syms = (
        [r["symbol"] for r in p1["results"]]
        + [r["symbol"] for r in p2["results"]]
        + [r["symbol"] for r in p3["results"]]
    )
    assert combined_syms == [r["symbol"] for r in full["results"]]
    assert len(set(combined_syms)) == 14
    assert [r["rank"] for r in p1["results"]] == [1, 2, 3, 4, 5]
    assert [r["rank"] for r in p2["results"]] == [6, 7, 8, 9, 10]
    assert [r["rank"] for r in p3["results"]] == [11, 12, 13, 14]

    # Invalid / out-of-range pagination handled safely
    assert client.get("/screener?page=0").status_code == 422
    assert client.get("/screener?page_size=0").status_code == 422
    assert client.get("/screener?page_size=101").status_code == 422
    oor = client.get("/screener?page=99&page_size=5")
    assert oor.status_code == 200
    assert oor.json()["out_of_range"] is True
    assert oor.json()["results"] == []


# ---------------------------------------------------------------------------
# Task E: Sortino Ratio
# ---------------------------------------------------------------------------


def test_sortino_ratio_exact_reference_and_frequencies():
    rets = [0.10, -0.05, 0.08, -0.02, 0.04]
    for freq, mar in [(4.0, 0.065), (4.0, 0.12), (12.0, 0.06), (1.0, 0.05)]:
        exp_sortino, exp_dd = _ref_sortino(rets, periods_per_year=freq, mar_annual=mar)
        res = compute_sortino_metrics(rets, periods_per_year=freq, mar_annual=mar)
        assert res["sortino_ratio"] == pytest.approx(exp_sortino, abs=1e-6)
        assert res["downside_deviation_pct"] == pytest.approx(exp_dd, abs=1e-6)
        assert res["sortino_status"] == "OK"

    # Non-default MAR reduces Sortino cleanly vs lower MAR
    low_mar = compute_return_series_metrics(rets, periods_per_year=4.0, rf_annual=0.065, mar_annual=0.02)
    high_mar = compute_return_series_metrics(rets, periods_per_year=4.0, rf_annual=0.065, mar_annual=0.14)
    assert low_mar["sortino_ratio"] > high_mar["sortino_ratio"]


def test_sortino_edge_cases_zero_downside_missing_and_below_mar():
    # All returns strictly above MAR -> zero downside deviation -> Sortino unavailable (None, never inflated)
    above = compute_sortino_metrics([0.05, 0.06, 0.07, 0.08], periods_per_year=4.0, mar_annual=0.04)
    assert above["downside_deviation_pct"] == 0.0
    assert above["sortino_ratio"] is None
    assert above["sortino_status"] == "UNAVAILABLE_ZERO_DOWNSIDE_DEVIATION"

    # Constant returns equal/above MAR -> zero downside dev
    const = compute_sortino_metrics([0.04, 0.04, 0.04, 0.04], periods_per_year=4.0, mar_annual=0.04)
    assert const["downside_deviation_pct"] == 0.0
    assert const["sortino_ratio"] is None

    # All returns below MAR -> negative Sortino matching reference
    neg = [-0.04, -0.02, -0.05, -0.03]
    exp_s, exp_dd = _ref_sortino(neg, periods_per_year=4.0, mar_annual=0.065)
    below = compute_sortino_metrics(neg, periods_per_year=4.0, mar_annual=0.065)
    assert below["sortino_ratio"] == pytest.approx(exp_s, abs=1e-6)
    assert below["sortino_ratio"] < 0.0
    assert below["downside_deviation_pct"] == pytest.approx(exp_dd, abs=1e-6)

    # Missing / non-finite values filtered cleanly; insufficient < 2 obs -> None
    filtered = compute_sortino_metrics([0.10, float("nan"), -0.05, float("inf"), 0.08], periods_per_year=4.0, mar_annual=0.065)
    exp_f_s, _ = _ref_sortino([0.10, -0.05, 0.08], periods_per_year=4.0, mar_annual=0.065)
    assert filtered["sortino_ratio"] == pytest.approx(exp_f_s, abs=1e-6)

    insuff = compute_sortino_metrics([0.05], periods_per_year=4.0, mar_annual=0.065)
    assert insuff["sortino_ratio"] is None
    assert insuff["downside_deviation_pct"] is None
    assert insuff["sortino_status"] == "UNAVAILABLE_INSUFFICIENT_OBS"

    with pytest.raises(ValueError):
        compute_sortino_metrics([0.05, 0.06], periods_per_year=4.0, mar_annual=-1.0)


# ---------------------------------------------------------------------------
# Task D & G: Custom Portfolio Weights & Trade Statistics
# ---------------------------------------------------------------------------


def test_custom_portfolio_weighting_compounding_and_validation():
    w_tilt_a = {
        "weights_pct": {"HDFCBANK.NS": 70.0, "ICICIBANK.NS": 20.0, "SBIN.NS": 10.0},
        "normalize_weights": False,
        "rebalance_mode": "quarterly",
        "transaction_cost_bps": 10,
        "mar_pct": 6.5,
    }
    w_tilt_b = {
        "weights_pct": {"HDFCBANK.NS": 10.0, "ICICIBANK.NS": 20.0, "SBIN.NS": 70.0},
        "normalize_weights": False,
        "rebalance_mode": "quarterly",
        "transaction_cost_bps": 10,
        "mar_pct": 6.5,
    }
    res_a = client.post("/portfolio/custom", json=w_tilt_a).json()
    res_b = client.post("/portfolio/custom", json=w_tilt_b).json()
    _assert_strict_json(res_a)
    _assert_strict_json(res_b)

    assert res_a["estimable"] is True
    assert res_b["estimable"] is True
    main_a = next(s for s in res_a["strategies_summary"] if s["id"] == "Custom_Portfolio")
    main_b = next(s for s in res_b["strategies_summary"] if s["id"] == "Custom_Portfolio")
    ew_a = next(s for s in res_a["strategies_summary"] if s["id"] == "Equal_Weight_Matched")

    # Different weights produce genuinely different compounded outcomes
    assert main_a["cumulative_return_pct"] != main_b["cumulative_return_pct"]
    assert main_a["cumulative_return_pct"] != ew_a["cumulative_return_pct"]
    assert main_a["gross_cumulative_return_pct"] > main_a["cumulative_return_pct"]
    assert main_a["total_cost_drag_pct"] > 0.0
    assert main_a["sortino_ratio"] is not None
    assert main_a["downside_deviation_pct"] is not None

    # Verify cumulative compounding consistency directly from rebalance_log net returns
    recomp = 100.0
    for row in res_a["rebalance_log"]:
        recomp *= 1.0 + (row["net_return_pct"] / 100.0)
    assert res_a["cumulative_series"][-1]["custom_net_idx"] == pytest.approx(recomp, rel=0.02, abs=0.5)

    # Buy & hold vs quarterly rebalance turnover check
    bh_res = client.post(
        "/portfolio/custom",
        json={**w_tilt_a, "rebalance_mode": "buy_and_hold"},
    ).json()
    assert all(r["turnover_pct"] == 0.0 for r in bh_res["rebalance_log"][1:])
    assert bh_res["rebalance_log"][0]["turnover_pct"] == 100.0

    # Explicit normalization
    norm_res = client.post(
        "/portfolio/custom",
        json={"weights_pct": {"HDFCBANK.NS": 60.0, "ICICIBANK.NS": 60.0}, "normalize_weights": True},
    )
    assert norm_res.status_code == 200
    nd = norm_res.json()
    assert nd["weights_normalized"] is True
    assert nd["submitted_weight_sum_pct"] == 120.0
    assert nd["effective_weights_pct"] == {"HDFCBANK.NS": 50.0, "ICICIBANK.NS": 50.0}

    # Missing constituent return alignment (AUBANK listed later than HDFC)
    strict_res = client.post(
        "/portfolio/custom",
        json={"weights_pct": {"HDFCBANK.NS": 50.0, "AUBANK.NS": 50.0}, "missing_return_policy": "strict"},
    ).json()
    renorm_res = client.post(
        "/portfolio/custom",
        json={"weights_pct": {"HDFCBANK.NS": 50.0, "AUBANK.NS": 50.0}, "missing_return_policy": "renormalize_available"},
    ).json()
    assert len(strict_res["skipped_periods"]) > 0
    assert renorm_res["num_periods"] > strict_res["num_periods"]
    assert len(renorm_res["renormalized_periods"]) > 0

    # Strict validation rejections -> HTTP 422
    assert client.post("/portfolio/custom", json={"weights_pct": {"HDFCBANK.NS": -10.0, "ICICIBANK.NS": 110.0}}).status_code == 422
    assert client.post("/portfolio/custom", json={"weights_pct": {"HDFCBANK.NS": 0.0, "ICICIBANK.NS": 0.0}}).status_code == 422
    assert client.post("/portfolio/custom", json={"weights_pct": {"HDFCBANK.NS": 40.0, "ICICIBANK.NS": 40.0}, "normalize_weights": False}).status_code == 422
    assert client.post("/portfolio/custom", json={"weights_pct": {"FAKEBANK.NS": 100.0}}).status_code == 422


# ---------------------------------------------------------------------------
# Task F & G: Configurable Strategy Builder & Performance Statistics
# ---------------------------------------------------------------------------


def test_strategy_builder_execution_validation_and_pit_alignment():
    valid_q = client.post(
        "/portfolio/strategy",
        json={
            "strategy_name": "Quarterly Quality Q3",
            "rebalance_frequency": "quarterly",
            "return_horizon": "3m",
            "ranking_factor": "composite_f_score",
            "ranking_direction": "auto",
            "num_quantiles": 3,
            "selected_quantile": 3,
            "position_mode": "long_only",
            "weighting_scheme": "equal",
            "benchmark_symbol": "^NSEBANK",
            "transaction_cost_bps": 25,
            "mar_pct": 8.0,
        },
    )
    assert valid_q.status_code == 200
    sq = valid_q.json()
    _assert_strict_json(sq)
    assert sq["estimable"] is True
    assert sq["num_rebalances"] >= 20
    assert len(sq["quantile_summary"]) == 3
    assert len(sq["rebalance_log"]) == sq["num_rebalances"]
    assert len(sq["constituent_exposures"]) >= 3

    strat_s = next(s for s in sq["strategies_summary"] if s["id"] == "Selected_Strategy")
    assert strat_s["mar_annual_pct"] == 8.0
    assert strat_s["gross_cumulative_return_pct"] > strat_s["cumulative_return_pct"]
    assert strat_s["sortino_ratio"] is not None

    # Alternate benchmark (^NSEI) & annual non-overlapping rebalancing
    valid_a = client.post(
        "/portfolio/strategy",
        json={
            "strategy_name": "Annual ROE vs NIFTY50",
            "rebalance_frequency": "annual",
            "return_horizon": "12m",
            "ranking_factor": "roe",
            "num_quantiles": 2,
            "selected_quantile": 2,
            "benchmark_symbol": "^NSEI",
            "transaction_cost_bps": 0,
        },
    )
    assert valid_a.status_code == 200
    sa = valid_a.json()
    _assert_strict_json(sa)
    assert sa["estimable"] is True
    assert sa["config"]["benchmark_symbol"] == "^NSEI"

    # Insufficient data window handled cleanly without fabricated metrics
    tiny = client.post(
        "/portfolio/strategy",
        json={
            "strategy_name": "Tiny Window",
            "start_date": "2025-01-01",
            "end_date": "2025-04-01",
            "rebalance_frequency": "quarterly",
            "return_horizon": "3m",
        },
    )
    assert tiny.status_code == 200
    assert tiny.json()["estimable"] is False

    # Unsupported / invalid strategy configs -> HTTP 422
    assert client.post("/portfolio/strategy", json={"strategy_name": "Monthly", "rebalance_frequency": "monthly", "return_horizon": "3m"}).status_code == 422
    assert client.post("/portfolio/strategy", json={"strategy_name": "Overlap", "rebalance_frequency": "quarterly", "return_horizon": "12m"}).status_code == 422
    assert client.post("/portfolio/strategy", json={"strategy_name": "Short", "position_mode": "long_short"}).status_code == 422
    assert client.post("/portfolio/strategy", json={"strategy_name": "SmallUniv", "symbols": ["HDFCBANK.NS", "SBIN.NS"], "num_quantiles": 4}).status_code == 422

    # Verify default /portfolio/analysis includes Sortino & MAR query parameter
    default_ov = client.get("/portfolio/analysis?factor=roe&transaction_cost_bps=10&mar_pct=7.5")
    assert default_ov.status_code == 200
    ov_data = default_ov.json()
    _assert_strict_json(ov_data)
    assert ov_data["mar_annual_pct"] == 7.5
    assert "sortino_ratio" in ov_data["strategies_summary"][0]
    assert "downside_deviation_pct" in ov_data["strategies_summary"][0]
