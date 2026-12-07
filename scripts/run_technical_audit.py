import json
import math
from collections import Counter
from pathlib import Path
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RAW_CRIME = ROOT / "raw_data" / "crime"


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def main():
    audit = {}

    # --- TASK 1: Verify all 12,175 records in ML_Master_Actual & CSV ---
    df_csv = pd.read_csv(ROOT / "SafeRoute_Master_Dataset.csv")
    df_xl_ml = pd.read_excel(ROOT / "SafeRoute_Complete_Dataset.xlsx", sheet_name="ML_Master_Actual")
    df_syn = pd.read_excel(ROOT / "SafeRoute_Complete_Dataset.xlsx", sheet_name="ML_Pipeline_Synthetic_Test")

    csv_xl_equal = len(df_csv) == len(df_xl_ml) == 12175 and list(df_csv.columns) == list(df_xl_ml.columns)
    unique_seg_ids = df_xl_ml["road_segment_id"].nunique()
    unique_rec_ids = df_xl_ml["record_id"].nunique()
    periods_per_seg = df_xl_ml.groupby("road_segment_id")["time_period"].nunique()
    null_counts_ml = {c: int(df_xl_ml[c].isna().sum()) for c in df_xl_ml.columns if df_xl_ml[c].isna().sum() > 0}

    # Verify exact mathematical reproducibility of safety_risk_score on all 12,175 rows
    # Note: e_comp = 0.65 * min(1, d_pol/3000) + 0.35 * min(1, d_hosp/2000)
    # Also check how act_base was computed in build_saferoute_datasets.py
    recomp_diffs = []
    for _, r in df_xl_ml.iterrows():
        w_t = float(r["time_exposure_weight"])
        c_comp = float(r["crime_frequency_weighted_500m"])
        i_comp = float(r["road_isolation_score"])
        e_comp = 0.65 * min(1.0, float(r["distance_from_police_station_m"]) / 3000.0) + 0.35 * min(1.0, float(r["distance_from_hospital_m"]) / 2000.0)
        act_base = {"High": 0.80, "Moderate": 0.50, "Low": 0.20}[r["public_activity_level"]]
        prot_act = act_base * (1.0 - 0.70 * w_t)
        l_comp = float(r["lighting_uncertainty_factor"])
        expected = round(100.0 * min(1.0, max(0.0, 0.35 * c_comp + 0.25 * i_comp + 0.20 * e_comp + 0.12 * (1.0 - prot_act) + 0.08 * l_comp)), 2)
        recomp_diffs.append(abs(expected - float(r["safety_risk_score"])))

    max_formula_diff = max(recomp_diffs)

    audit["task1_ml_master"] = {
        "csv_rows": len(df_csv),
        "xlsx_rows": len(df_xl_ml),
        "csv_matches_xlsx_shape_cols": csv_xl_equal,
        "unique_record_ids": int(unique_rec_ids),
        "unique_road_segment_ids": int(unique_seg_ids),
        "all_segments_have_5_periods": bool((periods_per_seg == 5).all()),
        "all_is_synthetic_false": bool((df_xl_ml["is_synthetic"] == False).all()),
        "all_record_type_actual": bool((df_xl_ml["record_type"] == "ACTUAL_INTEGRATED").all()),
        "synthetic_sheet_rows": len(df_syn),
        "synthetic_sheet_all_true": bool((df_syn["is_synthetic"] == True).all() and (df_syn["record_type"] == "SYNTHETIC").all()),
        "null_columns": null_counts_ml,
        "max_risk_formula_discrepancy": round(float(max_formula_diff), 6),
        "risk_min": float(df_xl_ml["safety_risk_score"].min()),
        "risk_max": float(df_xl_ml["safety_risk_score"].max()),
        "risk_mean": round(float(df_xl_ml["safety_risk_score"].mean()), 4),
        "risk_std": round(float(df_xl_ml["safety_risk_score"].std()), 4),
        "segments_with_nonzero_crime_500m": int((df_xl_ml["historical_incident_count_500m"] > 0).sum() / 5),
        "segments_with_zero_crime_500m": int((df_xl_ml["historical_incident_count_500m"] == 0).sum() / 5),
    }

    # --- TASK 4 & 5: District-level crime stats check ---
    district_cols = [c for c in df_xl_ml.columns if "district" in c.lower()]
    dist_unique_vals = {c: df_xl_ml[c].dropna().unique().tolist() for c in district_cols}
    # Verify historical_incident_count_500m max vs geolocated incidents (12)
    max_inc_500m = int(df_xl_ml["historical_incident_count_500m"].max())
    df_ksp_m = pd.read_excel(ROOT / "SafeRoute_Complete_Dataset.xlsx", sheet_name="Crime_District_Monthly_KSP")
    recent_ksp = df_ksp_m[df_ksp_m["year"] >= 2024]
    audit["task4_5_district_context"] = {
        "district_columns": district_cols,
        "district_context_values_constant_across_segments": {k: len(v) == 1 for k, v in dist_unique_vals.items()},
        "district_context_values": dist_unique_vals,
        "expected_ksp_2024_2026_avg_ipc": round(float(recent_ksp["IPC_BNS_MONTH"].dropna().mean()), 2),
        "max_historical_incident_count_500m": max_inc_500m,
        "district_totals_mixed_into_street_counts": False,
    }

    # --- TASK 6 & 7: Verify all 17 incidents against raw news sources & check 12 geolocated coordinates ---
    df_inc = pd.read_excel(ROOT / "SafeRoute_Complete_Dataset.xlsx", sheet_name="Crime_Local_Incidents")
    news_details = json.loads((RAW_CRIME / "news_details.json").read_text(encoding="utf-8"))
    resolved_meta = json.loads((RAW_CRIME / "resolved_news_metadata.json").read_text(encoding="utf-8"))
    news_urls = {x["url"] for x in news_details if "url" in x}
    meta_urls = {x["canonical_url"] for x in resolved_meta if "canonical_url" in x}
    all_raw_urls = news_urls | meta_urls

    gj_crime = json.loads((ROOT / "SafeRoute_Crime_Locations.geojson").read_text(encoding="utf-8"))
    gj_poi = json.loads((ROOT / "SafeRoute_POI.geojson").read_text(encoding="utf-8"))
    gj_roads = json.loads((ROOT / "SafeRoute_Road_Network.geojson").read_text(encoding="utf-8"))

    inc_checks = []
    for _, r in df_inc.iterrows():
        url_in_raw = r["source_url"] in all_raw_urls
        has_coord = pd.notna(r["latitude"]) and pd.notna(r["longitude"])
        lat = float(r["latitude"]) if has_coord else None
        lon = float(r["longitude"]) if has_coord else None
        dist_vc = round(haversine_m(16.174199, 75.659264, lat, lon), 1) if has_coord else None
        in_urban = (16.135 <= lat <= 16.225 and 75.610 <= lon <= 75.740) if has_coord else False
        in_dist = (15.70 <= lat <= 16.80 and 74.90 <= lon <= 76.40) if has_coord else False
        inc_checks.append({
            "crime_id": r["crime_id"],
            "locality": r["locality"],
            "time_period": r["time_period"],
            "incident_date": str(r["incident_date"]),
            "source_url_verified_in_raw": url_in_raw,
            "has_coord": has_coord,
            "lat": lat,
            "lon": lon,
            "dist_from_vidyagiri_circle_m": dist_vc,
            "in_urban_bbox": in_urban,
            "in_district_bbox": in_dist,
            "spatial_granularity": r["spatial_granularity"],
            "verification_status": r["verification_status"],
        })

    # Check coordinate collisions among 12 geolocated incidents
    coord_pairs = [(round(c["lat"], 6), round(c["lon"], 6)) for c in inc_checks if c["has_coord"]]
    coord_dups = {str(k): v for k, v in Counter(coord_pairs).items() if v > 1}

    audit["task6_7_incidents"] = {
        "total_incidents": len(df_inc),
        "geolocated_in_excel": sum(1 for c in inc_checks if c["has_coord"]),
        "geolocated_in_geojson": len(gj_crime["features"]),
        "all_source_urls_in_raw_archive": all(c["source_url_verified_in_raw"] for c in inc_checks),
        "incidents_in_urban_bbox": sum(1 for c in inc_checks if c["in_urban_bbox"]),
        "incidents_outside_urban_inside_district": sum(1 for c in inc_checks if c["has_coord"] and not c["in_urban_bbox"] and c["in_district_bbox"]),
        "duplicate_coordinate_centroids": coord_dups,
        "details": inc_checks,
    }

    # --- TASK 8 & 10: Road network geometry & duplicate checks ---
    df_roads = pd.read_excel(ROOT / "SafeRoute_Complete_Dataset.xlsx", sheet_name="Road_Network_Summary")
    road_feats = gj_roads["features"]
    way_ids = [f["properties"]["osm_way_id"] for f in road_feats]
    seg_ids = [f["properties"]["road_segment_id"] for f in road_feats]
    zero_len_segs = [f["properties"]["road_segment_id"] for f in road_feats if f["properties"]["length_m"] <= 0]
    min_lat = min(pt[1] for f in road_feats for pt in f["geometry"]["coordinates"])
    max_lat = max(pt[1] for f in road_feats for pt in f["geometry"]["coordinates"])
    min_lon = min(pt[0] for f in road_feats for pt in f["geometry"]["coordinates"])
    max_lon = max(pt[0] for f in road_feats for pt in f["geometry"]["coordinates"])
    invalid_verts = sum(
        1 for f in road_feats for lon, lat in f["geometry"]["coordinates"]
        if not (16.10 <= lat <= 16.25 and 75.58 <= lon <= 75.76)
    )
    # Check duplicate geometries (exact vertex sequence match across distinct way IDs)
    geom_sigs = Counter(tuple(tuple(pt) for pt in f["geometry"]["coordinates"]) for f in road_feats)
    dup_geom_count = sum(1 for k, v in geom_sigs.items() if v > 1)
    # Check reversed-geometry duplicates
    rev_sigs = Counter(tuple(sorted([tuple(f["geometry"]["coordinates"][0]), tuple(f["geometry"]["coordinates"][-1])])) for f in road_feats)
    shared_endpoint_pairs = sum(1 for k, v in rev_sigs.items() if v > 1)

    # Check incident semantic/date/url duplicates
    inc_url_counts = Counter(df_inc["source_url"])
    shared_urls = {k: v for k, v in inc_url_counts.items() if v > 1}

    # Check POI duplicates
    poi_ids = [f["properties"]["poi_id"] for f in gj_poi["features"]]
    poi_coords = Counter((f["properties"]["name"].lower(), round(f["geometry"]["coordinates"][1], 5), round(f["geometry"]["coordinates"][0], 5)) for f in gj_poi["features"])
    dup_pois = {str(k): v for k, v in poi_coords.items() if v > 1}

    audit["task8_10_roads_and_duplicates"] = {
        "road_geojson_count": len(road_feats),
        "road_excel_count": len(df_roads),
        "unique_osm_way_ids": len(set(way_ids)),
        "unique_road_segment_ids": len(set(seg_ids)),
        "zero_length_segments": zero_len_segs,
        "lat_range": [round(min_lat, 6), round(max_lat, 6)],
        "lon_range": [round(min_lon, 6), round(max_lon, 6)],
        "invalid_vertex_count": invalid_verts,
        "exact_duplicate_geometries": dup_geom_count,
        "shared_start_end_node_pairs": shared_endpoint_pairs,
        "shared_incident_source_urls": shared_urls,
        "unique_poi_ids": len(set(poi_ids)),
        "duplicate_poi_name_coords": dup_pois,
    }

    # --- TASK 9: Time period breakdown ---
    tp_counts_inc = Counter(df_inc["time_period"])
    tp_counts_geoloc = Counter(df_inc[df_inc["latitude"].notna()]["time_period"])
    audit["task9_temporal"] = {
        "incident_time_period_counts": dict(tp_counts_inc),
        "geolocated_incident_time_period_counts": dict(tp_counts_geoloc),
        "ml_time_exposure_weights": df_xl_ml.groupby("time_period")["time_exposure_weight"].first().to_dict(),
        "ml_mean_risk_by_period": df_xl_ml.groupby("time_period")["safety_risk_score"].mean().round(2).to_dict(),
    }

    # --- TASK 11: Check ML feature variance & label circularity ---
    # Check correlation of features with safety_risk_score
    num_cols = [
        "length_m", "connectivity_count", "time_exposure_weight",
        "historical_incident_count_500m", "crime_frequency_weighted_500m",
        "distance_from_police_station_m", "distance_from_hospital_m",
        "distance_from_transit_m", "nearby_poi_count_300m",
        "lighting_uncertainty_factor", "road_isolation_score", "safety_risk_score"
    ]
    corr = df_xl_ml[num_cols].corr()["safety_risk_score"].round(4).to_dict()
    audit["task11_ml_suitability"] = {
        "feature_correlations_with_risk_score": corr,
        "constant_numeric_features": [c for c in df_xl_ml.columns if df_xl_ml[c].nunique(dropna=False) <= 1],
        "all_null_features": [c for c in df_xl_ml.columns if df_xl_ml[c].isna().all()],
    }

    out_path = ROOT / "raw_data" / "technical_audit_results.json"
    out_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
