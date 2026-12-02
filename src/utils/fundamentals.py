import yfinance as yf
import pandas as pd
from typing import Dict, Any
from config.logger_config import setup_logger

logger = setup_logger("fundamentals")


def _detect_is_equity(ticker_symbol: str, info: dict) -> bool:
    """
    Determines whether the asset is an equity (stock) vs. Crypto, Forex, or Commodity.
    """
    symbol = ticker_symbol.upper().strip()
    if symbol.endswith(("=X", "=F", "-USD", "-INR", "-EUR", "-GBP")):
        return False

    quote_type = str(info.get("quoteType", "")).upper()
    if quote_type in ("CRYPTOCURRENCY", "CURRENCY", "FUTURE", "INDEX"):
        return False

    return True


def _format_large_number(value: Any, currency: str = "$") -> str:
    """
    Formats large financial numbers into readable T / B / M suffixes.
    """
    if value is None or not isinstance(value, (int, float)) or pd.isna(value):
        return "N/A"
    abs_val = abs(value)
    sign = "-" if value < 0 else ""
    if abs_val >= 1e12:
        return f"{sign}{currency}{abs_val / 1e12:.2f}T"
    if abs_val >= 1e9:
        return f"{sign}{currency}{abs_val / 1e9:.2f}B"
    if abs_val >= 1e6:
        return f"{sign}{currency}{abs_val / 1e6:.2f}M"
    return f"{sign}{currency}{abs_val:,.2f}"


def _extract_statement_fallbacks(stock: yf.Ticker, q_fin: pd.DataFrame) -> Dict[str, Any]:
    """
    Computes core valuation & balance sheet metrics from fast_info and quarterly statements
    whenever Yahoo Finance blocks/rate-limits stock.info on cloud servers.
    """
    fb: Dict[str, Any] = {}
    last_price = None
    shares = None

    try:
        fi = stock.fast_info
        if fi:
            fb["marketCap"] = fi.get("marketCap")
            last_price = fi.get("lastPrice") or fi.get("previousClose")
            shares = fi.get("shares")
            if not fb["marketCap"] and last_price and shares:
                fb["marketCap"] = float(last_price) * float(shares)
    except Exception:
        pass

    ttm_net_inc = None
    ttm_rev = None
    try:
        if q_fin is not None and not q_fin.empty:
            if "Net Income" in q_fin.index:
                ni_vals = pd.to_numeric(q_fin.loc["Net Income"].iloc[:4], errors="coerce").dropna()
                if not ni_vals.empty:
                    ttm_net_inc = float(ni_vals.sum() * (4 / len(ni_vals)))
            if "Total Revenue" in q_fin.index:
                rev_vals = pd.to_numeric(q_fin.loc["Total Revenue"].iloc[:4], errors="coerce").dropna()
                if not rev_vals.empty:
                    ttm_rev = float(rev_vals.sum() * (4 / len(rev_vals)))

            if ttm_net_inc and ttm_rev and ttm_rev != 0:
                fb["profitMargins"] = ttm_net_inc / ttm_rev
            if ttm_net_inc and shares and shares > 0:
                fb["trailingEps"] = ttm_net_inc / float(shares)
            if ttm_net_inc and ttm_net_inc > 0 and fb.get("marketCap"):
                fb["trailingPE"] = float(fb["marketCap"]) / ttm_net_inc
    except Exception:
        pass

    try:
        q_bs = stock.quarterly_balance_sheet
        if q_bs is not None and not q_bs.empty:
            equity = None
            for eq_key in ["Stockholders Equity", "Total Equity Gross Minority Interest", "Common Stock Equity"]:
                if eq_key in q_bs.index:
                    eq_series = pd.to_numeric(q_bs.loc[eq_key], errors="coerce").dropna()
                    if not eq_series.empty:
                        equity = float(eq_series.iloc[0])
                        break

            total_debt = None
            if "Total Debt" in q_bs.index:
                debt_series = pd.to_numeric(q_bs.loc["Total Debt"], errors="coerce").dropna()
                if not debt_series.empty:
                    total_debt = float(debt_series.iloc[0])

            if equity and equity != 0:
                if ttm_net_inc is not None:
                    fb["returnOnEquity"] = ttm_net_inc / equity
                if fb.get("marketCap") and equity > 0:
                    fb["priceToBook"] = float(fb["marketCap"]) / equity
                if total_debt is not None and equity > 0:
                    fb["debtToEquity"] = (total_debt / equity) * 100.0
    except Exception:
        pass

    return fb
