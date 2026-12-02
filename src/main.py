import os
import sys

# Force Python execution framework to see paths relative to runtime root
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.abspath(os.path.join(current_dir, ".."))
for path in [parent_dir, current_dir]:
    if path not in sys.path:
        sys.path.insert(0, path)

import streamlit as st
import yfinance as yf
import plotly.graph_objects as go

from src.utils.yahoo_search import yahoo_autocomplete_search, extract_ticker
from src.utils.exchange_detection import detect_exchange
from src.utils.market_trends import get_recent_trend, analyze_technical_indicators
from src.utils.fundamentals import get_fundamentals_and_results
from src.utils.news_scraper import get_news_headlines
from src.services.forecasting_engine import make_forecast
from src.services.llm_orchestrator import generate_360_intelligence, is_groq_configured
from src.utils.report_utils import generate_dashboard_pdf, send_bulk_report_emails

st.set_page_config(page_title="📈 Stock Predictor", layout="wide")


def _match_headline_score(title: str, scores_map: dict) -> float:
    """Matches headline text against LLM breakdown keys using exact, substring, and word-overlap checks."""
    clean = title.lower().strip()
    if clean in scores_map:
        return scores_map[clean]
    clean_words = set(clean.split())
    best_score, best_overlap = 0.0, 0.0
    for key, val in scores_map.items():
        if key in clean or clean in key:
            return val
        key_words = set(key.split())
        if clean_words and key_words:
            overlap = len(clean_words & key_words) / max(len(clean_words), len(key_words))
            if overlap > 0.45 and overlap > best_overlap:
                best_overlap, best_score = overlap, val
    return best_score


st.markdown(
    """
    <h1 style='text-align: center;'><strong>WORLD-X</strong>: Asset Performance Analytics</h1>
    <h3 style='text-align: center; font-weight: normal; color: #666666;'>Automated Quantitative Intelligence & Valuation Briefing</h3>
    <p style='text-align: center; font-style: italic; font-size: 0.85rem; color: #cc0000; margin-top: 15px;'>
        ⚠️ <strong>Risk Warning:</strong> Investments in financial markets are subject to market risks. Past performance is not indicative of future results.
    </p>
    """,
    unsafe_allow_html=True
)

st.sidebar.title("🔍 Inputs")
search_input = st.sidebar.text_input("Enter ticker or company name", value="AAPL")

matches = yahoo_autocomplete_search(search_input) if search_input else []
valid_ticker = False
selected_ticker = ""

if matches:
    selected_match = st.sidebar.selectbox("Select a match", matches)
    selected_ticker = extract_ticker(selected_match)
    valid_ticker = True
else:
    selected_ticker = search_input.strip().upper()
    try:
        hist_check = yf.Ticker(selected_ticker).history(period="1d")
        if not hist_check.empty:
            st.sidebar.caption("⚠️ No autocomplete match, using typed input as ticker.")
            valid_ticker = True
        else:
            st.sidebar.warning("❌ No matches found. Ticker may be invalid.")
    except Exception:
        st.sidebar.warning("❌ Invalid input or network error.")

timeframe = st.sidebar.selectbox(
    "Forecast Timeframe",
    ['1 day', '1 week', '1 month', '3 months', '6 months', '1 year', '2 year']
)

# --- HYBRID ENGINE MODE SELECTOR (WITH OR WITHOUT API) ---
has_groq = is_groq_configured()
analysis_mode = st.sidebar.radio(
    "Intelligence Engine Mode",
    options=[
        "Auto (With API if available)",
        "Without API (100% Local Rule Engine)"
    ],
    index=0 if has_groq else 1
)
use_api_flag = analysis_mode.startswith("Auto") and has_groq

if use_api_flag:
    st.sidebar.success("🟢 API Mode Active (Groq AI + Local Quant)")
else:
    st.sidebar.info("🔵 Zero-API Mode Active (100% Local Quant & Rule Engine)")

show_news = st.sidebar.checkbox("Show News Feed Layout", value=True)
predict_button = st.sidebar.button("🔮 Predict Price")

# --- INTEGRATED SIDEBAR DISPATCH FORM ---
st.sidebar.markdown("---")
st.sidebar.subheader("✉️ Automated PDF Dispatch")
email_receiver_input = st.sidebar.text_input('Recipient Email(s) (separate with commas)')
mail_subject = st.sidebar.text_input('Mail Subject', value="WORLD-X Market Analytics Report")
mail_body = st.sidebar.text_area('Mail Body', value="Please review the attached market technical projections and sentiment analysis documentation.")

if "last_report_data" not in st.session_state:
    st.session_state.last_report_data = None
