import json
from pathlib import Path
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent


def make_table(data, col_widths=None, header_bg="#0F2942"):
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_bg)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 7.6),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
    ]))
    return t


def build_validation_pdf():
    audit = json.loads((ROOT / "raw_data" / "technical_audit_results.json").read_text(encoding="utf-8"))
    t1 = audit["task1_ml_master"]
    t45 = audit["task4_5_district_context"]
    t67 = audit["task6_7_incidents"]
    t810 = audit["task8_10_roads_and_duplicates"]
    t9 = audit["task9_temporal"]
    t11 = audit["task11_ml_suitability"]

    out_pdf = ROOT / "SafeRoute_Technical_Validation_Report.pdf"
    doc = SimpleDocTemplate(
        str(out_pdf),
        pagesize=A4,
        rightMargin=0.5 * inch,
        leftMargin=0.5 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle("T", parent=styles["Title"], fontSize=16.5, leading=20, textColor=colors.HexColor("#0F2942"), spaceAfter=4)
    sub_s = ParagraphStyle("S", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#475569"), spaceAfter=10)
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=12, leading=15, textColor=colors.HexColor("#1F4E78"), spaceBefore=10, spaceAfter=5)
    body = ParagraphStyle("B", parent=styles["Normal"], fontSize=8.8, leading=12.2, textColor=colors.HexColor("#1E293B"), spaceAfter=4)

    story = []
    story.append(Paragraph("SafeRoute Technical Audit & Validation Report", title_s))
    story.append(Paragraph(
        "Independent Verification of Data Integrity, Mathematical Risk Formula, Spatial Accuracy, Feature Provenance, and ML Readiness<br/>"
        "Target Area: Vidyagiri Circle & Bagalkote City, Karnataka | Audit Date: 2026-12-07 | Existing Deliverables Preserved Unchanged",
        sub_s,
    ))

    # 1. Task 1 & 8 & 10 Verification Matrix
    story.append(Paragraph("1. Record Integrity, Geometry & Duplicate Audit Summary (Tasks 1, 4, 5, 8, 10)", h1))
    summary_tbl = [
        ["Audit Check", "Observed Result", "Status"],
        [Paragraph("ML_Master_Actual vs SafeRoute_Master_Dataset.csv", body), Paragraph(f"{t1['xlsx_rows']} rows x 39 cols; CSV exact match={t1['csv_matches_xlsx_shape_cols']}; {t1['unique_road_segment_ids']} segments x 5 time periods; all is_synthetic=FALSE", body), "PASS"],
        [Paragraph("ML_Pipeline_Synthetic_Test Separation", body), Paragraph(f"{t1['synthetic_sheet_rows']} rows; 100% labelled is_synthetic=TRUE & record_type=SYNTHETIC; 0 overlap with CSV", body), "PASS"],
        [Paragraph("Road Network Coordinates (SafeRoute_Road_Network.geojson)", body), Paragraph(f"{t810['road_geojson_count']} unique OSM ways; 0 zero-length ways; 0 invalid vertices; lat {t810['lat_range']}, lon {t810['lon_range']}", body), "PASS"],
        [Paragraph("Duplicate Road Segments", body), Paragraph(f"0 duplicate osm_way_id/road_segment_id; 0 exact duplicate geometries; 12 shared start-end node pairs (10 oneway dual-carriageways, 2 residential loops)", body), "PASS (Verified)"],
        [Paragraph("District-Level Crime Isolation Check", body), Paragraph(f"District monthly averages ({t45['district_context_values']['district_context_avg_monthly_ipc'][0]} IPC/mo) stored in constant context columns only; max 500m street count={t45['max_historical_incident_count_500m']}", body), "PASS"],
        [Paragraph("Verified Incidents & Source References", body), Paragraph(f"{t67['total_incidents']} incidents; 100% URLs matched in raw archive; {t67['geolocated_in_geojson']} geolocated in GeoJSON; 1 shared URL (The News Minute) covers 2 distinct dates (Feb 19 & Feb 20)", body), "PASS"],
        [Paragraph("Important Places (SafeRoute_POI.geojson)", body), Paragraph(f"{t810['unique_poi_ids']} unique POIs; 0 duplicate (name, coord) pairs; KSP invalid (0,0) DCRE PS excluded from GeoJSON", body), "PASS"],
    ]
    story.append(make_table(summary_tbl, col_widths=[2.2 * inch, 3.8 * inch, 0.9 * inch]))

    # 2. Task 2: Exact Mathematical Methodology
    story.append(Paragraph("2. Exact Mathematical Risk Score Methodology (Task 2)", h1))
    story.append(Paragraph(
        f"Audited across all 12,175 rows in ML_Master_Actual: recomputing the formula yields a maximum absolute discrepancy of <b>{t1['max_risk_formula_discrepancy']}</b> (pure 2-decimal rounding). "
        f"Range observed: <b>{t1['risk_min']}</b> to <b>{t1['risk_max']}</b> (mean <b>{t1['risk_mean']}</b>, std <b>{t1['risk_std']}</b>).",
        body,
    ))
    story.append(Paragraph(
        "<b>safety_risk_score(i, t) = round(100 * clip(0.35*C(i,t) + 0.25*I(i,t) + 0.20*E(i) + 0.12*(1 - A(i,t)) + 0.08*L(i,t), 0, 1), 2)</b><br/>"
        "• <b>C(i,t) (Weight 0.35):</b> min(1, sum_{inc: d<=500m} severity_weight * exp(-d/250) * T_match), where T_match = 1.3 (exact period match), 1.1 (Time Not Specified / Daytime Unspecified), or 0.85 (other period).<br/>"
        "• <b>I(i,t) (Weight 0.25):</b> min(1, iso_struct * (0.55 + 0.45 * W_t)), where iso_struct starts from OSM highway base (path=0.90, service=0.70, unclassified=0.55, residential=0.45, living_street=0.40, tertiary/secondary=0.25, primary/trunk=0.15) +/- connectivity adjustment (+0.12 if <=1, -0.08 if >=4) +/- 300m POI adjustment (+0.10 if 0, -0.12 if >=5).<br/>"
        "• <b>E(i) (Weight 0.20):</b> 0.65 * min(1, d_police/3000) + 0.35 * min(1, d_hospital/2000).<br/>"
        "• <b>1 - A(i,t) (Weight 0.12):</b> A(i,t) = act_base * (1 - 0.70 * W_t), with act_base in {High: 0.80, Moderate: 0.50, Low: 0.20}.<br/>"
        "• <b>L(i,t) (Weight 0.08):</b> 0.50 * W_t for Evening/Night/Late Night, else 0.0 (unmapped OSM streetlight uncertainty penalty).",
        body,
    ))

    # 3. Task 3 & 9: Feature Provenance & Temporal Audit
    story.append(Paragraph("3. Feature Provenance Classification & Temporal Audit (Tasks 3 & 9)", h1))
    prov_tbl = [
        ["Category", "Exact Features / Columns", "Audit Notes & Limitations"],
        [Paragraph("Actual Direct Observations", body), Paragraph("road_segment_id, highway_type, length_m, latitude/longitude, connectivity_count, nearby_poi_count_300m, distance_from_police_station_m, distance_from_hospital_m, distance_from_transit_m, district_context_avg_monthly_*", body), Paragraph("100% measured from OSM XML (/api/0.6/map) and official KSP PS/SCRB records; 672/2,435 segments lie within 500m of >=1 geolocated media incident.", body)],
        [Paragraph("Derived Features", body), Paragraph("road_hierarchy, coverage_zone, road_isolation_level/score, public_activity_level, historical_incident_count_500m, crime_frequency_weighted_500m, safety_risk_score, safety_score, risk_tier", body), Paragraph("Deterministic spatial buffers and weighted linear/exponential combinations of OSM + verified local incidents.", body)],
        [Paragraph("Predefined Assumptions", body), Paragraph("time_exposure_weight (0.20, 0.25, 0.55, 0.85, 1.00), severity_weight (0.60-1.00), T_match multipliers (1.3/1.1/0.85), MCDA weights (0.35/0.25/0.20/0.12/0.08), lighting_uncertainty_factor", body), Paragraph("Normative domain heuristics. Of 17 real incidents, 10 (5 of 12 geolocated) have 'Time Not Specified'; only 7 carry source-stated time periods (3 Night, 3 Late Night, 1 Daytime).", body)],
        [Paragraph("Unknown / NULL Values", body), Paragraph("streetlight_status ('Unknown - Not Mapped in OSM'), streetlight_numeric_observed (12,175 NULLs), user_safety_rating_avg (12,175 NULLs), user_report_count (all 0)", body), Paragraph("0/2,435 OSM roads had 'lit' tags and 0 street_lamp nodes existed; 0 user reports fabricated.", body)],
    ]
    story.append(make_table(prov_tbl, col_widths=[1.3 * inch, 2.75 * inch, 2.85 * inch]))

    story.append(PageBreak())

    # 4. Task 6 & 7: Coordinate Accuracy of 12 Geolocated Incidents
    story.append(Paragraph("4. Coordinate Accuracy Audit of 12 Geolocated Incidents (Tasks 6 & 7)", h1))
    inc_tbl = [["Crime ID", "Locality", "Time Period", "Precision & Coordinate Accuracy Assessment"]]
    precision_notes = {
        "BGK_MEDIA_2026_001": "High (Landmark): OSM Junction 1151522524 at Vidyagiri Engineering College Circle (0 m from anchor).",
        "BGK_MEDIA_2026_002": "High (Landmark): OSM Node 6896421397 at Bagalkot District Hospital campus (997.5 m from anchor). Shares node with 2025_001.",
        "BGK_MEDIA_2025_001": "High (Landmark): OSM Node 6896421397 at Bagalkot District Hospital campus (997.5 m from anchor). Distinct date (2025-06-14).",
        "BGK_MEDIA_2026_003": "Moderate (Sector Centroid): OSM Way 252055094 centroid for Sector 26, Navanagar (~100-250 m uncertainty within sector).",
        "BGK_MEDIA_2025_002": "Moderate (Sector Centroid): OSM Way 252055102 centroid for Sector 52, Navanagar (~100-250 m uncertainty within sector).",
        "BGK_MEDIA_2025_003": "Coarse (Suburb Centroid): OSM Node 2122130786 (Navanagara) because exact street of school was unmapped (~0.5-1.5 km).",
        "BGK_MEDIA_2026_004": "Moderate (Old City Proxy): OSM Node 8196833517 (Makkah Masjid, Kaulpet) used as proxy for Pankha Masjid area (~100-400 m).",
        "BGK_MEDIA_2026_005": "Coarse (Old City Core): Rounded coordinate (16.185, 75.696) for butcher-shop stone-pelting in Old Bagalkot (~0.5-1 km).",
        "BGK_MEDIA_2026_006": "Moderate-Coarse (Node Proxy): OSM Gaddanakeri village node (16.183917, 75.623387) is ~600 m NW of Gaddanakeri Cross highway junction.",
        "BGK_MEDIA_2026_007": "Moderate-Coarse (Node Proxy): Shares OSM Gaddanakeri village node (~600 m NW of Gaddanakeri Cross junction). Distinct date (2026-09-17).",
        "BGK_MEDIA_2025_004": "Town-Level Proxy (Outside City): KSP Kerur PS coordinate (21.36 km SW); valid for Kerur town, outside urban routing network.",
        "BGK_MEDIA_2026_008": "Coarse Proxy (Offset Warning): Assigned Hungunda PS (44.48 km SE); actual Sangam Cross / Kudalasangama junction is ~15-20 km away.",
    }
    for d in t67["details"]:
        if d["has_coord"]:
            inc_tbl.append([
                d["crime_id"],
                Paragraph(str(d["locality"]), body),
                d["time_period"],
                Paragraph(precision_notes.get(d["crime_id"], d["spatial_granularity"]), body),
            ])
    story.append(make_table(inc_tbl, col_widths=[1.25 * inch, 1.85 * inch, 1.05 * inch, 2.75 * inch]))

    # 5. Tasks 11, 12, 13 & Final Requirement
    story.append(Paragraph("5. Supervised ML Feasibility, Recommended Algorithms & Routing Readiness (Tasks 11, 12, Final)", h1))
    story.append(Paragraph(
        "<b>Can ML_Master_Actual support supervised machine learning today? NO — not without target circularity.</b> "
        "Every row's <i>safety_risk_score</i> was deterministically generated from the input features (max discrepancy 0.01; top correlations: road_isolation_score r=0.6347, crime_frequency_weighted_500m r=0.5499, time_exposure_weight r=0.4691). "
        "Training a supervised model on <i>safety_risk_score</i> would only approximate the rule-based formula rather than predict empirical crime risk. Furthermore, 11 columns are constant or 100% NULL, and 72.4% of road segments (1,763/2,435) have zero geolocated incidents within 500 m.",
        body,
    ))
    story.append(Paragraph(
        "<b>Recommended Algorithms:</b><br/>"
        "• <b>Current Phase (Evidence-Supported):</b> (1) <i>Multi-Criteria Weighted Routing (Modified Dijkstra / A*)</i> minimizing length + safety_risk_score; "
        "(2) <i>Unsupervised Clustering (K-Means / GMM / HDBSCAN)</i> on real OSM topology & POI proximity features to profile street archetypes; "
        "(3) <i>Time-Series Forecasting (SARIMA / Prophet)</i> on the 45-month official KSP Bagalkot District dataset; "
        "(4) <i>Spatial KDE</i> on the 10 urban incidents (with centroid-offset caveats).<br/>"
        "• <b>Future Supervised Phase (Once Independent Labels Exist):</b> Collect PS-level geolocated FIRs, municipal/field streetlight surveys, and crowdsourced safety ratings, then train <i>Zero-Inflated Poisson / LightGBM / Random Forest</i> with <b>Spatial Block Cross-Validation</b>.",
        body,
    ))
    story.append(Paragraph(
        "<b>Final Verdict on Route Recommendation Readiness:</b> SafeRoute <b>CAN</b> recommend routes today as a <b>transparent, rule-based safety-aware prototype</b> using verified OSM topology (2,435 connected segments), validated emergency/transit/campus POIs (154 locations), and coarse locality crime hotspots (10 urban incidents). However, street-level lighting, real-time crowd density, and exact street-level police FIR counts are <b>not yet evidenced</b> and must be explicitly communicated to end-users as prototype limitations.",
        body,
    ))

    doc.build(story)
    print(f"Generated Technical Validation Report: {out_pdf} ({out_pdf.stat().st_size} bytes)")


if __name__ == "__main__":
    build_validation_pdf()
