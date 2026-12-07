import json
from pathlib import Path
import openpyxl
import pandas as pd
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_FILES = [
    "SafeRoute_Complete_Dataset.xlsx",
    "SafeRoute_Master_Dataset.csv",
    "SafeRoute_Road_Network.geojson",
    "SafeRoute_Crime_Locations.geojson",
    "SafeRoute_POI.geojson",
    "SafeRoute_Data_Dictionary.xlsx",
    "SafeRoute_Source_Report.pdf",
]


def main():
    print("=== SAFE-ROUTE QUALITY CONTROL AUDIT ===")
    for fn in REQUIRED_FILES:
        p = ROOT / fn
        assert p.exists(), f"Missing deliverable: {fn}"
        sz = p.stat().st_size
        assert sz > 500, f"Empty/too small deliverable: {fn} ({sz} bytes)"
        print(f"[OK] {fn}: {sz:,} bytes")

    # 1. Check CSV
    df_csv = pd.read_csv(ROOT / "SafeRoute_Master_Dataset.csv")
    assert len(df_csv) > 0
    assert (df_csv["is_synthetic"] == False).all(), "Synthetic record leaked into SafeRoute_Master_Dataset.csv!"
    assert df_csv["latitude"].between(16.135, 16.225).all(), "Invalid lat in Master CSV"
    assert df_csv["longitude"].between(75.610, 75.740).all(), "Invalid lon in Master CSV"
    assert df_csv["safety_risk_score"].between(0, 100).all(), "Risk score out of [0,100]"
    assert df_csv["streetlight_numeric_observed"].isna().all(), "Fabricated streetlight numeric detected!"
    print(f"[OK] SafeRoute_Master_Dataset.csv: {len(df_csv)} actual rows, {len(df_csv.columns)} cols, 0 synthetic rows")

    # 2. Check Complete Excel
    xl = pd.ExcelFile(ROOT / "SafeRoute_Complete_Dataset.xlsx")
    print(f"[OK] SafeRoute_Complete_Dataset.xlsx sheets ({len(xl.sheet_names)}): {xl.sheet_names}")
    for sh in xl.sheet_names:
        df_sh = xl.parse(sh)
        assert len(df_sh) > 0, f"Empty sheet: {sh}"
        print(f"     - {sh}: {len(df_sh)} rows x {len(df_sh.columns)} cols")

    df_syn = xl.parse("ML_Pipeline_Synthetic_Test")
    assert (df_syn["is_synthetic"] == True).all() and (df_syn["record_type"] == "SYNTHETIC").all(), "Synthetic label check failed!"
    df_loc = xl.parse("Crime_Local_Incidents")
    geoloc_cnt = df_loc["latitude"].notna().sum()
    dist_cnt = df_loc["latitude"].isna().sum()
    print(f"[OK] Crime_Local_Incidents: {len(df_loc)} total ({geoloc_cnt} geolocated, {dist_cnt} district-unmapped)")

    # 3. Check Data Dictionary
    xl_dd = pd.ExcelFile(ROOT / "SafeRoute_Data_Dictionary.xlsx")
    df_dd = xl_dd.parse("Data_Dictionary")
    print(f"[OK] SafeRoute_Data_Dictionary.xlsx: {len(df_dd)} documented columns across {df_dd['deliverable_or_sheet'].nunique()} sheets")

    # 4. Check GeoJSONs
    for gj_name in ["SafeRoute_Road_Network.geojson", "SafeRoute_POI.geojson", "SafeRoute_Crime_Locations.geojson"]:
        gj = json.loads((ROOT / gj_name).read_text(encoding="utf-8"))
        assert gj.get("type") == "FeatureCollection"
        feats = gj.get("features", [])
        assert len(feats) > 0, f"Zero features in {gj_name}"
        for f in feats:
            g = f["geometry"]
            if g["type"] == "Point":
                lon, lat = g["coordinates"]
                assert 15.7 <= lat <= 16.8 and 74.9 <= lon <= 76.4, f"Out-of-bounds coord in {gj_name}: {lat},{lon}"
            elif g["type"] == "LineString":
                for lon, lat in g["coordinates"]:
                    assert 16.10 <= lat <= 16.25 and 75.58 <= lon <= 75.76, f"Out-of-bounds road vertex in {gj_name}: {lat},{lon}"
        print(f"[OK] {gj_name}: {len(feats)} valid EPSG:4326 features")

    # Check crime GeoJSON has no synthetic or district-unmapped records
    gj_crime = json.loads((ROOT / "SafeRoute_Crime_Locations.geojson").read_text(encoding="utf-8"))
    assert len(gj_crime["features"]) == geoloc_cnt, "GeoJSON crime count mismatch!"

    # 5. Check PDF
    reader = PdfReader(str(ROOT / "SafeRoute_Source_Report.pdf"))
    full_txt = "\n".join(p.extract_text() or "" for p in reader.pages)
    assert len(reader.pages) >= 2 and "SafeRoute" in full_txt and "Vidyagiri Circle" in full_txt
    print(f"[OK] SafeRoute_Source_Report.pdf: {len(reader.pages)} pages, {len(full_txt)} chars extracted")
    print("=== ALL QA CHECKS PASSED ===")


if __name__ == "__main__":
    main()
