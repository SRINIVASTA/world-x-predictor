import tempfile
import requests

_GLOBAL_LOGO_URL = "https://githubusercontent.com"
_GLOBAL_QR_URL = "https://githubusercontent.com"


def _fetch_remote_asset(url: str, cache_name: str) -> Path | None:
    cache_path = Path(tempfile.gettempdir()) / cache_name
    if cache_path.exists() and cache_path.stat().st_size > 100:
        return cache_path
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10,
        )
        if resp.status_code == 200 and len(resp.content) > 100:
            cache_path.write_bytes(resp.content)
            return cache_path
    except Exception:
        pass
    return None


def _find_logo_path() -> Path | None:
    for candidate in [
        ROOT_DIR / "assets" / "logo.png",
        ROOT_DIR / "assets" / "logo.jpg",
        ROOT_DIR / "logo.png",
        ROOT_DIR / "logo.jpg",
    ]:
        if candidate.exists():
            return candidate
    return _fetch_remote_asset(_GLOBAL_LOGO_URL, "srinivasta_brand_logo_v2.png")


def _find_qr_path() -> Path | None:
    for candidate in [
        ROOT_DIR / "assets" / "qr.png",
        ROOT_DIR / "assets" / "qr.jpg",
        ROOT_DIR / "qr.png",
        ROOT_DIR / "qr.jpg",
    ]:
        if candidate.exists():
            return candidate
    return _fetch_remote_asset(_GLOBAL_QR_URL, "srinivasta_brand_qr_v2.png")

import io
import re
import base64
import tomllib
from datetime import datetime, timezone, timedelta
from pathlib import Path
import matplotlib
import pandas as pd
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import portrait, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    PageTemplate,
    Frame,
    NextPageTemplate,
    Table,
    TableStyle,
    Paragraph,
    Spacer,
    Image,
    KeepTogether,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
OUTPUT_PDF = ROOT_DIR / "world_x_market_snapshot.pdf"


def _load_brand_config() -> dict:
    try:
        import streamlit as st
        if "header" in st.secrets or "footer" in st.secrets:
            return {
                "header": dict(st.secrets.get("header", {})),
                "footer": dict(st.secrets.get("footer", {})),
            }
    except Exception:
        pass

    for candidate in [
        ROOT_DIR / ".streamlit" / "secrets.toml",
        ROOT_DIR / "secrets.toml",
        ROOT_DIR / "config.toml",
        ROOT_DIR / ".streamlit" / "config.toml",
    ]:
        if candidate.exists():
            with open(candidate, "rb") as f:
                return tomllib.load(f)
    return {}


