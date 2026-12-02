import os
import re
import socket
import ssl
import smtplib
import requests
from weasyprint import HTML
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

# Cache resolved IPv4 at module import time (BEFORE WeasyPrint alters container DNS)
_CACHED_SMTP_IP = None
try:
    _CACHED_SMTP_IP = socket.gethostbyname("://gmail.com")
except Exception:
    _CACHED_SMTP_IP = None


def _format_summary_html(text: str) -> str:
    """Converts basic Markdown **bold** and newlines into clean HTML for WeasyPrint."""
    if not text:
        return ""
    formatted = re.sub(r"\*\*(.*?)\*\*", r"<strong>\1</strong>", str(text))
    return formatted.replace("\n", "<br>")


def generate_dashboard_pdf(
    ticker,
    company,
    current_p,
    predicted_p,
    bound_low,
    bound_high,
    sentiment_lbl,
    sentiment_scr,
    summary_text,
    headlines,
    scores_map=None,
    chart_base64=None,
    tech_data=None,
    fund_data=None,
    output_path="world_x_market_snapshot.pdf"
):
    """
    Compiles live price points, technical indicators, fundamental ratios, quarterly results,
    forecast chart graphics, and news sentiment arrays into a print-ready A4 PDF
    using clean CSS badges (zero missing emoji boxes).
    """
    ui_color = "#10b981" if sentiment_scr >= 0.25 else "#ef4444" if sentiment_scr <= -0.25 else "#f59e0b"
    scores_map = scores_map or {}
    clean_summary_html = _format_summary_html(summary_text)

    # --- 1. Technical Analysis Section HTML ---
    tech_html = ""
    if tech_data and tech_data.get("available"):
        t_metrics = tech_data.get("metrics", {})
        t_sig = tech_data.get("overall_signal", "Neutral")
        t_notes = "".join([f"<li>{s}</li>" for s in tech_data.get("signals", [])])
        tech_html = f"""
        <div class="section-title"><span class="sec-tag">TECH</span> Technical Analysis Snapshot ({t_sig})</div>
        <table class="data-table">
            <thead>
                <tr>
                    <th>RSI (14)</th>
                    <th>MACD / Signal</th>
                    <th>SMA 50</th>
                    <th>SMA 200</th>
                    <th>Annualized Volatility</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <td><strong>{t_metrics.get('RSI (14)', 'N/A')}</strong></td>
                    <td>{t_metrics.get('MACD', 'N/A')} / {t_metrics.get('MACD Signal', 'N/A')}</td>
                    <td>{t_metrics.get('SMA 50', 'N/A')}</td>
                    <td>{t_metrics.get('SMA 200', 'N/A')}</td>
                    <td>{t_metrics.get('Annualized Volatility', 'N/A')}</td>
                </tr>
            </tbody>
        </table>
        <ul style="margin: 8px 0 18px 18px; color: #334155; font-size: 9.5pt; line-height: 1.5;">{t_notes}</ul>
        """

    # --- 2. Fundamentals & Quarterly Results Section HTML ---
    fund_html = ""
    if fund_data:
        if not fund_data.get("is_equity"):
            fund_html = f"""
            <div class="section-title"><span class="sec-tag">FUND</span> Fundamentals &amp; Financial Results</div>
            <div class="summary-box">{fund_data.get('reason', 'Applicable to Equities only.')}</div>
            """
        elif fund_data.get("metrics"):
            fm = fund_data["metrics"]
            f_rating = fund_data.get("rule_rating", "N/A")
            fund_html = f"""
            <div class="section-title"><span class="sec-tag">FUND</span> Fundamental Valuation Profile ({f_rating})</div>
            <table class="data-table">
                <thead>
                    <tr>
                        <th>Market Cap</th>
                        <th>Trailing P/E</th>
                        <th>Forward P/E</th>
                        <th>Price-to-Book</th>
                        <th>ROE (%)</th>
                        <th>Profit Margin</th>
                        <th>Debt-to-Equity</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td><strong>{fm.get('Market Cap', 'N/A')}</strong></td>
                        <td>{fm.get('Trailing P/E', 'N/A')}</td>
                        <td>{fm.get('Forward P/E', 'N/A')}</td>
                        <td>{fm.get('Price-to-Book (P/B)', 'N/A')}</td>
                        <td>{fm.get('ROE (%)', 'N/A')}</td>
                        <td>{fm.get('Profit Margin (%)', 'N/A')}</td>
                        <td>{fm.get('Debt-to-Equity', 'N/A')}</td>
                    </tr>
                </tbody>
            </table>
            """
            q_df = fund_data.get("quarterly_results")
            if q_df is not None and not q_df.empty:
                q_rows = ""
                for _, r in q_df.iterrows():
                    q_rows += f"""
                    <tr>
                        <td>{r.get('Quarter', 'N/A')}</td>
                        <td><strong>{r.get('Total Revenue', 'N/A')}</strong></td>
                        <td>{r.get('Revenue QoQ', 'N/A')}</td>
                        <td>{r.get('Operating Income', 'N/A')}</td>
                        <td>{r.get('Net Income', 'N/A')}</td>
                    </tr>
                    """
                fund_html += f"""
                <div class="section-title"><span class="sec-tag">FIN</span> Quarterly Financial Results</div>
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>Quarter</th>
                            <th>Total Revenue</th>
                            <th>Revenue QoQ</th>
                            <th>Operating Income</th>
                            <th>Net Income</th>
                        </tr>
                    </thead>
                    <tbody>{q_rows}</tbody>
                </table>
                """
    # --- 3. News Rows HTML ---
    news_rows_html = ""
    if headlines:
        for h in headlines:
            h_title = h.get("title", "") if isinstance(h, dict) else str(h)
            h_date = h.get("date", "Recent") if isinstance(h, dict) else "Recent"
            h_clean = h_title.lower().strip()
            individual_score = scores_map.get(
                h_clean,
                next((val for key, val in scores_map.items() if key in h_clean or h_clean in key), 0.0)
            )
            badge_color = "#10b981" if individual_score >= 0.20 else "#ef4444" if individual_score <= -0.20 else "#f59e0b"

            news_rows_html += f"""
            <tr style="break-inside: avoid;">
                <td style="padding: 10px; border-bottom: 1px solid #e2e8f0; font-size: 8.5pt; color: #64748b; white-space: nowrap; width: 20%;">{h_date}</td>
                <td style="padding: 10px; border-bottom: 1px solid #e2e8f0; font-size: 9pt; width: 16%; font-weight: bold; color: {badge_color}; white-space: nowrap;">
                    <span class="dot" style="background-color: {badge_color};"></span> [{individual_score:+.2f}]
                </td>
                <td style="padding: 10px; border-bottom: 1px solid #e2e8f0;">
                    <div style="font-weight: 600; color: #1e293b; line-height: 1.4;">{h_title}</div>
                </td>
            </tr>
            """
    else:
        news_rows_html = '<tr><td colspan="3" style="padding: 15px; text-align: center; color: #64748b;">No recent news found for this target asset ticker.</td></tr>'

    chart_html = ""
    if chart_base64:
        chart_html = f"""
        <div class="section-title"><span class="sec-tag">CHART</span> Technical Projection Matrix Graph</div>
        <div style="text-align: center; margin-bottom: 20px; background-color: #f8fafc; padding: 10px; border-radius: 8px; border: 1px solid #e2e8f0; break-inside: avoid;">
            <img src="data:image/png;base64,{chart_base64}" style="width: 100%; max-height: 280px; border-radius: 4px;" />
        </div>
        """

    html_content = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <style>
            @page {{ size: A4 portrait; margin: 15mm; @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font-family: 'Segoe UI', Arial, sans-serif; font-size: 8pt; color: #64748b; }} }}
            body {{ font-family: 'Segoe UI', Arial, sans-serif; background-color: #ffffff; color: #1e293b; margin: 0; padding: 0; font-size: 10pt; }}
            header {{ border-bottom: 2px solid #3b82f6; padding-bottom: 15px; margin-bottom: 20px; }}
            .header-title {{ font-size: 22pt; font-weight: 800; color: #1e293b; margin: 0; }}
            .header-subtitle {{ font-size: 11pt; color: #64748b; margin: 5px 0 0 0; }}
            .market-grid {{ display: table; width: 100%; margin-bottom: 25px; border-collapse: separate; border-spacing: 8px; break-inside: avoid; }}
            .market-row {{ display: table-row; }}
            .market-card {{ display: table-cell; background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 15px; width: 33%; text-align: center; }}
            .card-name {{ font-size: 9pt; color: #64748b; text-transform: uppercase; font-weight: 600; margin-bottom: 4px; }}
            .card-price {{ font-size: 14pt; font-weight: 700; color: #0f172a; margin-bottom: 4px; }}
            .section-title {{ font-size: 13pt; font-weight: 700; color: #0f172a; border-left: 4px solid #3b82f6; padding-left: 8px; margin: 22px 0 10px 0; break-after: avoid; }}
            .sec-tag {{ display: inline-block; background-color: #dbeafe; color: #1d4ed8; font-size: 7.5pt; font-weight: 800; padding: 2px 6px; border-radius: 4px; vertical-align: middle; margin-right: 6px; letter-spacing: 0.4px; }}
            .dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 4px; vertical-align: middle; }}
            .sentiment-box {{ background-color: #f8fafc; padding: 16px; border-radius: 8px; border-left: 6px solid {ui_color}; border: 1px solid #e2e8f0; margin-bottom: 18px; break-inside: avoid; }}
            .summary-box {{ background-color: #f8fafc; border: 1px solid #e2e8f0; padding: 14px; border-radius: 8px; line-height: 1.5; color: #334155; margin-bottom: 18px; }}
            .data-table {{ width: 100%; border-collapse: collapse; margin-bottom: 14px; font-size: 8.8pt; break-inside: avoid; }}
            .data-table th {{ background-color: #f1f5f9; color: #475569; text-align: left; padding: 8px; border-bottom: 2px solid #cbd5e1; }}
            .data-table td {{ padding: 8px; border-bottom: 1px solid #e2e8f0; color: #0f172a; }}
            .news-table {{ width: 100%; border-collapse: collapse; margin-top: 10px; }}
            .news-table th {{ background-color: #f8fafc; color: #64748b; text-align: left; padding: 10px; font-size: 8.5pt; border-bottom: 2px solid #e2e8f0; }}
        </style>
    </head>
    <body>
        <header>
            <h1 class="header-title">WORLD-X: Asset Performance Analytics</h1>
            <p class="header-subtitle">Stocks | Crypto | Forex (INR) | Metals | Crude Oil — One Platform for Global Markets</p>
            <p class="header-subtitle">Automated Quantitative Intelligence &amp; Valuation Briefing</p>
            <p class="market-disclaimer" style="font-style: italic; font-size: 0.85rem; color: #cc0000; margin-top: 5px;">
                <strong>Risk Warning:</strong> Financial market investments are subject to market risks. Past performance is not indicative of future results. Trade responsibly.
            </p>
        </header>
        <div class="section-title"><span class="sec-tag">ASSET</span> Active Market Target: {ticker} ({company})</div>
        <div class="market-grid">
            <div class="market-row">
                <div class="market-card"><div class="card-name">Last Close Price</div><div class="card-price">{current_p}</div></div>
                <div class="market-card"><div class="card-name">AI Target Forecast</div><div class="card-price" style="color: #3b82f6;">{predicted_p}</div></div>
                <div class="market-card"><div class="card-name">Confidence Range Bounds</div><div class="card-price" style="font-size: 10pt; padding-top: 4px; color: #0f172a;">{bound_low} — {bound_high}</div></div>
            </div>
        </div>
        <div class="section-title"><span class="sec-tag">AI</span> Sentiment &amp; Intelligence Engine</div>
        <div class="sentiment-box">
            <div class="card-name">Sentiment Distribution Label</div>
            <div style="font-size: 16pt; font-weight: 700; color: #0f172a; margin: 4px 0;">{sentiment_lbl}</div>
            <div style="font-size: 10.5pt; color: {ui_color}; font-weight: 600;">Composite Score: {sentiment_scr:+.2f}</div>
        </div>
        <div class="section-title"><span class="sec-tag">BRIEF</span> 360° Executive Summary Insights</div>
        <div class="summary-box">{clean_summary_html}</div>
        {chart_html}
        {tech_html}
        {fund_html}
        <div class="section-title"><span class="sec-tag">NEWS</span> Live Google RSS News Ingest Feed &amp; Sentiment Breakdown</div>
        <table class="news-table">
            <thead>
                <tr>
                    <th>Date</th>
                    <th>Rating</th>
                    <th>Scraped Market Article Title</th>
                </tr>
            </thead>
            <tbody>{news_rows_html}</tbody>
        </table>
    </body>
    </html>
    """
    HTML(string=html_content).write_pdf(output_path)
    return output_path


def _resolve_smtp_ipv4(hostname: str = "://gmail.com") -> str:
    global _CACHED_SMTP_IP
    if _CACHED_SMTP_IP:
        return _CACHED_SMTP_IP

    try:
        ip = socket.gethostbyname(hostname)
        if ip:
            _CACHED_SMTP_IP = ip
            return ip
    except Exception:
        pass

    doh_endpoints = [
        ("https://1.1.1", {"Host": "cloudflare-dns.com", "Accept": "application/dns-json"}),
        ("https://8.8.8", {"Host": "dns.google", "Accept": "application/dns-json"}),
    ]
    for url, headers in doh_endpoints:
        try:
            resp = requests.get(
                url,
                params={"name": hostname, "type": "A"},
                headers=headers,
                timeout=8,
                verify=False,
            )
            if resp.status_code == 200 and resp.text.strip():
                for ans in resp.json().get("Answer", []):
                    if ans.get("type") == 1 and ans.get("data"):
                        _CACHED_SMTP_IP = ans["data"]
                        return _CACHED_SMTP_IP
        except Exception:
            continue

    raise ConnectionError(f"Unable to resolve IPv4 address for {hostname}")


def send_bulk_report_emails(email_sender, app_password, recipient_input, subject, body, attachment_path=None):
    """
    Self-contained email sender using startup IPv4 cache / DNS-over-HTTPS + SMTP_SSL (port 465),
    displaying email_sender in both 'From' and 'To' while delivering to all recipients.
    """
    recipient_list = [email.strip() for email in recipient_input.split(",") if email.strip()]
    if not recipient_list:
        raise ValueError("Please provide at least one valid recipient address destination.")

    msg = MIMEMultipart()
    msg["From"] = email_sender
    msg["To"] = email_sender
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    if attachment_path and os.path.exists(attachment_path):
        with open(attachment_path, "rb") as f:
            part = MIMEApplication(f.read(), Name=os.path.basename(attachment_path))
            part["Content-Disposition"] = f'attachment; filename="{os.path.basename(attachment_path)}"'
            msg.attach(part)

    smtp_host = "smtp.gmail.com"
    smtp_ip = _resolve_smtp_ipv4(smtp_host)

    context = ssl.create_default_context()
    raw_sock = socket.create_connection((smtp_ip, 465), timeout=20)
    ssl_sock = context.wrap_socket(raw_sock, server_hostname=smtp_host)

    server = smtplib.SMTP_SSL(timeout=20)
    server.sock = ssl_sock
    server.file = ssl_sock.makefile("rb")
    code, resp = server.getreply()
    if code != 220:
        ssl_sock.close()
        raise smtplib.SMTPConnectError(code, resp)

    try:
        server.ehlo()
        server.login(email_sender, app_password)
        server.sendmail(email_sender, recipient_list, msg.as_string())
    finally:
        try:
            server.quit()
        except Exception:
            pass

    return len(recipient_list)
