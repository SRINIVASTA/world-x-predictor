import io
import base64
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

from src.utils.pdf_generator import generate_dashboard_pdf
from src.utils.email_sender import send_bulk_report_emails


def build_projection_chart_base64(df, forecast, ticker: str) -> str:
    """Renders the historical vs. Prophet forecast chart into a Base64 PNG string."""
    plt.rcdefaults()
    fig_pdf, ax = plt.subplots(figsize=(8, 3.5), dpi=200)
    fig_pdf.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#f8fafc")

    ax.plot(df["ds"], df["y"], color="#1f77b4", linewidth=2)
    ax.plot(forecast["ds"], forecast["yhat"], color="#ff7f0e", linestyle="--", linewidth=2)
    ax.fill_between(
        forecast["ds"],
        forecast["yhat_lower"],
        forecast["yhat_upper"],
        color="#ff7f0e",
        alpha=0.15,
    )
    ax.axvline(x=df["ds"].iloc[-1], color="#33415566", linestyle=":", linewidth=1.5)
    ax.set_title(
        f"Technical Projection Matrix: {ticker}",
        fontsize=11,
        color="#0f172a",
        pad=10,
        weight="bold",
    )
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.tick_params(colors="#64748b", labelsize=8)
    ax.grid(True, color="#e2e8f0", linestyle=":", alpha=0.7)

    for spine in ax.spines.values():
        spine.set_color("#cbd5e1")
    plt.tight_layout()

    buf = io.BytesIO()
    plt.savefig(buf, format="png", facecolor=fig_pdf.get_facecolor(), edgecolor="none", bbox_inches="tight")
    buf.seek(0)
    chart_base64_str = base64.b64encode(buf.read()).decode("utf-8")
    plt.close(fig_pdf)

    return chart_base64_str
def create_report_pdf_bytes(report_data: dict) -> bytes:
    """
    Takes the session report dictionary, generates the projection chart,
    and compiles the full analytical PDF directly into in-memory bytes.
    """
    chart_b64 = build_projection_chart_base64(
        df=report_data["df"],
        forecast=report_data["forecast"],
        ticker=report_data["ticker"],
    )

    return generate_dashboard_pdf(
        ticker=report_data["ticker"],
        company=report_data["company"],
        current_p=report_data["current_p"],
        predicted_p=report_data["predicted_p"],
        bound_low=report_data["bound_low"],
        bound_high=report_data["bound_high"],
        sentiment_lbl=report_data["sentiment_lbl"],
        sentiment_scr=report_data["sentiment_scr"],
        summary_text=report_data["summary_text"],
        headlines=report_data["headlines"],
        scores_map=report_data.get("scores_map", {}),
        chart_base64=chart_b64,
        tech_data=report_data.get("tech_data"),
        fund_data=report_data.get("fund_data"),
        output_path=None,  # Returns raw bytes in memory
    )


def dispatch_report_email(
    email_sender: str,
    app_password: str,
    recipient_input: str,
    subject: str,
    body: str,
    pdf_bytes: bytes,
    ticker: str,
) -> int:
    """Sends the pre-compiled in-memory PDF report to all target recipients."""
    return send_bulk_report_emails(
        email_sender=email_sender,
        app_password=app_password,
        recipient_input=recipient_input,
        subject=subject,
        body=body,
        pdf_bytes=pdf_bytes,
        attachment_filename=f"WORLDX_{ticker}_Report.pdf",
    )
