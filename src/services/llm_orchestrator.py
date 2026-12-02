import os
import json
import streamlit as st
from typing import Dict, Any, List, Optional
from groq import Groq
from config.logger_config import setup_logger

logger = setup_logger("llm_orchestrator")


def is_groq_configured() -> bool:
    """Safely checks if GROQ_API_KEY exists in Streamlit secrets or environment variables."""
    try:
        key = st.secrets.get("GROQ_API_KEY") or os.getenv("GROQ_API_KEY")
        return bool(key and str(key).strip())
    except Exception:
        return bool(os.getenv("GROQ_API_KEY"))


def _get_groq_key() -> Optional[str]:
    try:
        return st.secrets.get("GROQ_API_KEY") or os.getenv("GROQ_API_KEY")
    except Exception:
        return os.getenv("GROQ_API_KEY")


def _local_rule_based_synthesis(
    ticker: str,
    asset_class: str,
    headlines: List[str],
    technicals: Optional[Dict[str, Any]] = None,
    fundamentals: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Zero-API local rule engine that scores headlines and synthesizes Technicals,
    Fundamentals, Results, and News without requiring any external LLM API.
    """
    pos_keywords = (
        "surge", "gain", "profit", "beat", "growth", "bull", "rise", "high",
        "upgrade", "record", "rally", "strong", "expand", "outperform", "buy"
    )
    neg_keywords = (
        "drop", "loss", "fall", "miss", "crash", "bear", "cut", "low",
        "downgrade", "decline", "slump", "weak", "warn", "lawsuit", "sell"
    )

    breakdown = []
    total_score = 0.0

    for h in headlines:
        text_lower = h.lower()
        pos_hits = sum(1 for w in pos_keywords if w in text_lower)
        neg_hits = sum(1 for w in neg_keywords if w in text_lower)

        if pos_hits > neg_hits:
            h_score = min(0.75, 0.25 * (pos_hits - neg_hits))
        elif neg_hits > pos_hits:
            h_score = max(-0.75, -0.25 * (neg_hits - pos_hits))
        else:
            h_score = 0.0

        total_score += h_score
        breakdown.append({
            "headline": h,
            "score": round(h_score, 2),
            "impact_weight": round(1.0 / max(len(headlines), 1), 2)
        })

    composite_score = round(total_score / len(headlines), 2) if headlines else 0.0

    if composite_score >= 0.35:
        label = "Strongly Bullish (Rule Engine)"
    elif composite_score >= 0.10:
        label = "Bullish (Rule Engine)"
    elif composite_score <= -0.35:
        label = "Strongly Bearish (Rule Engine)"
    elif composite_score <= -0.10:
        label = "Bearish (Rule Engine)"
    else:
        label = "Neutral (Rule Engine)"

    # Build structured 4-pillar summary text
    tech_str = "Not calculated"
    if technicals and technicals.get("available"):
        t_sig = technicals.get("overall_signal", "Neutral")
        rsi = technicals.get("metrics", {}).get("RSI (14)", "N/A")
        macd = technicals.get("metrics", {}).get("MACD", "N/A")
        tech_str = f"{t_sig} (RSI: {rsi}, MACD: {macd})"

    fund_str = "N/A (Non-Equity Asset)"
    res_str = "No quarterly earnings applicable"
    if fundamentals and fundamentals.get("is_equity"):
        fund_str = fundamentals.get("rule_rating", "Balanced Fundamentals")
        notes = fundamentals.get("rule_notes", [])
        if notes:
            fund_str += f" — {', '.join(notes[:2])}"

        q_df = fundamentals.get("quarterly_results")
        if q_df is not None and not q_df.empty:
            latest_q = q_df.iloc[0]
            res_str = (
                f"Latest Quarter ({latest_q.get('Quarter', 'N/A')}): "
                f"Revenue {latest_q.get('Total Revenue', 'N/A')} "
                f"(QoQ: {latest_q.get('Revenue QoQ', 'N/A')}), "
                f"Net Income {latest_q.get('Net Income', 'N/A')}"
            )
        else:
            res_str = "Quarterly financial statements unavailable via Yahoo Finance."

    news_str = (
        f"Analyzed {len(headlines)} recent headlines with net score {composite_score:+.2f}."
        if headlines else "No recent headlines found."
    )

    summary = (
        f"**[Offline / No-API Quantitative Briefing — {ticker} ({asset_class})]**\n"
        f"- **Technical Momentum:** {tech_str}\n"
        f"- **Fundamental Profile:** {fund_str}\n"
        f"- **Financial Results:** {res_str}\n"
        f"- **News Catalyst:** {news_str}"
    )

    return {
        "mode": "Without API (Local Rule Engine)",
        "summary": summary,
        "composite_score": composite_score,
        "label": label,
        "breakdown": breakdown
    }


def analyze_and_summarize_news(ticker: str, asset_class: str, headlines: list) -> dict:
    """
    Preserved original function for backward compatibility with existing tests.
    """
    return generate_360_intelligence(
        ticker=ticker,
        asset_class=asset_class,
        headlines=headlines,
        technicals=None,
        fundamentals=None,
        use_api=True
    )


def generate_360_intelligence(
    ticker: str,
    asset_class: str,
    headlines: list,
    technicals: Optional[Dict[str, Any]] = None,
    fundamentals: Optional[Dict[str, Any]] = None,
    use_api: bool = True
) -> dict:
    """
    Unified 360-degree synthesis across Technicals, Fundamentals, Quarterly Results,
    and News. Automatically switches between Groq AI (With API) and Local Rule Engine
    (Without API).
    """
    clean_headlines = [
        h.get("title", "") if isinstance(h, dict) else str(h)
        for h in (headlines or [])
    ]

    # Route to Zero-API Engine if user disabled API or key is missing
    if not use_api or not is_groq_configured():
        return _local_rule_based_synthesis(
            ticker=ticker,
            asset_class=asset_class,
            headlines=clean_headlines,
            technicals=technicals,
            fundamentals=fundamentals
        )

    try:
        api_key = _get_groq_key()
        client = Groq(api_key=api_key)

        formatted_headlines = (
            "\n".join([f"- {h}" for h in clean_headlines])
            if clean_headlines else "No recent news headlines available."
        )

        tech_context = (
            json.dumps({
                "signal": technicals.get("overall_signal"),
                "metrics": technicals.get("metrics"),
                "notes": technicals.get("signals")
            })
            if technicals and technicals.get("available")
            else "Technical metrics unavailable."
        )

        fund_context = "Non-equity asset (no corporate fundamentals or quarterly earnings)."
        if fundamentals and fundamentals.get("is_equity"):
            q_records = []
            q_df = fundamentals.get("quarterly_results")
            if q_df is not None and not q_df.empty:
                q_records = q_df.to_dict(orient="records")
            fund_context = json.dumps({
                "rating": fundamentals.get("rule_rating"),
                "metrics": fundamentals.get("metrics"),
                "quarterly_results": q_records
            })

        system_prompt = (
            "You are an enterprise-grade financial quant analyst and assistant system.\n"
            "Synthesize Technical Indicators, Fundamental Valuation, Quarterly Financial Results, "
            "and News Headlines into a unified executive investor briefing and sentiment matrix.\n"
            "You must return ONLY a valid, minified JSON object matching this schema exactly:\n"
            "{\n"
            '  "summary": "string (clear, 4-bullet executive summary covering Technicals, Fundamentals, Results, and News)",\n'
            '  "composite_score": float (between -1.00 and 1.00 representing total net asset momentum),\n'
            '  "label": string ("Strongly Bearish", "Bearish", "Neutral", "Bullish", "Strongly Bullish"),\n'
            '  "breakdown": [\n'
            "    {\n"
            '      "headline": string,\n'
            '      "score": float (between -1.00 and 1.00),\n'
            '      "impact_weight": float (0.0 to 1.0)\n'
            "    }\n"
            "  ]\n"
            "}\n"
            "Do not include markdown blocks like ```json or any trailing conversational text."
        )

        user_prompt = (
            f"Asset Ticker: {ticker}\n"
            f"Asset Class: {asset_class}\n"
            f"Technical Analysis: {tech_context}\n"
            f"Fundamentals & Quarterly Results: {fund_context}\n"
            f"Recent News Headlines:\n{formatted_headlines}"
        )

        completion = client.chat.completions.create(
            model="qwen/qwen3.8-27b",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.1,
            response_format={"type": "json_object"}
        )

        if completion.choices and len(completion.choices) > 0:
            raw_output = completion.choices[0].message.content.strip()
            parsed = json.loads(raw_output)
            parsed["mode"] = "With API (Groq AI)"
            return parsed

        raise ValueError("Empty choice matrix returned from Groq model.")

    except Exception as e:
        logger.error(f"Groq API anomaly detected, falling back to Local Rule Engine: {str(e)}")
        fallback = _local_rule_based_synthesis(
            ticker=ticker,
            asset_class=asset_class,
            headlines=clean_headlines,
            technicals=technicals,
            fundamentals=fundamentals
        )
        fallback["mode"] = "Fallback (Local Rule Engine)"
        return fallback
