import os
import sys
import pandas as pd
from unittest.mock import patch, MagicMock

# Ensure src is discoverable by pytest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../src")))

from utils.fundamentals import get_fundamentals_and_results


@patch("utils.fundamentals.yf.Ticker")
def test_equity_fundamentals_and_results_success(mock_ticker_cls):
    """Verify equity tickers return formatted ratios, rule ratings, and QoQ quarterly results."""
    mock_instance = MagicMock()
    mock_instance.info = {
        "quoteType": "EQUITY",
        "marketCap": 2_500_000_000_000,
        "trailingPE": 18.5,
        "forwardPE": 16.2,
        "priceToBook": 5.4,
        "returnOnEquity": 0.24,
        "debtToEquity": 45.0,
        "profitMargins": 0.21,
        "dividendYield": 0.015,
        "trailingEps": 6.45
    }

    # Mock 2 quarters of financials (columns are dates, newest first as returned by yfinance)
    dates = pd.to_datetime(["2026-09-30", "2026-06-30"])
    mock_q_fin = pd.DataFrame(
        {
            dates[0]: [110_000_000_000, 33_000_000_000, 25_000_000_000],
            dates[1]: [100_000_000_000, 30_000_000_000, 22_000_000_000],
        },
        index=["Total Revenue", "Operating Income", "Net Income"]
    )
    mock_instance.quarterly_financials = mock_q_fin
    mock_ticker_cls.return_value = mock_instance

    result = get_fundamentals_and_results("AAPL", currency="$")

    assert result["is_equity"] is True
    assert result["rule_rating"] == "Strong Fundamentals"
    assert result["metrics"]["Market Cap"] == "$2.50T"
    assert result["metrics"]["Trailing P/E"] == "18.50"
    assert result["metrics"]["ROE (%)"] == "24.00%"

    df_res = result["quarterly_results"]
    assert not df_res.empty
    assert len(df_res) == 2
    assert df_res.iloc[0]["Quarter"] == "2026-09-30"
    assert df_res.iloc[0]["Total Revenue"] == "$110.00B"
    assert df_res.iloc[0]["Revenue QoQ"] == "+10.00%"


@patch("utils.fundamentals.yf.Ticker")
def test_non_equity_asset_skipped_gracefully(mock_ticker_cls):
    """Verify Crypto, Forex, and Commodity tickers skip fundamentals cleanly."""
    mock_instance = MagicMock()
    mock_instance.info = {"quoteType": "CRYPTOCURRENCY"}
    mock_ticker_cls.return_value = mock_instance

    for symbol in ["BTC-USD", "EURUSD=X", "GC=F"]:
        result = get_fundamentals_and_results(symbol, currency="$")
        assert result["is_equity"] is False
        assert "Equities only" in result["reason"]
        assert result["quarterly_results"].empty


@patch("utils.fundamentals.yf.Ticker")
def test_handles_missing_or_broken_yfinance_data(mock_ticker_cls):
    """Verify exceptions during yfinance fetch return safe fallback dictionary."""
    mock_ticker_cls.side_effect = Exception("Network timeout")

    result = get_fundamentals_and_results("RELIANCE.NS", currency="₹")

    assert result["is_equity"] is True
    assert result["rule_rating"] == "Data Unavailable"
    assert "Unable to fetch fundamental data" in result["reason"]
    assert result["quarterly_results"].empty
