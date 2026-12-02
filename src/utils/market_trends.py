import pandas as pd
import numpy as np
from typing import Optional, Dict, Any


def get_recent_trend(df: pd.DataFrame) -> Optional[str]:
    """
    Preserved original helper for backward compatibility with existing tests and UI.
    """
    if len(df) < 14:
        return None
    recent = df['y'].iloc[-7:].mean()
    previous = df['y'].iloc[-14:-7].mean()
    return "positive momentum" if recent > previous else "negative momentum"


def analyze_technical_indicators(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Computes core technical indicators (RSI, MACD, SMA 20/50/200, Bollinger Bands)
    and rule-based momentum signals directly from Prophet-formatted OHLCV ('ds', 'y').
    Works 100% locally without any API keys.
    """
    if df is None or df.empty or len(df) < 15:
        return {
            "available": False,
            "reason": "Insufficient historical data (minimum 15 data points required).",
            "overall_signal": "Neutral",
            "signals": [],
            "metrics": {},
            "chart_df": pd.DataFrame()
        }

    data = df.copy().sort_values("ds").reset_index(drop=True)
    close = data["y"].astype(float)
    current_price = float(close.iloc[-1])

    # --- 1. Moving Averages (SMA 20, SMA 50, SMA 200) ---
    data["SMA_20"] = close.rolling(window=20, min_periods=1).mean()
    data["SMA_50"] = close.rolling(window=50, min_periods=1).mean()
    data["SMA_200"] = close.rolling(window=200, min_periods=1).mean()

    sma_20 = float(data["SMA_20"].iloc[-1])
    sma_50 = float(data["SMA_50"].iloc[-1])
    sma_200 = float(data["SMA_200"].iloc[-1])

    # --- 2. 14-Day Relative Strength Index (RSI) ---
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    data["RSI"] = 100 - (100 / (1 + rs))
    data["RSI"] = data["RSI"].fillna(50.0)
    rsi_val = float(data["RSI"].iloc[-1])

    # --- 3. MACD (12, 26, 9) ---
    ema_12 = close.ewm(span=12, adjust=False).mean()
    ema_26 = close.ewm(span=26, adjust=False).mean()
    data["MACD"] = ema_12 - ema_26
    data["MACD_Signal"] = data["MACD"].ewm(span=9, adjust=False).mean()
    data["MACD_Hist"] = data["MACD"] - data["MACD_Signal"]

    macd_val = float(data["MACD"].iloc[-1])
    macd_sig = float(data["MACD_Signal"].iloc[-1])

    # --- 4. Bollinger Bands (20-day, 2 std) ---
    std_20 = close.rolling(window=20, min_periods=1).std().fillna(0)
    data["BB_Upper"] = data["SMA_20"] + (2 * std_20)
    data["BB_Lower"] = data["SMA_20"] - (2 * std_20)
    bb_upper = float(data["BB_Upper"].iloc[-1])
    bb_lower = float(data["BB_Lower"].iloc[-1])

    # --- 5. Annualized Volatility (20-day rolling) ---
    daily_returns = close.pct_change().dropna()
    volatility_pct = float(daily_returns.tail(20).std() * np.sqrt(252) * 100) if len(daily_returns) >= 5 else 0.0

    # --- 6. Rule-Based Signal Scoring (No-API Decision Engine) ---
    score = 0
    signal_notes = []

    # RSI rules
    if rsi_val >= 70:
        score -= 1
        signal_notes.append(f"RSI Overbought ({rsi_val:.1f} >= 70) — Potential pullback risk")
    elif rsi_val <= 30:
        score += 1
        signal_notes.append(f"RSI Oversold ({rsi_val:.1f} <= 30) — Potential rebound zone")
    elif rsi_val > 55:
        score += 1
        signal_notes.append(f"RSI Bullish Momentum ({rsi_val:.1f})")
    elif rsi_val < 45:
        score -= 1
        signal_notes.append(f"RSI Bearish Momentum ({rsi_val:.1f})")
    else:
        signal_notes.append(f"RSI Neutral ({rsi_val:.1f})")

    # Trend vs Moving Averages
    if current_price > sma_50:
        score += 1
        signal_notes.append(f"Price above 50-SMA ({sma_50:,.2f}) — Short/Mid-term uptrend")
    else:
        score -= 1
        signal_notes.append(f"Price below 50-SMA ({sma_50:,.2f}) — Short/Mid-term downtrend")

    if len(data) >= 100:
        if sma_50 > sma_200:
            score += 1
            signal_notes.append("Golden Cross alignment (50-SMA > 200-SMA)")
        else:
            score -= 1
            signal_notes.append("Death Cross alignment (50-SMA < 200-SMA)")

    # MACD crossover
    if macd_val > macd_sig:
        score += 1
        signal_notes.append(f"MACD Bullish ({macd_val:.2f} > Signal {macd_sig:.2f})")
    else:
        score -= 1
        signal_notes.append(f"MACD Bearish ({macd_val:.2f} < Signal {macd_sig:.2f})")

    # Overall Technical Rating
    if score >= 3:
        overall_signal = "Strongly Bullish"
    elif score >= 1:
        overall_signal = "Bullish"
    elif score <= -3:
        overall_signal = "Strongly Bearish"
    elif score <= -1:
        overall_signal = "Bearish"
    else:
        overall_signal = "Neutral"

    metrics = {
        "RSI (14)": f"{rsi_val:.2f}",
        "MACD": f"{macd_val:.2f}",
        "MACD Signal": f"{macd_sig:.2f}",
        "SMA 20": f"{sma_20:,.2f}",
        "SMA 50": f"{sma_50:,.2f}",
        "SMA 200": f"{sma_200:,.2f}",
        "Bollinger Upper": f"{bb_upper:,.2f}",
        "Bollinger Lower": f"{bb_lower:,.2f}",
        "Annualized Volatility": f"{volatility_pct:.2f}%"
    }

    return {
        "available": True,
        "reason": "",
        "overall_signal": overall_signal,
        "score": score,
        "signals": signal_notes,
        "metrics": metrics,
        "chart_df": data.tail(180)  # Last ~6 months for crisp Plotly technical overlay
    }
