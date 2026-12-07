import json
from pathlib import Path
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, PageBreak

ROOT = Path(__file__).resolve().parent.parent


def make_table(data, col_widths=None, header_bg="#1F4E78"):
    t = Table(data, colWidths=col_widths, repeatRows=1)
    style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_bg)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8.5),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 8),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ])
    t.setStyle(style)
    return t


def build_pdf():
    summary = json.loads((ROOT / "raw_data" / "pipeline_summary.json").read_text(encoding="utf-8"))
    df_annual = pd.read_excel(ROOT / "SafeRoute_Complete_Dataset.xlsx", sheet_name="Crime_District_Annual_Trends")
    df_audit = pd.read_excel(ROOT / "SafeRoute_Complete_Dataset.xlsx", sheet_name="Data_Cleaning_Audit_Log")

    out_pdf = ROOT / "SafeRoute_Source_Report.pdf"
    doc = SimpleDocTemplate(
        str(out_pdf),
        pagesize=A4,
        rightMargin=0.55 * inch,
        leftMargin=0.55 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleCustom", parent=styles["Title"], fontSize=18, leading=22, textColor=colors.HexColor("#0F2942"), spaceAfter=6
    )
    subtitle_style = ParagraphStyle(
        "SubCustom", parent=styles["Normal"], fontSize=10.5, textColor=colors.HexColor("#475569"), spaceAfter=14
    )
    h1 = ParagraphStyle(
        "H1Custom", parent=styles["Heading1"], fontSize=13, leading=16, textColor=colors.HexColor("#1F4E78"), spaceBefore=12, spaceAfter=6
    )
    h2 = ParagraphStyle(
        "H2Custom", parent=styles["Heading2"], fontSize=10.5, leading=13, textColor=colors.HexColor("#0F2942"), spaceBefore=8, spaceAfter=4
    )
    body = ParagraphStyle(
        "BodyCustom", parent=styles["Normal"], fontSize=9.2, leading=13, textColor=colors.HexColor("#1E293B"), spaceAfter=5
    )

    story = []
    story.append(Paragraph("SafeRoute: AI-Based Safety-Aware Navigation System for Women", title_style))
    story.append(Paragraph("Dataset Source Provenance, Cleaning Audit, Risk Scoring Methodology & Quality Control Report<br/>Primary Focus: Vidyagiri Circle, Bagalkote (1–2 km) | Secondary Focus: Bagalkote City, Karnataka | Retrieval Date: 2026-12-06", subtitle_style))

    # 1. Executive Summary & Coverage
    story.append(Paragraph("1. Executive Summary & Geographical Coverage", h1))
    story.append(Paragraph(
        f"This report documents the actual publicly available datasets collected, cleaned, validated, and integrated for the SafeRoute college mini-project. "
        f"The primary spatial anchor is <b>Vidyagiri Circle (Engineering College Circle, OSM Junction 1151522524)</b> at latitude <b>16.174199</b>, longitude <b>75.659264</b> in Bagalkote, Karnataka. "
        f"Across the Bagalkote urban bounding box (16.135–16.225 N, 75.610–75.740 E), the integrated package contains <b>{summary['road_segments_total']}</b> OpenStreetMap road segments "
        f"(<b>{summary['road_primary_1km']}</b> within 1 km, <b>{summary['road_primary_2km']}</b> within 2 km of Vidyagiri Circle), <b>{summary['poi_total']}</b> validated Important Places (POIs), "
        f"<b>{summary['ksp_monthly_rows']}</b> official Karnataka State Police (SCRB) monthly district records ({summary['ksp_months_range']}), "
        f"<b>{summary['media_incidents_total']}</b> verified local/district media-reported crime incidents (<b>{summary['media_incidents_geolocated']}</b> geolocated at locality/landmark/town precision), "
        f"and <b>{summary['ml_actual_rows']}</b> real integrated AI/ML road-segment x time-period records in SafeRoute_Master_Dataset.csv.",
        body,
    ))

    cov_tbl = [
        ["Deliverable / Layer", "Count", "Spatial Granularity", "Synthetic Status"],
        ["SafeRoute_Road_Network.geojson", f"{summary['road_segments_total']} road segments", "Segment LineString (EPSG:4326)", "0% Synthetic (100% OSM)"],
        ["SafeRoute_POI.geojson", f"{summary['poi_total']} POIs", "Point (EPSG:4326)", "0% Synthetic (KSP + OSM)"],
        ["SafeRoute_Crime_Locations.geojson", f"{summary['media_incidents_geolocated']} geolocated incidents", "Landmark / Locality / Town Point", "0% Synthetic (Media/Police)"],
        ["Crime_District_Monthly_KSP (XLSX)", f"{summary['ksp_monthly_rows']} monthly rows", "District-Level (Bagalkot)", "0% Synthetic (Official KSP)"],
        ["Crime_District_Annual_Trends (XLSX)", f"{summary['annual_rows']} annual snapshots", "District-Level (Bagalkot)", "0% Synthetic (NCRB + KSP)"],
        ["SafeRoute_Master_Dataset.csv", f"{summary['ml_actual_rows']} rows (segments x 5 times)", "Segment + Locality + District Context", "0% Synthetic (is_synthetic=FALSE)"],
        ["ML_Pipeline_Synthetic_Test (XLSX)", f"{summary['ml_synthetic_rows']} test rows", "Simulated Segment Test Cases", "100% SYNTHETIC (Strictly Isolated)"],
    ]
    story.append(make_table(cov_tbl, col_widths=[2.0 * inch, 1.3 * inch, 1.8 * inch, 1.7 * inch]))
    story.append(Spacer(1, 8))

    # 2. Sources Collected
    story.append(Paragraph("2. Verified Public Data Sources Retrieved (2026-12-06)", h1))
    src_tbl = [
        ["Source Name", "Coverage & Content", "Retrieval Date", "Source URL"],
        [Paragraph("Karnataka State Police (SCRB) Monthly Crime Reviews", body), Paragraph("46 official PDFs (Jan 2023–Oct 2026); 45 parsed for Bagalkot District IPC/BNS, SLL, Rape, Molestation, Cruelty, Dowry, POCSO, Robbery, Theft, Snatching", body), "2026-12-06", Paragraph("https://ksp.karnataka.gov.in/new-page/Monthly%20Crime%20Review/en", body)],
        [Paragraph("Karnataka State Police Official PS Registry API", body), Paragraph("24 Bagalkot District Police Station records (names, circles, addresses, phones, coordinates)", body), "2026-12-06", Paragraph("https://ksp.karnataka.gov.in/myform/ajax/1", body)],
        [Paragraph("NCRB District Baseline (GitHub Mirror)", body), Paragraph("2014 Bagalkot district cognizable IPC & crimes against women counts", body), "2026-12-06", Paragraph("https://github.com/navneet-nmk/Indian-Crime-Data/blob/master/crime_data.csv", body)],
        [Paragraph("OpenStreetMap Primary Map API (/api/0.6/map)", body), Paragraph("12 tiled XML extracts covering 16,230 nodes & 2,438 highway segments + POIs in Bagalkote", body), "2026-12-06", Paragraph("https://api.openstreetmap.org/api/0.6/map", body)],
        [Paragraph("OSM Nominatim Geocoder", body), Paragraph("Locality/landmark coordinate validation for Vidyagiri, BEC Hostel, Bagalkot Railway Station", body), "2026-12-06", Paragraph("https://nominatim.openstreetmap.org/search", body)],
        [Paragraph("Credible News Archives (The Hindu, TOI, TNIE, TNM, Siasat, Vartha Bharati, Salar News, Public TV)", body), Paragraph("17 verified Bagalkote incidents (2024–2026) with canonical URLs & publication dates", body), "2026-12-06", Paragraph("Individual canonical URLs stored in Crime_Local_Incidents sheet", body)],
    ]
    story.append(make_table(src_tbl, col_widths=[1.4 * inch, 2.2 * inch, 0.85 * inch, 2.35 * inch]))

    # 3. Annual Crime Context
    story.append(Paragraph("3. Official Bagalkot District Crime Trend Summary (District-Level Only)", h1))
    story.append(Paragraph(
        "Important Methodological Guardrail: The figures below are <b>district-level</b> totals for the entire Bagalkot police district and are <b>never</b> disaggregated or misrepresented as street-level counts in Vidyagiri.",
        body,
    ))
    ann_tbl = [["Year", "Period Covered", "IPC/BNS", "SLL", "Murder", "Rape", "Molestation", "Cruelty", "Robbery", "Theft", "POCSO Rape"]]
    for _, r in df_annual.iterrows():
        def fmt(v):
            return "NA" if pd.isna(v) else str(int(v))
        ann_tbl.append([
            str(int(r["year"])), str(r["period_covered"]), fmt(r["total_ipc_bns"]), fmt(r["total_sll"]),
            fmt(r["murder"]), fmt(r["rape"]), fmt(r["molestation_outraging_modesty"]),
            fmt(r["cruelty_by_husband"]), fmt(r["robbery"]), fmt(r["theft"]), fmt(r["pocso_rape"])
        ])
    story.append(make_table(ann_tbl, col_widths=[0.42*inch, 1.35*inch, 0.58*inch, 0.48*inch, 0.50*inch, 0.44*inch, 0.72*inch, 0.52*inch, 0.56*inch, 0.48*inch, 0.75*inch]))

    story.append(PageBreak())

    # 4. Limitations & Unavailable Sources
    story.append(Paragraph("4. Unavailable Sources, Access Restrictions & Data Limitations", h1))
    lim_tbl = [
        ["Portal / Data Gap", "Observed Restriction or Limitation", "Impact & Mitigation in SafeRoute"],
        [Paragraph("KSP Public FIR Search Portal (firsearch/en)", body), Paragraph("Protected by CAPTCHA and requires exact individual FIR number + police station + year; bulk FIR download is not publicly available.", body), Paragraph("Did not bypass CAPTCHA. Used official KSP monthly SCRB reviews + verified local media FIR reports instead.", body)],
        [Paragraph("Bagalkot District NIC Police Page (bagalkot.nic.in/en/police/)", body), Paragraph("Page contains placeholder 'Lorem Ipsum' text last updated 11.05.2017 with no crime tables or station registry.", body), Paragraph("Retrieved live official station registry directly from KSP API endpoint (/myform/ajax/1).", body)],
        [Paragraph("OpenCity (data.opencity.in)", body), Paragraph("Returned HTTP 403 Forbidden on programmatic API/page requests (bot/WAF protection).", body), Paragraph("Obtained primary Karnataka State Police SCRB monthly PDFs directly from ksp.karnataka.gov.in.", body)],
        [Paragraph("NCRB Portal (ncrb.gov.in) & Dataful (distcrimes.dataful.in)", body), Paragraph("ncrb.gov.in failed Python SSL issuer verification; Dataful /download returned 404 without authenticated user session.", body), Paragraph("Used 2014 NCRB district baseline from open GitHub mirror + official 2023–2026 KSP SCRB data.", body)],
        [Paragraph("KSP Dec 2023 Review PDF (DECEMBER_REVIEW_-_2023.pdf)", body), Paragraph("Image-scanned PDF with garbled OCR layer; digital table extraction returned 0 tables.", body), Paragraph("Retained Jan–Nov 2023 YTD + full 2024–2026 digital tables; documented gap transparently.", body)],
        [Paragraph("Streetlight Illumination (OSM)", body), Paragraph("0 of 2,438 OSM highway ways carry a 'lit' tag and 0 'street_lamp' nodes are mapped in Bagalkote.", body), Paragraph("Marked 'Unknown - Not Mapped in OSM (Field Survey Required)'; no fabricated streetlight states in real tables.", body)],
        [Paragraph("KSP Police Station Coordinates", body), Paragraph("Bagalkote DCRE PS had (0,0); Bagalkot Town PS & Women PS shared duplicate centroid (16.11725, 75.65572) ~6.3 km south of city.", body), Paragraph("Flagged in audit log; excluded (0,0) from GeoJSON and supplemented with OSM Bagalkot Police Station node.", body)],
    ]
    story.append(make_table(lim_tbl, col_widths=[1.75 * inch, 2.55 * inch, 2.5 * inch]))

    # 5. Cleaning & Verification Methodology
    story.append(Paragraph("5. Data Cleaning, Verification & Audit Summary", h1))
    aud_tbl = [["Audit ID", "Dataset", "Issue Identified", "Action Taken"]]
    for _, r in df_audit.iterrows():
        aud_tbl.append([
            str(r["audit_id"]), Paragraph(str(r["dataset"]), body),
            Paragraph(str(r["issue_type"]), body), Paragraph(str(r["action_taken"]), body)
        ])
    story.append(make_table(aud_tbl, col_widths=[0.95 * inch, 1.5 * inch, 1.75 * inch, 2.6 * inch]))

    # 6. Risk Score Methodology
    story.append(Paragraph("6. Transparent AI/ML Safety Risk Score Methodology", h1))
    story.append(Paragraph(
        "Every road segment <i>i</i> across each time period <i>t</i> in <b>SafeRoute_Master_Dataset.csv</b> is assigned a reproducible <b>safety_risk_score</b> (0 = safest, 100 = highest risk) and complementary <b>safety_score = 100 - safety_risk_score</b>:",
        body,
    ))
    story.append(Paragraph(
        "<b>safety_risk_score(i, t) = 100 x [ 0.35 * C(i,t) + 0.25 * I(i,t) + 0.20 * E(i) + 0.12 * (1 - A(i,t)) + 0.08 * L(i,t) ]</b>",
        body,
    ))
    story.append(Paragraph(
        "• <b>C(i,t) — Local Verified Crime Proximity (0.35):</b> Exponential distance-decay sum (scale 250 m, cutoff 500 m) over geolocated local incidents in SafeRoute_Crime_Locations.geojson weighted by severity (0.60–1.00) and temporal match.<br/>"
        "• <b>I(i,t) — Structural Road Isolation (0.25):</b> Derived from OSM highway hierarchy, junction connectivity count, and 300 m POI density, modulated by time-of-day exposure W(t) (Morning 0.20, Afternoon 0.25, Evening 0.55, Night 0.85, Late Night 1.00).<br/>"
        "• <b>E(i) — Emergency Response Distance (0.20):</b> 0.65 * min(1, d_police / 3000 m) + 0.35 * min(1, d_hospital / 2000 m).<br/>"
        "• <b>A(i,t) — Ambient Public Activity Protection (0.12):</b> Protective presence of colleges, hospitals, transit stops, and commercial POIs within 300 m, decaying at night.<br/>"
        "• <b>L(i,t) — Unmapped Streetlight Uncertainty (0.08):</b> Explicit uncertainty factor (0.50 * W(t)) during Evening/Night/Late Night because OSM lacks streetlight tags in Bagalkote.",
        body,
    ))
    story.append(Paragraph(
        f"Across the {summary['ml_actual_rows']} actual records, risk tier distribution is: {summary['risk_tier_counts_actual']}. "
        f"Mean risk score by time period: {summary['mean_risk_by_time']}.",
        body,
    ))

    doc.build(story)
    print(f"Generated PDF report: {out_pdf} ({out_pdf.stat().st_size} bytes)")


if __name__ == "__main__":
    build_pdf()