def get_fundamentals_and_results(ticker_symbol: str, currency: str = "$") -> Dict[str, Any]:
    """
    Fetches fundamental valuation ratios and quarterly financial results via yfinance
    (Zero API key required). Includes statement fallbacks and rule-based scoring.
    """
    try:
        stock = yf.Ticker(ticker_symbol)
        info = stock.info or {}

        if not _detect_is_equity(ticker_symbol, info):
            return {
                "is_equity": False,
                "reason": f"Fundamentals and quarterly earnings apply to Equities only (Skipped for {ticker_symbol}).",
                "metrics": {},
                "rule_rating": "N/A (Non-Equity Asset)",
                "rule_notes": [],
                "quarterly_results": pd.DataFrame()
            }

        q_fin = stock.quarterly_financials
        fb = _extract_statement_fallbacks(stock, q_fin)

        # --- 1. Extract Key Fundamental Ratios (with Statement Fallbacks) ---
        market_cap = info.get("marketCap") or fb.get("marketCap")
        trailing_pe = info.get("trailingPE") or fb.get("trailingPE")
        forward_pe = info.get("forwardPE")
        pb_ratio = info.get("priceToBook") or fb.get("priceToBook")
        roe = info.get("returnOnEquity") if info.get("returnOnEquity") is not None else fb.get("returnOnEquity")
        debt_to_equity = info.get("debtToEquity") if info.get("debtToEquity") is not None else fb.get("debtToEquity")
        profit_margin = info.get("profitMargins") if info.get("profitMargins") is not None else fb.get("profitMargins")
        div_yield = info.get("dividendYield")
        eps_trailing = info.get("trailingEps") if info.get("trailingEps") is not None else fb.get("trailingEps")

        metrics = {
            "Market Cap": _format_large_number(market_cap, currency),
            "Trailing P/E": f"{trailing_pe:.2f}" if isinstance(trailing_pe, (int, float)) else "N/A",
            "Forward P/E": f"{forward_pe:.2f}" if isinstance(forward_pe, (int, float)) else "N/A",
            "Price-to-Book (P/B)": f"{pb_ratio:.2f}" if isinstance(pb_ratio, (int, float)) else "N/A",
            "ROE (%)": f"{roe * 100:.2f}%" if isinstance(roe, (int, float)) else "N/A",
            "Profit Margin (%)": f"{profit_margin * 100:.2f}%" if isinstance(profit_margin, (int, float)) else "N/A",
            "Debt-to-Equity": f"{debt_to_equity:.2f}" if isinstance(debt_to_equity, (int, float)) else "N/A",
            "Trailing EPS": f"{currency}{eps_trailing:.2f}" if isinstance(eps_trailing, (int, float)) else "N/A",
            "Dividend Yield": f"{div_yield * 100:.2f}%" if isinstance(div_yield, (int, float)) else "0.00%"
        }

        # --- 2. Rule-Based Fundamental Evaluation (Works Without API) ---
        score = 0
        notes = []

        if isinstance(trailing_pe, (int, float)) and trailing_pe > 0:
            if trailing_pe < 20:
                score += 1
                notes.append(f"Attractive Valuation (P/E: {trailing_pe:.1f})")
            elif trailing_pe > 40:
                score -= 1
                notes.append(f"Rich Valuation (P/E: {trailing_pe:.1f})")
            else:
                notes.append(f"Moderate Valuation (P/E: {trailing_pe:.1f})")

        if isinstance(roe, (int, float)):
            if roe >= 0.15:
                score += 1
                notes.append(f"Strong Profitability (ROE: {roe * 100:.1f}%)")
            elif roe < 0.05:
                score -= 1
                notes.append(f"Weak Return on Equity (ROE: {roe * 100:.1f}%)")

        if isinstance(debt_to_equity, (int, float)):
            if debt_to_equity < 100:
                score += 1
                notes.append("Healthy Balance Sheet (Low Debt)")
            elif debt_to_equity > 200:
                score -= 1
                notes.append("High Leverage (Elevated Debt-to-Equity)")

        if score >= 2:
            rule_rating = "Strong Fundamentals"
        elif score <= -1:
            rule_rating = "Weak / Stretched Fundamentals"
        else:
            rule_rating = "Balanced Fundamentals"

        # --- 3. Extract Quarterly Financial Results ---
        results_df = pd.DataFrame()

        if q_fin is not None and not q_fin.empty:
            target_rows = ["Total Revenue", "Operating Income", "Net Income"]
            available_rows = [row for row in target_rows if row in q_fin.index]

            if available_rows:
                sub_df = q_fin.loc[available_rows].iloc[:, :4].T
                sub_df = sub_df.sort_index(ascending=True)

                formatted_rows = []
                prev_rev = None

                for date_idx, row_vals in sub_df.iterrows():
                    period_str = date_idx.strftime("%Y-%m-%d") if hasattr(date_idx, "strftime") else str(date_idx)
                    rev = row_vals.get("Total Revenue")
                    op_inc = row_vals.get("Operating Income")
                    net_inc = row_vals.get("Net Income")

                    qoq_growth = "N/A"
                    if isinstance(rev, (int, float)) and isinstance(prev_rev, (int, float)) and prev_rev != 0:
                        pct_change = ((rev - prev_rev) / abs(prev_rev)) * 100
                        qoq_growth = f"{pct_change:+.2f}%"
                    prev_rev = rev

                    formatted_rows.append({
                        "Quarter": period_str,
                        "Total Revenue": _format_large_number(rev, currency),
                        "Revenue QoQ": qoq_growth,
                        "Operating Income": _format_large_number(op_inc, currency),
                        "Net Income": _format_large_number(net_inc, currency),
                    })

                results_df = pd.DataFrame(formatted_rows[::-1])

        return {
            "is_equity": True,
            "reason": "",
            "metrics": metrics,
            "rule_rating": rule_rating,
            "rule_notes": notes,
            "quarterly_results": results_df
        }

    except Exception as e:
        logger.error(f"Error fetching fundamentals for {ticker_symbol}: {str(e)}")
        return {
            "is_equity": True,
            "reason": f"Unable to fetch fundamental data: {str(e)}",
            "metrics": {},
            "rule_rating": "Data Unavailable",
            "rule_notes": [],
            "quarterly_results": pd.DataFrame()
        }