if predict_button and valid_ticker:
    try:
        stock = yf.Ticker(selected_ticker)
        info_cache = stock.info or {}
        company = info_cache.get("shortName", selected_ticker)
        asset_class = info_cache.get("quoteType", "Multi-Asset")
        exchange = detect_exchange(selected_ticker)

        with st.spinner("Running Prophet Quantitative Forecast & Multi-Pillar Analysis..."):
            forecast, df, currency, predicted, lower, upper = make_forecast(
                ticker=selected_ticker, timeframe=timeframe, sentiment_score=0.0
            )
            tech_data = analyze_technical_indicators(df)
            fund_data = get_fundamentals_and_results(selected_ticker, currency=currency)
            headlines = get_news_headlines(selected_ticker) if show_news else []

            market_payload = generate_360_intelligence(
                ticker=selected_ticker, asset_class=asset_class, headlines=headlines,
                technicals=tech_data, fundamentals=fund_data, use_api=use_api_flag
            )

            sentiment_score = market_payload.get("composite_score", 0.0)
            label = market_payload.get("label", "Neutral")
            summary_text = market_payload.get("summary", "No analytical content found.")
            engine_used = market_payload.get("mode", "Local Rule Engine")

            if sentiment_score != 0.0:
                forecast, df, currency, predicted, lower, upper = make_forecast(
                    ticker=selected_ticker, timeframe=timeframe, sentiment_score=sentiment_score
                )

        current_price = df['y'].iloc[-1]
        previous_price = df['y'].iloc[-2] if len(df) > 1 else current_price
        delta = current_price - previous_price
        pct = (delta / previous_price) * 100 if previous_price != 0 else 0

        raw_scores_map = {
            item.get("headline", "").lower().strip(): item.get("score", 0.0)
            for item in market_payload.get("breakdown", [])
        }
        resolved_scores_map = {}
        for h in headlines:
            h_title = h.get("title", "") if isinstance(h, dict) else str(h)
            resolved_scores_map[h_title.lower().strip()] = _match_headline_score(h_title, raw_scores_map)

        st.session_state.last_report_data = {
            "ticker": selected_ticker, "company": company, "current_p": f"{currency}{current_price:,.2f}",
            "predicted_p": f"{currency}{predicted:,.2f}", "bound_low": f"{currency}{lower:,.2f}",
            "bound_high": f"{currency}{upper:,.2f}", "sentiment_lbl": label,
            "sentiment_scr": sentiment_score, "summary_text": summary_text,
            "headlines": headlines, "scores_map": resolved_scores_map, "df": df, "forecast": forecast,
            "tech_data": tech_data, "fund_data": fund_data
        }

        st.subheader(f"{selected_ticker} ({company})")
        st.caption(f"Exchange: `{exchange}` | Asset Type: `{asset_class}` | Active Engine: **{engine_used}**")

        m_col1, m_col2, m_col3 = st.columns(3)
        m_col1.metric("Current Price", f"{currency}{current_price:,.2f}", f"{delta:+.2f} ({pct:+.2f}%)")
        m_col2.metric("Predicted Target", f"{currency}{predicted:,.2f}", f"{((predicted - current_price)/current_price)*100:+.2f}%")
        m_col3.metric("Technical Rating", tech_data.get("overall_signal", "Neutral"), f"RSI: {tech_data.get('metrics', {}).get('RSI (14)', 'N/A')}")
        st.caption(f"Confidence Bound Range (Sentiment-Adjusted): {currency}{lower:,.2f} — {currency}{upper:,.2f}")

        if (trend := get_recent_trend(df)):
            st.info(f"Recent **past trend**: {trend} {'📈' if trend == 'positive momentum' else '📉'}")

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=df['ds'], y=df['y'], name="Historical Close", line=dict(color="#1f77b4", width=2.5)))
        fig.add_trace(go.Scatter(x=forecast['ds'], y=forecast['yhat'], name="AI Target Forecast", line=dict(color="#ff7f0e", width=2.5, dash="dash")))
        fig.add_trace(go.Scatter(x=forecast['ds'], y=[float(x) for x in forecast['yhat_upper']], line=dict(width=0), showlegend=False))
        lower_list = [float(x) for x in forecast['yhat_lower']]
        upper_list = [float(x) for x in forecast['yhat_upper']]
        fig.add_trace(go.Scatter(
            x=forecast['ds'], y=lower_list, fill='tonexty', fillcolor='rgba(255, 127, 14, 0.12)',
            line=dict(width=0), name="Confidence Range", customdata=list(zip(lower_list, upper_list))
        ))
        fig.update_layout(
            title=dict(text=f"Interactive Technical Projection Matrix: {selected_ticker}", font=dict(size=16, color="#FFF")),
            xaxis_title="Timeline", yaxis_title=f"Asset Valuation Value ({currency})",
            hovermode="x unified", plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=10, r=10, t=45, b=10), legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )
        st.plotly_chart(fig, use_container_width=True)
        st.markdown("---")
        tab_tech, tab_fund, tab_res, tab_news = st.tabs([
            "📈 Technical Analysis", "🏛 Fundamentals", "📑 Financial Results", "📰 News & 360° Summary"
        ])

        with tab_tech:
            if tech_data.get("available"):
                st.subheader(f"Technical Signal: {tech_data['overall_signal']}")
                t_metrics = tech_data["metrics"]
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("RSI (14-Day)", t_metrics.get("RSI (14)", "N/A"))
                c2.metric("MACD", t_metrics.get("MACD", "N/A"), f"Sig: {t_metrics.get('MACD Signal', 'N/A')}")
                c3.metric("SMA 50", f"{currency}{t_metrics.get('SMA 50', 'N/A')}")
                c4.metric("SMA 200", f"{currency}{t_metrics.get('SMA 200', 'N/A')}")

                st.markdown("**Key Technical Signals Detected:**")
                for sig in tech_data.get("signals", []):
                    st.markdown(f"- {sig}")

                if (chart_df := tech_data.get("chart_df")) is not None and not chart_df.empty:
                    fig_tech = go.Figure()
                    for name, col, color, width, dash in [
                        ("Close", "y", "#1f77b4", 2, "solid"), ("SMA 20", "SMA_20", "#2ca02c", 1.2, "solid"),
                        ("SMA 50", "SMA_50", "#ff7f0e", 1.5, "solid"), ("BB Upper", "BB_Upper", "rgba(200,200,200,0.4)", 1, "dot"),
                        ("BB Lower", "BB_Lower", "rgba(200,200,200,0.4)", 1, "dot")
                    ]:
                        fig_tech.add_trace(go.Scatter(x=chart_df["ds"], y=chart_df[col], name=name, line=dict(color=color, width=width, dash=dash)))
                    fig_tech.update_layout(title="6-Month Moving Averages & Bollinger Bands", hovermode="x unified", plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", margin=dict(l=10, r=10, t=40, b=10))
                    st.plotly_chart(fig_tech, use_container_width=True)
            else:
                st.warning(tech_data.get("reason", "Technical indicators unavailable."))

        with tab_fund:
            if not fund_data.get("is_equity"):
                st.info(fund_data.get("reason"))
            elif (f_metrics := fund_data.get("metrics")):
                st.subheader(f"Fundamental Rating: {fund_data.get('rule_rating', 'N/A')}")
                fc1, fc2, fc3 = st.columns(3)
                for col, keys in [
                    (fc1, ["Market Cap", "Trailing P/E", "Forward P/E"]),
                    (fc2, ["Price-to-Book (P/B)", "ROE (%)", "Profit Margin (%)"]),
                    (fc3, ["Debt-to-Equity", "Trailing EPS", "Dividend Yield"])
                ]:
                    for k in keys:
                        col.metric(k, f_metrics.get(k, "N/A"))
                if (notes := fund_data.get("rule_notes")):
                    st.markdown("**Valuation & Health Highlights:**")
                    for note in notes:
                        st.markdown(f"- {note}")
            else:
                st.warning(fund_data.get("reason", "Fundamental metrics unavailable."))

        with tab_res:
            if not fund_data.get("is_equity"):
                st.info(fund_data.get("reason"))
            elif (q_df := fund_data.get("quarterly_results")) is not None and not q_df.empty:
                st.subheader("Quarterly Income Statement & QoQ Growth")
                st.dataframe(q_df, use_container_width=True, hide_index=True)
            else:
                st.warning("No recent quarterly financial statements available for this ticker.")

        with tab_news:
            st.markdown(f"### 📝 360° Executive Briefing *({engine_used})*")
            st.write(summary_text)

            if show_news and headlines:
                st.markdown("---")
                col1, col2 = st.columns([2, 1])
                ui_color = "#2E7D32" if sentiment_score >= 0.25 else "#C62828" if sentiment_score <= -0.25 else "#EF6C00"
                with col2:
                    st.markdown(
                        f"""<div style="background-color:#1E1E1E; padding:18px; border-radius:8px; border-left: 6px solid {ui_color}; margin-top: 10px;">
                            <span style="color:#888; font-size:11px; font-weight:bold; letter-spacing:0.5px; text-transform: uppercase;">Sentiment Engine</span>
                            <h3 style="margin:5px 0; color:#FFF; font-size:20px;">{label}</h3>
                            <h4 style="margin:0; color:{ui_color}; font-size:18px;">Score: {sentiment_score:+.2f}</h4></div>""",
                        unsafe_allow_html=True
                    )
                with col1:
                    st.subheader("Recent Headlines & Score Breakdown")
                    for h in headlines:
                        h_title = h.get("title", "") if isinstance(h, dict) else str(h)
                        h_date = f" *({h.get('date', 'N/A')})*" if isinstance(h, dict) else ""
                        ind_score = resolved_scores_map.get(h_title.lower().strip(), 0.0)
                        badge = "🟢" if ind_score >= 0.20 else "🔴" if ind_score <= -0.20 else "🟡"
                        st.markdown(f"{badge} **[{ind_score:+.2f}]**{h_date} {h_title}")
            elif show_news and not headlines:
                st.warning("No recent news headlines found for this ticker.")

    except Exception as e:
        st.error(f"❌ Execution error: {e}")
if st.session_state.last_report_data:
    pdf_filename = "world_x_market_snapshot.pdf"
    data = st.session_state.last_report_data

    def _build_pdf_file(target_path: str):
        import matplotlib.pyplot as plt
        import matplotlib.dates as mdates
        import io
        import base64

        df_cached, forecast_cached = data["df"], data["forecast"]
        plt.rcdefaults()
        fig_pdf, ax = plt.subplots(figsize=(8, 3.5), dpi=200)
        fig_pdf.patch.set_facecolor('#ffffff')
        ax.set_facecolor('#f8fafc')
        ax.plot(df_cached['ds'], df_cached['y'], color='#1f77b4', linewidth=2)
        ax.plot(forecast_cached['ds'], forecast_cached['yhat'], color='#ff7f0e', linestyle='--', linewidth=2)
        ax.fill_between(forecast_cached['ds'], forecast_cached['yhat_lower'], forecast_cached['yhat_upper'], color='#ff7f0e', alpha=0.15)
        ax.axvline(x=df_cached['ds'].iloc[-1], color='#33415566', linestyle=':', linewidth=1.5)
        ax.set_title(f"Technical Projection Matrix: {data['ticker']}", fontsize=11, color='#0f172a', pad=10, weight='bold')
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%b %Y'))
        ax.tick_params(colors='#64748b', labelsize=8)
        ax.grid(True, color='#e2e8f0', linestyle=':', alpha=0.7)
        for spine in ax.spines.values():
            spine.set_color('#cbd5e1')
        plt.tight_layout()

        buf = io.BytesIO()
        plt.savefig(buf, format='png', facecolor=fig_pdf.get_facecolor(), edgecolor='none', bbox_inches='tight')
        buf.seek(0)
        chart_base64_str = base64.b64encode(buf.read()).decode('utf-8')
        plt.close(fig_pdf)

        generate_dashboard_pdf(
            ticker=data["ticker"], company=data["company"], current_p=data["current_p"],
            predicted_p=data["predicted_p"], bound_low=data["bound_low"], bound_high=data["bound_high"],
            sentiment_lbl=data["sentiment_lbl"], sentiment_scr=data["sentiment_scr"],
            summary_text=data["summary_text"], headlines=data["headlines"],
            scores_map=data.get("scores_map", {}), chart_base64=chart_base64_str,
            tech_data=data.get("tech_data"), fund_data=data.get("fund_data"),
            output_path=target_path
        )

    try:
        if st.sidebar.button("📬 Send Email Report", use_container_width=True):
            if not email_receiver_input:
                st.sidebar.error("Please enter at least one recipient email address.")
            else:
                try:
                    email_sender, app_password = st.secrets["gmail"]["username"], st.secrets["gmail"]["app_password"]
                except KeyError:
                    st.sidebar.error("Missing credentials! Verify configuration inside `.streamlit/secrets.toml`.")
                    st.stop()

                _build_pdf_file(pdf_filename)
                try:
                    total_sent = send_bulk_report_emails(
                        email_sender=email_sender, app_password=app_password,
                        recipient_input=email_receiver_input, subject=mail_subject,
                        body=mail_body, attachment_path=pdf_filename
                    )
                    st.sidebar.success(f"Email(s) sent successfully to {total_sent} recipient(s)! 🚀")
                except Exception as mail_err:
                    st.sidebar.error(f"Error sending email: {mail_err}")
                if os.path.exists(pdf_filename):
                    os.remove(pdf_filename)

        _build_pdf_file(pdf_filename)
        with open(pdf_filename, "rb") as f:
            pdf_bytes = f.read()

        st.sidebar.markdown("---")
        st.sidebar.subheader("📥 Export Options")
        st.sidebar.download_button(
            label="💾 Download Dashboard PDF", data=pdf_bytes, file_name=f"WORLDX_{data['ticker']}_Report.pdf",
            mime="application/pdf", use_container_width=True
        )
        if os.path.exists(pdf_filename):
            os.remove(pdf_filename)

    except Exception as pdf_err:
        st.sidebar.error(f"Error compiling layout preview download asset: {pdf_err}")

st.sidebar.markdown("**Examples for Input:** AAPL, RELIANCE.NS, BTC-USD, EURUSD=X, GC=F, CL=F")