_MPL_FONTS = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
pdfmetrics.registerFont(TTFont("DejaVuSans", str(_MPL_FONTS / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(_MPL_FONTS / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFontFamily(
    "DejaVuSans",
    normal="DejaVuSans",
    bold="DejaVuSans-Bold",
)


def _find_logo_path() -> Path | None:
    for candidate in [
        ROOT_DIR / "assets" / "logo.png",
        ROOT_DIR / "assets" / "logo.jpg",
        ROOT_DIR / "logo.png",
        ROOT_DIR / "logo.jpg",
    ]:
        if candidate.exists():
            return candidate
    return None


def _find_qr_path() -> Path | None:
    for candidate in [
        ROOT_DIR / "assets" / "qr.png",
        ROOT_DIR / "assets" / "qr.jpg",
        ROOT_DIR / "qr.png",
        ROOT_DIR / "qr.jpg",
    ]:
        if candidate.exists():
            return candidate
    return None


def _draw_footer(canvas, doc, cfg: dict):
    page_w, _ = A4
    margin = 36
    brand_navy = colors.HexColor("#0B1F3A")
    brand_slate = colors.HexColor("#475569")

    hdr = cfg.get("header", {})
    ftr = cfg.get("footer", {})

    email_str = hdr.get("username", "")
    phone_str = hdr.get("phone", "")
    footer_company = ftr.get("company_name", "")
    footer_founder = ftr.get("founder_name", "")
    footer_services = ftr.get("services", "")
    footer_location = ftr.get("location", "")

    footer_y = 38
    canvas.setStrokeColor(colors.HexColor("#cbd5e1"))
    canvas.setLineWidth(0.8)
    canvas.line(margin, footer_y + 12, page_w - margin, footer_y + 12)

    footer_title = " — ".join(filter(None, [footer_company, footer_founder]))
    if footer_title:
        canvas.setFillColor(brand_navy)
        canvas.setFont("Helvetica-Bold", 8.5)
        canvas.drawString(margin, footer_y, footer_title)

    canvas.setFillColor(brand_slate)
    canvas.setFont("Helvetica", 8)
    if footer_services:
        canvas.drawString(margin, footer_y - 11, footer_services)

    footer_contact_line = " | ".join(filter(None, [email_str, phone_str, footer_location]))
    if footer_contact_line:
        canvas.drawString(margin, footer_y - 21, footer_contact_line)

    canvas.drawRightString(page_w - margin, footer_y - 5, f"Page {doc.page}")

    canvas.setFillColor(brand_navy)
    canvas.rect(0, 0, page_w, 8, fill=1, stroke=0)
def _draw_first_page(canvas, doc):
    canvas.saveState()
    page_w, page_h = A4
    margin = 36
    brand_navy = colors.HexColor("#0B1F3A")
    brand_slate = colors.HexColor("#475569")

    cfg = _load_brand_config()
    hdr = cfg.get("header", {})

    company_name = hdr.get("company_name", "")
    tagline = hdr.get("tagline", "")
    founder_name = hdr.get("founder_name", "")
    founder_title = hdr.get("founder_title", "")
    address_str = hdr.get("address", "")
    email_str = hdr.get("username", "")
    phone_str = hdr.get("phone", "")
    qr_label = hdr.get("qr_label", "")

    top_y = page_h - 28
    logo_path = _find_logo_path()
    qr_path = _find_qr_path()

    logo_size = 48
    logo_y = top_y - 46
    text_x = margin
    if logo_path:
        with PILImage.open(logo_path) as im:
            im = im.convert("RGBA")
            alpha_mask = im.split()[3]
            gray_mask = im.convert("L").point(lambda p: 255 if p < 245 else 0)
            combined_mask = PILImage.eval(
                PILImage.composite(gray_mask, PILImage.new("L", im.size, 0), alpha_mask),
                lambda p: p,
            )
            bbox = combined_mask.getbbox() or im.getbbox()
            if bbox:
                im = im.crop(bbox)
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            buf.seek(0)
            canvas.drawImage(
                ImageReader(buf),
                margin,
                logo_y,
                width=logo_size,
                height=logo_size,
                preserveAspectRatio=True,
                mask="auto",
            )
        text_x = margin + logo_size + 10

    if company_name:
        canvas.setFillColor(brand_navy)
        canvas.setFont("Helvetica-Bold", 13.5)
        canvas.drawString(text_x, top_y - 10, company_name)

    if tagline:
        canvas.setFillColor(colors.HexColor("#1e293b"))
        canvas.setFont("Helvetica", 8.5)
        canvas.drawString(text_x, top_y - 21, tagline)

    if founder_name:
        canvas.setFillColor(brand_navy)
        canvas.setFont("Helvetica-Bold", 8.5)
        canvas.drawString(text_x, top_y - 33, founder_name)
        if founder_title:
            founder_w = canvas.stringWidth(founder_name, "Helvetica-Bold", 8.5)
            canvas.setFillColor(brand_slate)
            canvas.setFont("Helvetica", 8)
            canvas.drawString(text_x + founder_w + 4, top_y - 33, f"| {founder_title}")
    elif founder_title:
        canvas.setFillColor(brand_slate)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(text_x, top_y - 33, founder_title)

    if address_str:
        pin_cx = text_x + 3.5
        pin_cy = top_y - 40.2
        canvas.setFillColor(brand_navy)
        canvas.circle(pin_cx, pin_cy, 3.0, fill=1, stroke=0)
        pin_tip = canvas.beginPath()
        pin_tip.moveTo(pin_cx - 2.6, pin_cy - 1.0)
        pin_tip.lineTo(pin_cx + 2.6, pin_cy - 1.0)
        pin_tip.lineTo(pin_cx, pin_cy - 5.2)
        pin_tip.close()
        canvas.drawPath(pin_tip, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.circle(pin_cx, pin_cy, 1.1, fill=1, stroke=0)

        canvas.setFillColor(brand_slate)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(text_x + 10, top_y - 43.5, address_str)

    if qr_path:
        qr_size = 42
        qr_x = page_w - margin - qr_size - 6
        qr_y = top_y - 40
        canvas.drawImage(
            str(qr_path),
            qr_x,
            qr_y,
            width=qr_size,
            height=qr_size,
            preserveAspectRatio=True,
            mask="auto",
        )
        if qr_label:
            canvas.setFillColor(brand_navy)
            canvas.setFont("Helvetica", 6.2)
            canvas.drawCentredString(qr_x + (qr_size / 2), qr_y - 7, qr_label)
        contact_right_x = qr_x - 14
    else:
        contact_right_x = page_w - margin

    ist_now = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%d %b %Y, %I:%M %p IST")
    canvas.setFillColor(colors.HexColor("#1e293b"))
    canvas.setFont("Helvetica", 8)

    if email_str:
        canvas.drawRightString(contact_right_x, top_y - 11, email_str)
        email_w = canvas.stringWidth(email_str, "Helvetica", 8)
        env_x = contact_right_x - email_w - 13
        env_y = top_y - 11.5
        canvas.setFillColor(brand_navy)
        canvas.roundRect(env_x, env_y, 9.5, 6.5, 1, fill=1, stroke=0)
        canvas.setStrokeColor(colors.white)
        canvas.setLineWidth(0.8)
        p = canvas.beginPath()
        p.moveTo(env_x + 0.8, env_y + 5.8)
        p.lineTo(env_x + 4.75, env_y + 2.8)
        p.lineTo(env_x + 8.7, env_y + 5.8)
        canvas.drawPath(p, stroke=1, fill=0)

    if phone_str:
        canvas.setFillColor(colors.HexColor("#1e293b"))
        canvas.drawRightString(contact_right_x, top_y - 22, phone_str)
        phone_w = canvas.stringWidth(phone_str, "Helvetica", 8)
        ph_x = contact_right_x - phone_w - 12
        ph_y = top_y - 22.5
        canvas.setFillColor(brand_navy)
        canvas.circle(ph_x + 4.5, ph_y + 3.2, 4.3, fill=1, stroke=0)
        canvas.setStrokeColor(colors.white)
        canvas.setLineWidth(1.1)
        canvas.arc(ph_x + 2.3, ph_y + 1.0, ph_x + 6.7, ph_y + 5.4, 45, 180)

    canvas.setFillColor(colors.HexColor("#1e293b"))
    canvas.drawRightString(contact_right_x, top_y - 33, f"Generated: {ist_now}")

    canvas.setStrokeColor(brand_navy)
    canvas.setLineWidth(1.2)
    canvas.line(margin, top_y - 52, page_w - margin, top_y - 52)

    _draw_footer(canvas, doc, cfg)
    canvas.restoreState()


def _draw_later_pages(canvas, doc):
    canvas.saveState()
    page_w, page_h = A4
    margin = 36
    brand_navy = colors.HexColor("#0B1F3A")

    cfg = _load_brand_config()
    company_name = cfg.get("header", {}).get("company_name", "")

    if company_name:
        canvas.setFillColor(brand_navy)
        canvas.setFont("Helvetica-Bold", 8.5)
        canvas.drawString(margin, page_h - 32, company_name)

    canvas.setStrokeColor(colors.HexColor("#cbd5e1"))
    canvas.setLineWidth(0.8)
    canvas.line(margin, page_h - 38, page_w - margin, page_h - 38)

    _draw_footer(canvas, doc, cfg)
    canvas.restoreState()
def _esc(val) -> str:
    return str(val).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _format_summary_rl(text: str) -> str:
    if not text:
        return "No analytical summary available."
    escaped = _esc(text)
    formatted = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", escaped)
    return formatted.replace("\n", "<br/>")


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
    output_path=str(OUTPUT_PDF),
):
    scores_map = scores_map or {}
    brand_navy = colors.HexColor("#0B1F3A")
    slate_border = colors.HexColor("#e2e8f0")
    card_bg = colors.HexColor("#f8fafc")

    page_w, page_h = portrait(A4)
    margin = 36
    bottom_margin = 62
    content_w = page_w - 2 * margin  # 523.0 pt

    pdf_buffer = io.BytesIO()
    doc = BaseDocTemplate(
        pdf_buffer,
        pagesize=portrait(A4),
        rightMargin=margin,
        leftMargin=margin,
        topMargin=98,
        bottomMargin=bottom_margin,
    )

    frame_first = Frame(
        margin, bottom_margin, content_w, page_h - 98 - bottom_margin,
        id="first_frame", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
    )
    frame_later = Frame(
        margin, bottom_margin, content_w, page_h - 50 - bottom_margin,
        id="later_frame", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
    )

    doc.addPageTemplates([
        PageTemplate(id="FirstPage", frames=[frame_first], onPage=_draw_first_page),
        PageTemplate(id="LaterPages", frames=[frame_later], onPage=_draw_later_pages),
    ])

    styles = getSampleStyleSheet()
    th_style = ParagraphStyle(
        "TableHeader", parent=styles["Normal"], fontName="DejaVuSans-Bold",
        fontSize=8.5, textColor=colors.white, leading=11,
    )
    cell_bold = ParagraphStyle(
        "CellBold", parent=styles["Normal"], fontName="DejaVuSans-Bold",
        fontSize=8.5, textColor=brand_navy, leading=11,
    )
    cell_norm = ParagraphStyle(
        "CellNorm", parent=styles["Normal"], fontName="DejaVuSans",
        fontSize=8.5, textColor=colors.HexColor("#1e293b"), leading=11,
    )
    sec_style = ParagraphStyle(
        "SecTitle", parent=styles["Normal"], fontName="DejaVuSans-Bold",
        fontSize=10.5, textColor=brand_navy, spaceBefore=12, spaceAfter=6, leading=14,
    )
    risk_style = ParagraphStyle(
        "RiskWarning", parent=styles["Normal"], fontName="DejaVuSans",
        fontSize=7.8, textColor=colors.HexColor("#dc2626"), spaceAfter=6, leading=10.5,
    )
    kpi_lbl_style = ParagraphStyle(
        "KPILbl", parent=styles["Normal"], fontName="DejaVuSans-Bold",
        fontSize=7.8, textColor=colors.HexColor("#64748b"), alignment=1, leading=10,
    )
    kpi_val_style = ParagraphStyle(
        "KPIVal", parent=styles["Normal"], fontName="DejaVuSans-Bold",
        fontSize=11.5, textColor=brand_navy, alignment=1, leading=15,
    )

    def _sec(tag: str, title: str) -> Paragraph:
        return Paragraph(f'<font color="#1d4ed8"><b>[{_esc(tag)}]</b></font>  {_esc(title)}', sec_style)

    elements = [NextPageTemplate("LaterPages"), Spacer(1, 4)]

    elements.append(Paragraph(
        "<b>Risk Warning:</b> Financial market investments are subject to market risks. "
        "Past performance is not indicative of future results. Trade responsibly.",
        risk_style,
    ))

    # 1. Target Asset & KPI Metrics
    elements.append(_sec("ASSET", f"Active Market Target: {ticker} ({company})"))
    kpi_table = Table(
        [
            [
                Paragraph("LAST CLOSE PRICE", kpi_lbl_style),
                Paragraph("AI TARGET FORECAST", kpi_lbl_style),
                Paragraph("CONFIDENCE BOUNDS", kpi_lbl_style),
            ],
            [
                Paragraph(_esc(current_p), kpi_val_style),
                Paragraph(f'<font color="#1d4ed8">{_esc(predicted_p)}</font>', kpi_val_style),
                Paragraph(f'<font size="9.5">{_esc(bound_low)} — {_esc(bound_high)}</font>', kpi_val_style),
            ],
        ],
        colWidths=[content_w / 3.0] * 3,
    )
    kpi_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), card_bg),
        ("BOX", (0, 0), (0, -1), 0.6, slate_border),
        ("BOX", (1, 0), (1, -1), 0.6, slate_border),
        ("BOX", (2, 0), (2, -1), 0.6, slate_border),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 2),
        ("TOPPADDING", (0, 1), (-1, 1), 2),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    elements.append(kpi_table)

    # 2. Sentiment Engine
    sent_hex = "#16a34a" if sentiment_scr >= 0.25 else "#dc2626" if sentiment_scr <= -0.25 else "#d97706"
    elements.append(_sec("AI", "Sentiment & Intelligence Engine"))
    sent_table = Table([[
        Paragraph(
            f'<font size="7.8" color="#64748b"><b>SENTIMENT DISTRIBUTION LABEL</b></font><br/>'
            f'<font size="11" color="#0B1F3A"><b>{_esc(sentiment_lbl)}</b></font>  '
            f'<font size="9.5" color="{sent_hex}"><b>(Composite Score: {sentiment_scr:+.2f})</b></font>',
            cell_norm,
        )
    ]], colWidths=[content_w])
    sent_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), card_bg),
        ("LINEBEFORE", (0, 0), (0, -1), 4, colors.HexColor(sent_hex)),
        ("BOX", (0, 0), (-1, -1), 0.6, slate_border),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.append(sent_table)

    # 3. 360 Executive Summary
    elements.append(_sec("BRIEF", "360° Executive Summary Insights"))
    summary_table = Table([[Paragraph(_format_summary_rl(summary_text), cell_norm)]], colWidths=[content_w])
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), card_bg),
        ("BOX", (0, 0), (-1, -1), 0.6, slate_border),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.append(summary_table)

    # 4. Projection Matrix Graph
    if chart_base64:
        rl_img = Image(io.BytesIO(base64.b64decode(chart_base64)), width=content_w - 10, height=215)
        elements.append(KeepTogether([_sec("CHART", "Technical Projection Matrix Graph"), rl_img]))

    # 5. Technical Analysis Snapshot
    if tech_data and tech_data.get("available"):
        tm = tech_data.get("metrics", {})
        t_sig = tech_data.get("overall_signal", "Neutral")
        t_rows = [
            [Paragraph(h, th_style) for h in ["RSI (14)", "MACD / Signal", "SMA 50", "SMA 200", "Annualized Volatility"]],
            [
                Paragraph(_esc(tm.get("RSI (14)", "N/A")), cell_bold),
                Paragraph(f"{_esc(tm.get('MACD', 'N/A'))} / {_esc(tm.get('MACD Signal', 'N/A'))}", cell_norm),
                Paragraph(_esc(tm.get("SMA 50", "N/A")), cell_norm),
                Paragraph(_esc(tm.get("SMA 200", "N/A")), cell_norm),
                Paragraph(_esc(tm.get("Annualized Volatility", "N/A")), cell_norm),
            ],
        ]
        t_tbl = Table(t_rows, colWidths=[content_w * w for w in [0.16, 0.24, 0.18, 0.18, 0.24]])
        t_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), brand_navy),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.5, slate_border),
        ]))
        tech_block = [_sec("TECH", f"Technical Analysis Snapshot ({t_sig})"), t_tbl]
        for note in tech_data.get("signals", []):
            tech_block.append(Paragraph(f"• {_esc(note)}", cell_norm))
        elements.append(KeepTogether(tech_block))

    # 6. Fundamentals & Quarterly Results
    if fund_data:
        if not fund_data.get("is_equity"):
            elements.append(_sec("FUND", "Fundamentals & Financial Results"))
            elements.append(Paragraph(_esc(fund_data.get("reason", "Applicable to Equities only.")), cell_norm))
        elif fund_data.get("metrics"):
            fm = fund_data["metrics"]
            f_rating = fund_data.get("rule_rating", "N/A")
            f_headers = ["Market Cap", "Trailing P/E", "Forward P/E", "P/B", "ROE (%)", "Margin (%)", "Debt/Eq"]
            f_vals = [
                Paragraph(_esc(fm.get("Market Cap", "N/A")), cell_bold),
                Paragraph(_esc(fm.get("Trailing P/E", "N/A")), cell_norm),
                Paragraph(_esc(fm.get("Forward P/E", "N/A")), cell_norm),
                Paragraph(_esc(fm.get("Price-to-Book (P/B)", "N/A")), cell_norm),
                Paragraph(_esc(fm.get("ROE (%)", "N/A")), cell_norm),
                Paragraph(_esc(fm.get("Profit Margin (%)", "N/A")), cell_norm),
                Paragraph(_esc(fm.get("Debt-to-Equity", "N/A")), cell_norm),
            ]
            f_tbl = Table([[Paragraph(h, th_style) for h in f_headers], f_vals], colWidths=[content_w / 7.0] * 7)
            f_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), brand_navy),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, slate_border),
            ]))
            elements.append(KeepTogether([_sec("FUND", f"Fundamental Valuation Profile ({f_rating})"), f_tbl]))

            q_df = fund_data.get("quarterly_results")
            if q_df is not None and not q_df.empty:
                q_rows = [[Paragraph(h, th_style) for h in ["Quarter", "Total Revenue", "Revenue QoQ", "Operating Income", "Net Income"]]]
                for _, r in q_df.iterrows():
                    q_rows.append([
                        Paragraph(_esc(r.get("Quarter", "N/A")), cell_norm),
                        Paragraph(_esc(r.get("Total Revenue", "N/A")), cell_bold),
                        Paragraph(_esc(r.get("Revenue QoQ", "N/A")), cell_norm),
                        Paragraph(_esc(r.get("Operating Income", "N/A")), cell_norm),
                        Paragraph(_esc(r.get("Net Income", "N/A")), cell_norm),
                    ])
                q_tbl = Table(q_rows, colWidths=[content_w / 5.0] * 5, repeatRows=1)
                q_tbl.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), brand_navy),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, card_bg]),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.5, slate_border),
                ]))
                elements.append(KeepTogether([_sec("FIN", "Quarterly Financial Results"), q_tbl]))

    # 7. News & Sentiment Breakdown
    elements.append(_sec("NEWS", "Live Google RSS News Feed & Sentiment Breakdown"))
    news_rows = [[Paragraph(h, th_style) for h in ["Date", "Rating", "Scraped Market Article Title"]]]
    if headlines:
        for h in headlines:
            h_title = h.get("title", "") if isinstance(h, dict) else str(h)
            h_date = h.get("date", "Recent") if isinstance(h, dict) else "Recent"
            h_clean = h_title.lower().strip()
            ind_score = scores_map.get(
                h_clean,
                next((val for key, val in scores_map.items() if key in h_clean or h_clean in key), 0.0),
            )
            badge_hex = "#16a34a" if ind_score >= 0.20 else "#dc2626" if ind_score <= -0.20 else "#d97706"
            news_rows.append([
                Paragraph(_esc(h_date), cell_norm),
                Paragraph(f'<font color="{badge_hex}"><b>● [{ind_score:+.2f}]</b></font>', cell_norm),
                Paragraph(_esc(h_title), cell_norm),
            ])
    else:
        news_rows.append([
            Paragraph("-", cell_norm),
            Paragraph("-", cell_norm),
            Paragraph("No recent news found for this target asset ticker.", cell_norm),
        ])

    news_tbl = Table(news_rows, colWidths=[content_w * 0.18, content_w * 0.16, content_w * 0.66], repeatRows=1)
    news_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), brand_navy),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, card_bg]),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, slate_border),
    ]))
    elements.append(news_tbl)

    doc.build(elements)
    pdf_bytes = pdf_buffer.getvalue()
    pdf_buffer.close()

    if output_path:
        with open(output_path, "wb") as f:
            f.write(pdf_bytes)
        return output_path
    return pdf_bytes
