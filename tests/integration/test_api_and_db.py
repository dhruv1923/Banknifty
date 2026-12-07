import json
from fastapi.testclient import TestClient

from app.api.main import app, db

client = TestClient(app)


def test_duckdb_tables_populated():
    companies = db.fetch_df("SELECT COUNT(*) AS c FROM companies").iloc[0]["c"]
    prices = db.fetch_df("SELECT COUNT(*) AS c FROM prices").iloc[0]["c"]
    benchmarks = db.fetch_df("SELECT COUNT(*) AS c FROM benchmarks").iloc[0]["c"]
    obs = db.fetch_df("SELECT COUNT(*) AS c FROM research_observations").iloc[0]["c"]
    assert companies == 14
    assert prices > 10000
    assert benchmarks > 2000
    assert obs == 460


def test_core_endpoints_strict_json_and_200():
    endpoints = [
        "/health",
        "/universe",
        "/constituents/history",
        "/dataset/summary",
        "/dataset/observations?limit=50",
        "/dataset/timeseries",
        "/market/overview",
        "/market/prices?symbols=HDFCBANK.NS,SBIN.NS",
        "/fundamentals/definitions",
        "/fundamentals/panel",
        "/banks/HDFCBANK.NS/detail",
        "/screener",
        "/statistics/descriptive",
        "/statistics/vif",
        "/statistics/correlation?method=pearson",
        "/statistics/correlation?method=spearman",
        "/econometrics/regression",
        "/econometrics/regression?model_type=pooled_ols",
        "/econometrics/regression?model_type=bank_fe",
        "/econometrics/robustness",
        "/portfolio/results",
        "/portfolio/analysis?transaction_cost_bps=0",
        "/data-quality",
        "/data-sources",
        "/provenance",
        "/predict/banks",
    ]
    for ep in endpoints:
        resp = client.get(ep)
        assert resp.status_code == 200, f"Endpoint {ep} returned {resp.status_code}"
        payload = resp.json()
        # Ensure strict RFC-8259 JSON without NaN/Infinity
        serialized = json.dumps(payload, allow_nan=False)
        assert len(serialized) > 2


def test_market_overview_date_filter_and_bank_404():
    full = client.get("/market/overview?start_date=2016-01-01&end_date=2025-12-31").json()
    short = client.get("/market/overview?start_date=2023-01-01&end_date=2025-12-31").json()
    assert len(full["monthly_returns"]) > len(short["monthly_returns"])
    assert "^NSEBANK" in full["benchmarks"]

    missing_bank = client.get("/banks/NOT_A_BANK.NS/detail")
    assert missing_bank.status_code == 404


def test_screener_filters_and_sorting():
    unfiltered = client.get("/screener").json()
    filtered = client.get("/screener?min_roe=12&max_nnpa=1.5&active_only=true").json()
    assert unfiltered["total_universe"] == 14
    assert filtered["matched_count"] <= unfiltered["matched_count"]
    for row in filtered["results"]:
        assert row["roe"] >= 12.0
        assert row["nnpa_ratio"] <= 1.5
        assert row["is_active"] is True


def test_portfolio_transaction_costs_reduce_returns():
    gross = client.get("/portfolio/analysis?factor=composite_f_score&transaction_cost_bps=0").json()
    net = client.get("/portfolio/analysis?factor=composite_f_score&transaction_cost_bps=50").json()
    gross_ew = [s for s in gross["strategies_summary"] if s["id"] == "Equal_Weighted"][0]["cumulative_return_pct"]
    net_ew = [s for s in net["strategies_summary"] if s["id"] == "Equal_Weighted"][0]["cumulative_return_pct"]
    assert gross_ew > net_ew


def test_prediction_endpoint():
    resp = client.post("/predict", json={"symbol": "HDFCBANK.NS", "roa": 1.8, "nnpa_ratio": 0.4})
    assert resp.status_code == 200
    body = resp.json()
    assert body["symbol"] == "HDFCBANK.NS"
    assert "predicted_return_pct" in body["prediction"]


def test_narrow_1y_date_range_edge_cases_and_latest_row_integrity():
    # Narrow 1Y range where 12M forward returns are unrealized must not 500
    reg = client.get("/econometrics/regression?model_type=twoway_fe&dependent_var=excess_12m_return&start_date=2025-01-01&end_date=2026-01-01")
    assert reg.status_code == 200
    reg_body = reg.json()
    assert reg_body.get("insufficient_data") is True

    port = client.get("/portfolio/analysis?factor=composite_f_score&start_date=2025-01-01&end_date=2026-01-01")
    assert port.status_code == 200
    port_body = port.json()
    assert port_body["num_quarters"] >= 1

    # Latest bank snapshot on 2025-09-30 must NOT mix 2024's future_12m_return into 2025-09-30
    panel = client.get("/fundamentals/panel").json()
    hdfc = [r for r in panel["latest_by_bank"] if r["symbol"] == "HDFCBANK.NS"][0]
    assert hdfc["as_of_date"].startswith("2025-09-30")
    assert hdfc["future_12m_return"] is None
