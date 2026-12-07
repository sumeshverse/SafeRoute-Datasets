import json
import math
import random
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_OSM = ROOT / "raw_data" / "osm"
RAW_CRIME = ROOT / "raw_data" / "crime"
RETRIEVAL_DATE = "2026-12-06"

# Primary coverage center: Vidyagiri Circle (Engineering College Circle tertiary junction 1151522524 in OSM)
VIDYAGIRI_CIRCLE_LAT = 16.174199
VIDYAGIRI_CIRCLE_LON = 75.659264

# Urban bounding box for geographic consistency validation
URBAN_BBOX = (16.135, 75.610, 16.225, 75.740)
DISTRICT_BBOX = (15.70, 74.90, 16.80, 76.40)

TIME_PERIODS = [
    ("Morning", "06:00-12:00", 0.20),
    ("Afternoon", "12:00-17:00", 0.25),
    ("Evening", "17:00-21:00", 0.55),
    ("Night", "21:00-00:00", 0.85),
    ("Late Night", "00:00-06:00", 1.00),
]


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def in_bbox(lat, lon, bbox):
    return bbox[0] <= lat <= bbox[2] and bbox[1] <= lon <= bbox[3]


def load_osm_raw():
    nodes = {}
    ways = {}
    for xf in sorted(RAW_OSM.glob("osm_tile_*.xml")):
        root = ET.parse(xf).getroot()
        for el in root:
            if el.tag == "node":
                nid = el.attrib["id"]
                lat = float(el.attrib["lat"])
                lon = float(el.attrib["lon"])
                tags = {t.attrib["k"]: t.attrib["v"] for t in el.findall("tag")}
                if nid not in nodes or tags:
                    nodes[nid] = (lat, lon, tags)
            elif el.tag == "way":
                wid = el.attrib["id"]
                nds = [nd.attrib["ref"] for nd in el.findall("nd")]
                tags = {t.attrib["k"]: t.attrib["v"] for t in el.findall("tag")}
                if wid not in ways:
                    ways[wid] = {"nodes": nds, "tags": tags}
    return nodes, ways


def get_sector_centroids(nodes, ways):
    sectors = {}
    for wid, w in ways.items():
        name = w["tags"].get("name", "")
        if name.startswith("Sector ") or name in ("Kaulpet",):
            pts = [nodes[r][:2] for r in w["nodes"] if r in nodes]
            if pts:
                sectors[name] = (
                    sum(p[0] for p in pts) / len(pts),
                    sum(p[1] for p in pts) / len(pts),
                )
    return sectors


def build_police_stations(nodes):
    raw_ps = json.loads((RAW_CRIME / "ksp_bagalkot_police_stations.json").read_text(encoding="utf-8"))
    rows = []
    audit_events = []

    for rec in raw_ps:
        unit = " ".join(str(rec.get("unit_name", "")).split())
        if not unit:
            audit_events.append({
                "audit_id": f"AUD_PS_{rec.get('id')}",
                "dataset": "Police_Stations_Bagalkot",
                "issue_type": "Placeholder / Blank Row Removed",
                "record_ref": f"KSP id={rec.get('id')}, station_id={rec.get('station_id')}",
                "action_taken": "Excluded blank placeholder row with lat=1, lon=1 from output tables.",
            })
            continue

        lat = float(rec.get("latitude", 0) or 0)
        lon = float(rec.get("longitude", 0) or 0)
        addr = " ".join(str(rec.get("station_address", "")).split())
        if addr.lower() == "address":
            addr = "Not Provided in KSP Registry"
        phone = " ".join(str(rec.get("phone", "")).split())
        if phone in ("8888-888888", "888888888"):
            phone = "Not Provided (Placeholder 888888888 in KSP)"

        if lat == 0.0 and lon == 0.0:
            val_status = "INVALID_ZERO_COORDS (0,0) - Excluded from GeoJSON"
            dist_vc = None
            cov_zone = "Invalid_Coordinates"
            audit_events.append({
                "audit_id": f"AUD_PS_{rec.get('id')}",
                "dataset": "Police_Stations_Bagalkot",
                "issue_type": "Invalid Zero Coordinates",
                "record_ref": unit,
                "action_taken": "Retained in Excel audit table with NULL GeoJSON flag; excluded from SafeRoute_POI.geojson.",
            })
        elif unit in ("Bagalkot Town PS", "Bagalkot Women PS") and abs(lat - 16.11725) < 0.001:
            val_status = "FLAGGED_SUSPECT_LEGACY_CENTROID_KSP"
            dist_vc = round(haversine_m(VIDYAGIRI_CIRCLE_LAT, VIDYAGIRI_CIRCLE_LON, lat, lon), 1)
            cov_zone = "District_Audit_Flagged"
            audit_events.append({
                "audit_id": f"AUD_PS_{rec.get('id')}",
                "dataset": "Police_Stations_Bagalkot",
                "issue_type": "Duplicate / Suspect Coordinates in KSP Registry",
                "record_ref": f"{unit} ({lat}, {lon})",
                "action_taken": "Flagged duplicate legacy KSP centroid (~6.3 km S of Bagalkot Town); supplemented with OSM Bagalkot Police Station (16.18125, 75.69180).",
            })
        elif in_bbox(lat, lon, URBAN_BBOX):
            val_status = "VALID_URBAN_BAGALKOTE"
            dist_vc = round(haversine_m(VIDYAGIRI_CIRCLE_LAT, VIDYAGIRI_CIRCLE_LON, lat, lon), 1)
            cov_zone = "Primary_2km" if dist_vc <= 2000 else "Secondary_City"
        elif in_bbox(lat, lon, DISTRICT_BBOX):
            val_status = "VALID_BAGALKOT_DISTRICT_OUTSIDE_CITY"
            dist_vc = round(haversine_m(VIDYAGIRI_CIRCLE_LAT, VIDYAGIRI_CIRCLE_LON, lat, lon), 1)
            cov_zone = "District_Taluk"
        else:
            val_status = "OUT_OF_DISTRICT_BBOX"
            dist_vc = round(haversine_m(VIDYAGIRI_CIRCLE_LAT, VIDYAGIRI_CIRCLE_LON, lat, lon), 1)
            cov_zone = "Invalid_Coordinates"

        rows.append({
            "station_id": f"KSP_PS_{rec.get('station_id')}",
            "station_name": unit,
            "circle_name": " ".join(str(rec.get("circle_name", "")).split()),
            "sub_division_name": " ".join(str(rec.get("sub_division_name", "")).split()),
            "station_address": addr,
            "phone": phone,
            "email": " ".join(str(rec.get("email", "")).split()),
            "latitude": lat if lat != 0 else np.nan,
            "longitude": lon if lon != 0 else np.nan,
            "distance_from_vidyagiri_circle_m": dist_vc,
            "coverage_zone": cov_zone,
            "coordinate_validation_status": val_status,
            "source_name": "Karnataka State Police Official API",
            "source_url": "https://ksp.karnataka.gov.in/myform/ajax/1",
            "retrieval_date": RETRIEVAL_DATE,
        })

    # Add OSM verified Bagalkot Police station node if not duplicated
    for nid, (lat, lon, tags) in nodes.items():
        if tags.get("amenity") == "police":
            dist_vc = round(haversine_m(VIDYAGIRI_CIRCLE_LAT, VIDYAGIRI_CIRCLE_LON, lat, lon), 1)
            rows.append({
                "station_id": f"OSM_NODE_{nid}",
                "station_name": tags.get("name", "Bagalkot Police Station (OSM)"),
                "circle_name": "Bagalkot Town Circle",
                "sub_division_name": "Bagalkot Sub-Division",
                "station_address": "Bagalkote City (OpenStreetMap Mapped)",
                "phone": "",
                "email": "",
                "latitude": lat,
                "longitude": lon,
                "distance_from_vidyagiri_circle_m": dist_vc,
                "coverage_zone": "Primary_2km" if dist_vc <= 2000 else "Secondary_City",
                "coordinate_validation_status": "VALID_URBAN_BAGALKOTE",
                "source_name": "OpenStreetMap",
                "source_url": f"https://www.openstreetmap.org/node/{nid}",
                "retrieval_date": RETRIEVAL_DATE,
            })

    return pd.DataFrame(rows), audit_events


def build_pois(nodes, ways, df_ps):
    pois = []
    seen_coords_names = set()

    # Category mapping for OSM tags
    def classify_osm_poi(tags):
        am = tags.get("amenity", "")
        hw = tags.get("highway", "")
        rw = tags.get("railway", "")
        hc = tags.get("healthcare", "")
        sh = tags.get("shop", "")
        em = tags.get("emergency", "")
        tu = tags.get("tourism", "")

        if am == "police":
            return "Police Station", "Police Station"
        if am in ("hospital", "clinic", "doctors", "blood_bank") or hc in ("hospital", "clinic"):
            op = tags.get("operator:type", "")
            sub = "Government Hospital" if op == "government" or "district hospital" in tags.get("name", "").lower() else (am or hc or "Hospital").replace("_", " ").title()
            return "Hospital / Healthcare", sub
        if am == "pharmacy":
            return "Pharmacy", "Pharmacy"
        if am in ("college", "university"):
            return "College / University", am.title()
        if am == "school":
            return "School", "School"
        if am == "bus_station" or hw == "bus_stop" or tags.get("public_transport") in ("station", "stop_position", "platform"):
            if rw == "halt" or rw == "station":
                return "Railway Station", f"Railway {rw.title()}"
            return "Bus Station / Stop", "Bus Station" if am == "bus_station" else "Bus Stop"
        if rw in ("station", "halt"):
            return "Railway Station", f"Railway {rw.title()}"
        if am == "marketplace" or sh in ("supermarket", "mall", "department_store"):
            return "Market / Shopping Area", (am or sh).replace("_", " ").title()
        if am == "fire_station" or em:
            return "Emergency Facility", (am or em).replace("_", " ").title()
        if am in ("bank", "atm", "fuel"):
            return "Public Service / Commercial", am.upper() if am == "atm" else am.title()
        if tu == "hostel" and "college" in tags.get("name", "").lower():
            return "College Hostel", "Student Hostel"
        return None, None

    def add_poi(pid, name, cat, subcat, lat, lon, tags, src, url):
        if not in_bbox(lat, lon, DISTRICT_BBOX):
            return
        clean_name = " ".join(str(name).split()) if name else f"Unnamed {subcat}"
        dedup_key = (clean_name.lower(), round(lat, 4), round(lon, 4), cat)
        if dedup_key in seen_coords_names:
            return
        seen_coords_names.add(dedup_key)
        dist_vc = round(haversine_m(VIDYAGIRI_CIRCLE_LAT, VIDYAGIRI_CIRCLE_LON, lat, lon), 1)
        if dist_vc <= 1000:
            zone = "Primary_1km"
        elif dist_vc <= 2000:
            zone = "Primary_2km"
        elif in_bbox(lat, lon, URBAN_BBOX):
            zone = "Secondary_City"
        else:
            zone = "District_Taluk"

        locality = tags.get("addr:full") or tags.get("addr:suburb") or ("Vidyagiri" if dist_vc <= 1200 else "Bagalkote")
        pois.append({
            "poi_id": pid,
            "name": clean_name,
            "poi_category": cat,
            "poi_subcategory": subcat,
            "locality": " ".join(str(locality).split())[:120],
            "latitude": round(lat, 7),
            "longitude": round(lon, 7),
            "distance_from_vidyagiri_circle_m": dist_vc,
            "coverage_zone": zone,
            "operator_type": tags.get("operator:type", "Unknown"),
            "opening_hours": tags.get("opening_hours", "Not Specified in OSM"),
            "phone": tags.get("contact:phone") or tags.get("contact:mobile") or "",
            "coordinate_validation_status": "VALID_URBAN" if in_bbox(lat, lon, URBAN_BBOX) else "VALID_DISTRICT",
            "source_name": src,
            "source_url": url,
            "retrieval_date": RETRIEVAL_DATE,
        })

    # 1. Add validated KSP police stations (excluding 0,0)
    for _, ps in df_ps.iterrows():
        if pd.isna(ps["latitude"]) or pd.isna(ps["longitude"]):
            continue
        if ps["station_id"].startswith("OSM_"):
            continue
        pois.append({
            "poi_id": ps["station_id"],
            "name": ps["station_name"],
            "poi_category": "Police Station",
            "poi_subcategory": "KSP Police Station",
            "locality": ps["station_address"],
            "latitude": round(float(ps["latitude"]), 7),
            "longitude": round(float(ps["longitude"]), 7),
            "distance_from_vidyagiri_circle_m": ps["distance_from_vidyagiri_circle_m"],
            "coverage_zone": ps["coverage_zone"],
            "operator_type": "government",
            "opening_hours": "24/7",
            "phone": ps["phone"],
            "coordinate_validation_status": ps["coordinate_validation_status"],
            "source_name": ps["source_name"],
            "source_url": ps["source_url"],
            "retrieval_date": RETRIEVAL_DATE,
        })

    # 2. Add OSM nodes
    for nid, (lat, lon, tags) in nodes.items():
        if not tags:
            continue
        cat, subcat = classify_osm_poi(tags)
        if cat:
            add_poi(
                f"OSM_NODE_{nid}",
                tags.get("name", ""),
                cat,
                subcat,
                lat,
                lon,
                tags,
                "OpenStreetMap",
                f"https://www.openstreetmap.org/node/{nid}",
            )

    # 3. Add OSM ways (centroids)
    for wid, w in ways.items():
        tags = w["tags"]
        if not tags:
            continue
        cat, subcat = classify_osm_poi(tags)
        if cat:
            pts = [nodes[r][:2] for r in w["nodes"] if r in nodes]
            if pts:
                clat = sum(p[0] for p in pts) / len(pts)
                clon = sum(p[1] for p in pts) / len(pts)
                add_poi(
                    f"OSM_WAY_{wid}",
                    tags.get("name", ""),
                    cat,
                    subcat,
                    clat,
                    clon,
                    tags,
                    "OpenStreetMap",
                    f"https://www.openstreetmap.org/way/{wid}",
                )

    df_poi = pd.DataFrame(pois).sort_values(["distance_from_vidyagiri_circle_m", "poi_category"]).reset_index(drop=True)
    return df_poi


def build_local_incidents(sectors):
    sec26 = sectors.get("Sector 26", (16.1610, 75.6615))
    sec52 = sectors.get("Sector 52", (16.1535, 75.6540))
    # Verified OSM landmark/locality coordinates:
    # Vidyagiri Circle junction: 16.174199, 75.659264
    # District Hospital Blood Bank / Campus (Navanagar): 16.165288, 75.660343
    # Navanagara suburb node: 16.161593, 75.654414
    # Old Bagalkot (Kaulpet / Makkah Masjid / Station Road area): 16.185976, 75.696820
    # Gaddanakeri village/cross node in OSM: 16.183917, 75.623387
    # Kerur PS (KSP): 16.014800, 75.547660
    # Hungunda PS (KSP): 16.066700, 76.060360

    records = [
        {
            "crime_id": "BGK_MEDIA_2026_001",
            "crime_category": "Public Disorder / Physical Clash",
            "crime_subtype": "Crowd Altercation & Police Lathi-Charge during Janmashtami Procession",
            "incident_date": "2026-09-06",
            "incident_time": "Night (Exact Hour Not Reported)",
            "time_period": "Night",
            "district": "Bagalkote",
            "city": "Bagalkote",
            "locality": "Vidyagiri Engineering College Circle",
            "police_station": "Navanagara PS",
            "latitude": 16.174199,
            "longitude": 75.659264,
            "spatial_granularity": "Landmark-Level",
            "coordinate_source": "OSM Junction 1151522524 (Vidyagiri Circle)",
            "severity_weight": 0.60,
            "source_url": "https://www.siasat.com/janmashtami-celebration-turns-chaotic-in-bagalkot-3537713/",
            "source_name": "Siasat Daily",
            "source_publication_date": "2026-09-07",
            "verification_status": "Media-Reported (Police Action Confirmed)",
            "anonymized_summary": "Physical clash erupted between two youth groups over stage singing during a Janmashtami curd-pot event near Vidyagiri Engineering College Circle at night; police intervened and used mild lathi-charge to disperse the crowd.",
        },
        {
            "crime_id": "BGK_MEDIA_2026_002",
            "crime_category": "Sexual Assault / Crime Against Women",
            "crime_subtype": "Sexual Assault inside Government Hospital Premises (BNS Sec 64)",
            "incident_date": "2026-05-04",
            "incident_time": "00:00-02:00 IST",
            "time_period": "Late Night",
            "district": "Bagalkote",
            "city": "Bagalkote",
            "locality": "Bagalkot District Hospital, Navanagar",
            "police_station": "Bagalkot Women PS",
            "latitude": 16.165288,
            "longitude": 75.660343,
            "spatial_granularity": "Landmark-Level",
            "coordinate_source": "OSM Node 6896421397 (District Hospital Campus)",
            "severity_weight": 1.00,
            "source_url": "https://salarnews.in/state-news/details/48923",
            "source_name": "Salar News",
            "source_publication_date": "2026-05-07",
            "verification_status": "Media-Reported (FIR Registered at Women PS)",
            "anonymized_summary": "34-year-old woman attendant staying at Bagalkot District Hospital was allegedly dragged into a washroom and sexually assaulted between midnight and 2 AM by an outsourced Group-D staff member; FIR registered at Bagalkot Women PS under BNS Sec 64, 127(2), 351(2), 352.",
        },
        {
            "crime_id": "BGK_MEDIA_2025_001",
            "crime_category": "Kidnapping / Abduction",
            "crime_subtype": "Newborn Infant Abduction from Hospital Ward",
            "incident_date": "2025-06-14",
            "incident_time": "04:00 IST",
            "time_period": "Late Night",
            "district": "Bagalkote",
            "city": "Bagalkote",
            "locality": "Bagalkot District Hospital, Navanagar",
            "police_station": "Navanagara PS",
            "latitude": 16.165288,
            "longitude": 75.660343,
            "spatial_granularity": "Landmark-Level",
            "coordinate_source": "OSM Node 6896421397 (District Hospital Campus)",
            "severity_weight": 0.90,
            "source_url": "https://www.newindianexpress.com/thesundaystandard/2025/Jun/15/newborn-stolen-from-bagalkot-district-hospital-in-karnataka",
            "source_name": "The New Indian Express",
            "source_publication_date": "2025-06-15",
            "verification_status": "Media-Reported (Police Investigation Confirmed)",
            "anonymized_summary": "Unidentified woman posing as a nurse abducted a newborn infant around 4 AM from Bagalkot District Hospital ward; police teams led by Additional SP launched tracking operation.",
        },
        {
            "crime_id": "BGK_MEDIA_2026_003",
            "crime_category": "Burglary / Theft",
            "crime_subtype": "Commercial Jewellery Shop Burglary (Gas Cutter Break-in)",
            "incident_date": "2026-11-06",
            "incident_time": "02:00-04:00 IST",
            "time_period": "Late Night",
            "district": "Bagalkote",
            "city": "Bagalkote",
            "locality": "Sector 26, Navanagar",
            "police_station": "Navanagara PS",
            "latitude": round(sec26[0], 6),
            "longitude": round(sec26[1], 6),
            "spatial_granularity": "Locality-Level (Sector Centroid)",
            "coordinate_source": "OSM Way 252055094 (Sector 26 Centroid)",
            "severity_weight": 0.65,
            "source_url": "https://english.varthabharati.in/karnataka/masked-gang-breaks-into-bagalkot-jewellery-shop-steals-silver-ornaments-worth-rs-2-crore-2288768",
            "source_name": "Vartha Bharati",
            "source_publication_date": "2026-11-06",
            "verification_status": "Media-Reported (Police Investigation Confirmed)",
            "anonymized_summary": "Three masked men broke into Om Jewellers in Sector 26, Navanagar between 2 AM and 4 AM using a gas cutter and stole ~100 kg of silver ornaments (~Rs 2 crore); Navanagar PS and forensic teams investigating CCTV.",
        },
        {
            "crime_id": "BGK_MEDIA_2025_002",
            "crime_category": "Robbery / Chain Snatching",
            "crime_subtype": "Motorcycle-Borne Gold Chain Snatching",
            "incident_date": "2025-08-01",
            "incident_time": "Broad Daylight (Exact Hour Not Reported)",
            "time_period": "Daytime (Unspecified)",
            "district": "Bagalkote",
            "city": "Bagalkote",
            "locality": "Sector 52, Navanagar",
            "police_station": "Navanagara PS",
            "latitude": round(sec52[0], 6),
            "longitude": round(sec52[1], 6),
            "spatial_granularity": "Locality-Level (Sector Centroid)",
            "coordinate_source": "OSM Way 252055102 (Sector 52 Centroid)",
            "severity_weight": 0.85,
            "source_url": "https://www.youtube.com/watch?v=DPkIg0L3gpk&vl=en-IN",
            "source_name": "Regional Video News Report (CCTV)",
            "source_publication_date": "2025-08-01",
            "verification_status": "Media-Reported (Police Complaint Filed)",
            "anonymized_summary": "Woman sweeping outside her residence in Sector 52, Navanagar had her gold chain snatched in broad daylight by a bike-borne assailant; caught on CCTV and complaint registered at Navanagara PS.",
        },
        {
            "crime_id": "BGK_MEDIA_2025_003",
            "crime_category": "Assault / Child Abuse",
            "crime_subtype": "Physical Assault on Minor Inmate at Residential School (JJ Act / SC-ST Act)",
            "incident_date": "2025-12-20",
            "incident_time": "Not Reported by Source",
            "time_period": "Time Not Specified",
            "district": "Bagalkote",
            "city": "Bagalkote",
            "locality": "Navanagar",
            "police_station": "Navanagara PS",
            "latitude": 16.161593,
            "longitude": 75.654414,
            "spatial_granularity": "Locality-Level (Suburb Centroid)",
            "coordinate_source": "OSM Node 2122130786 (Navanagara Suburb)",
            "severity_weight": 0.80,
            "source_url": "https://www.thehindu.com/news/national/karnataka/bagalkot-teacher-couple-among-others-arrested/article70422559.ece",
            "source_name": "The Hindu",
            "source_publication_date": "2025-12-21",
            "verification_status": "Media-Reported (FIR & Arrests Confirmed)",
            "anonymized_summary": "Four persons including a teacher-couple arrested for assaulting a 16-year-old mentally challenged inmate at a residential school in Navanagar under Juvenile Justice Act and SC/ST PoA Act.",
        },
        {
            "crime_id": "BGK_MEDIA_2026_004",
            "crime_category": "Public Disorder / Riots",
            "crime_subtype": "Stone-Pelting at Shivaji Jayanti Procession & Sec 163 BNSS Prohibitory Orders",
            "incident_date": "2026-02-19",
            "incident_time": "Evening / Night (Exact Hour Not Reported)",
            "time_period": "Night",
            "district": "Bagalkote",
            "city": "Bagalkote",
            "locality": "Old Bagalkot (Pankha Masjid Area); Sec 163 BNSS extended to Navanagar & Vidyagiri",
            "police_station": "Bagalkot Town PS",
            "latitude": 16.185976,
            "longitude": 75.696820,
            "spatial_granularity": "Locality-Level (Old City Area)",
            "coordinate_source": "OSM Node 8196833517 / Kaulpet Old Town Area",
            "severity_weight": 0.70,
            "source_url": "https://www.thenewsminute.com/karnataka/karnataka-lathicharge-in-bagalkot-a-day-after-stones-thrown-at-shivaji-procession",
            "source_name": "The News Minute / New Indian Express / Hindustan Times",
            "source_publication_date": "2026-02-20",
            "verification_status": "Media-Reported (8 Arrests & Sec 163 BNSS Confirmed)",
            "anonymized_summary": "Stones pelted during Shivaji Jayanti procession in Old Bagalkot injuring two including the SP; 8 arrested and Section 163 BNSS prohibitory orders imposed across Old Bagalkot, Navanagar, and Vidyagiri until Feb 24.",
        },
        {
            "crime_id": "BGK_MEDIA_2026_005",
            "crime_category": "Public Disorder / Riots",
            "crime_subtype": "Recurrent Stone-Pelting on Shops & Police Lathi-Charge",
            "incident_date": "2026-02-20",
            "incident_time": "Not Reported by Source",
            "time_period": "Time Not Specified",
            "district": "Bagalkote",
            "city": "Bagalkote",
            "locality": "Old Bagalkot City",
            "police_station": "Bagalkot Town PS",
            "latitude": 16.185000,
            "longitude": 75.696000,
            "spatial_granularity": "Locality-Level (Old City Area)",
            "coordinate_source": "Old Bagalkot / Kaulpet Commercial Core (OSM)",
            "severity_weight": 0.65,
            "source_url": "https://www.thenewsminute.com/karnataka/karnataka-lathicharge-in-bagalkot-a-day-after-stones-thrown-at-shivaji-procession",
            "source_name": "The News Minute",
            "source_publication_date": "2026-02-20",
            "verification_status": "Media-Reported (Police Intervention Confirmed)",
            "anonymized_summary": "Despite prohibitory orders, a group pelted stones targeting meat/butcher shops in Bagalkot city on Feb 20, prompting police lathi-charge to restore order.",
        },
        {
            "crime_id": "BGK_MEDIA_2026_006",
            "crime_category": "Murder / Violent Crime",
            "crime_subtype": "Fatal Assault with Deadly Weapons",
            "incident_date": "2026-03-28",
            "incident_time": "Not Reported by Source",
            "time_period": "Time Not Specified",
            "district": "Bagalkote",
            "city": "Bagalkote",
            "locality": "Gaddanakeri Cross",
            "police_station": "Bagalkot Rural PS / Kaladagi PS",
            "latitude": 16.183917,
            "longitude": 75.623387,
            "spatial_granularity": "Locality-Level (Gaddanakeri Node)",
            "coordinate_source": "OSM Node 768166114 (Gaddanakeri)",
            "severity_weight": 0.90,
            "source_url": "https://timesofindia.indiatimes.com/city/hubballi/congress-functionary-brutally-murdered-near-bagalkot/articleshow/129869207.cms",
            "source_name": "The Times of India",
            "source_publication_date": "2026-03-28",
            "verification_status": "Media-Reported (Police Case Confirmed)",
            "anonymized_summary": "45-year-old local public representative murdered using deadly weapons near Gaddanakeri Cross on the outskirts of Bagalkote; police investigating business rivalry.",
        },
        {
            "crime_id": "BGK_MEDIA_2026_007",
            "crime_category": "Murder / Violent Assault",
            "crime_subtype": "Fatal Assault on Eatery Owner at Night",
            "incident_date": "2026-09-17",
            "incident_time": "Night (Exact Hour Not Reported)",
            "time_period": "Night",
            "district": "Bagalkote",
            "city": "Bagalkote",
            "locality": "Gaddanakeri Cross",
            "police_station": "Kaladagi PS",
            "latitude": 16.183917,
            "longitude": 75.623387,
            "spatial_granularity": "Locality-Level (Gaddanakeri Node)",
            "coordinate_source": "OSM Node 768166114 (Gaddanakeri)",
            "severity_weight": 0.90,
            "source_url": "https://publictv.in/crime-news-dhaba-owner-dies-after-assault-by-parappana-agrahara-jail-warder-in-bakalkote/",
            "source_name": "Public TV Kannada",
            "source_publication_date": "2026-09-24",
            "verification_status": "Media-Reported (Arrest Confirmed)",
            "anonymized_summary": "58-year-old dhaba owner near Gaddanakeri Cross fatally assaulted on the night of Sept 17 over a food service dispute and succumbed on Sept 24; Kaladagi PS arrested the accused.",
        },
        {
            "crime_id": "BGK_MEDIA_2025_004",
            "crime_category": "Domestic Violence / Abetment",
            "crime_subtype": "Alleged Domestic Torture and Violent Assault Leading to Death",
            "incident_date": "2025-10-23",
            "incident_time": "Not Reported by Source",
            "time_period": "Time Not Specified",
            "district": "Bagalkote",
            "city": "Kerur",
            "locality": "Kerur Town",
            "police_station": "Kerur PS",
            "latitude": 16.014800,
            "longitude": 75.547660,
            "spatial_granularity": "Town-Level (Police Station Coordinate)",
            "coordinate_source": "KSP Official Coordinate (Kerur PS)",
            "severity_weight": 0.85,
            "source_url": "https://www.thehindu.com/news/national/karnataka/woman-her-son-found-dead-in-bagalkot/article70193509.ece",
            "source_name": "The Hindu",
            "source_publication_date": "2025-10-23",
            "verification_status": "Media-Reported (Police Case Registered)",
            "anonymized_summary": "21-year-old woman and 3-year-old child found dead in Kerur town, Bagalkote district; family filed police complaint alleging continuous violent assault and domestic torture.",
        },
        {
            "crime_id": "BGK_MEDIA_2026_008",
            "crime_category": "Sexual Harassment / Crime Against Women",
            "crime_subtype": "Sexual Harassment of Mentally Ill Woman near Highway",
            "incident_date": "2026-01-11",
            "incident_time": "Not Reported by Source",
            "time_period": "Time Not Specified",
            "district": "Bagalkote",
            "city": "Hungund",
            "locality": "Sangam Cross (National Highway), Hungund Taluk",
            "police_station": "Hungunda PS",
            "latitude": 16.066700,
            "longitude": 76.060360,
            "spatial_granularity": "Taluk/Town-Level (Police Station Coordinate)",
            "coordinate_source": "KSP Official Coordinate (Hungunda PS)",
            "severity_weight": 0.95,
            "source_url": "https://timesofindia.indiatimes.com/city/hubballi/mentally-ill-dalit-woman-sexually-harassed/articleshow/126468426.cms",
            "source_name": "The Times of India",
            "source_publication_date": "2026-01-11",
            "verification_status": "Media-Reported (FIR & CCTV Probe Confirmed)",
            "anonymized_summary": "40-year-old mentally ill Dalit woman reportedly sexually harassed and abandoned near National Highway at Sangam Cross; Hungunda PS registered case and launched CCTV investigation.",
        },
        {
            "crime_id": "BGK_MEDIA_2025_005",
            "crime_category": "Sexual Assault / POCSO",
            "crime_subtype": "Sexual Assault on Minor (POCSO Act)",
            "incident_date": "2025-06-15",
            "incident_time": "Not Reported by Source",
            "time_period": "Time Not Specified",
            "district": "Bagalkote",
            "city": "District-Wide (Village Not Named)",
            "locality": "Unnamed Village, Bagalkot District",
            "police_station": "Bagalkot Women PS",
            "latitude": np.nan,
            "longitude": np.nan,
            "spatial_granularity": "District-Level (Not Geolocated)",
            "coordinate_source": "Excluded from GeoJSON (Village Unnamed)",
            "severity_weight": 1.00,
            "source_url": "https://www.thehindu.com/news/national/karnataka/bagalkot-teacher-arrested-in-pocso-act-case/article69698400.ece",
            "source_name": "The Hindu",
            "source_publication_date": "2025-06-16",
            "verification_status": "Media-Reported (Arrest Confirmed)",
            "anonymized_summary": "35-year-old government school cluster resource person arrested by Bagalkot Women PS under POCSO Act for repeated sexual assault of a minor in a Bagalkote district village.",
        },
        {
            "crime_id": "BGK_MEDIA_2025_006",
            "crime_category": "Sexual Assault / POCSO",
            "crime_subtype": "POCSO Case Involving Residential School Minor",
            "incident_date": "2025-06-01",
            "incident_time": "Not Reported by Source",
            "time_period": "Time Not Specified",
            "district": "Bagalkote",
            "city": "District-Wide (Location Not Named)",
            "locality": "Unnamed Residential School, Bagalkot District",
            "police_station": "Bagalkot District Police",
            "latitude": np.nan,
            "longitude": np.nan,
            "spatial_granularity": "District-Level (Not Geolocated)",
            "coordinate_source": "Excluded from GeoJSON (Location Unnamed)",
            "severity_weight": 1.00,
            "source_url": "https://www.thehindu.com/news/national/karnataka/pocso-case-against-minor-boy-in-bagalkot-district-of-karnataka/article69998622.ece",
            "source_name": "The Hindu",
            "source_publication_date": "2025-09-01",
            "verification_status": "Media-Reported (POCSO Case Booked)",
            "anonymized_summary": "Bagalkote police registered a POCSO Act case concerning a 16-year-old residential school student; KSCPCR directed Child Welfare Committee care.",
        },
        {
            "crime_id": "BGK_MEDIA_2026_009",
            "crime_category": "Burglary / Theft",
            "crime_subtype": "Inter-District House Burglary Gang Arrest",
            "incident_date": "2026-01-26",
            "incident_time": "Not Reported by Source",
            "time_period": "Time Not Specified",
            "district": "Bagalkote",
            "city": "District-Wide",
            "locality": "Multiple Localities, Bagalkot District",
            "police_station": "Bagalkot District Police",
            "latitude": np.nan,
            "longitude": np.nan,
            "spatial_granularity": "District-Level (Not Geolocated)",
            "coordinate_source": "Excluded from GeoJSON (District-Wide)",
            "severity_weight": 0.65,
            "source_url": "https://timesofindia.indiatimes.com/city/hubballi/five-burglars-arrested-in-bagalkot/articleshow/127564976.cms",
            "source_name": "The Times of India",
            "source_publication_date": "2026-01-26",
            "verification_status": "Media-Reported (Arrests Confirmed)",
            "anonymized_summary": "Bagalkot district police arrested a five-member burglary gang linked to multiple residential thefts across Bagalkote and neighbouring districts.",
        },
        {
            "crime_id": "BGK_MEDIA_2024_001",
            "crime_category": "Murder / Arson",
            "crime_subtype": "Triple Murder by Shed Arson over Property/Superstition Dispute",
            "incident_date": "2024-07-16",
            "incident_time": "Not Reported by Source",
            "time_period": "Time Not Specified",
            "district": "Bagalkote",
            "city": "District-Wide",
            "locality": "Bagalkot District (Village Not Named)",
            "police_station": "Bagalkot District Police",
            "latitude": np.nan,
            "longitude": np.nan,
            "spatial_granularity": "District-Level (Not Geolocated)",
            "coordinate_source": "Excluded from GeoJSON (Village Unnamed)",
            "severity_weight": 0.90,
            "source_url": "https://www.thehindu.com/news/national/karnataka/three-arrested-for-killing-three-in-bagalkot/article68432860.ece",
            "source_name": "The Hindu",
            "source_publication_date": "2024-07-22",
            "verification_status": "Media-Reported (3 Arrests Confirmed)",
            "anonymized_summary": "Bagalkot police arrested three individuals for setting fire to a shed on July 16 over a property and black-magic dispute, killing three family members (including two women).",
        },
        {
            "crime_id": "BGK_MEDIA_2026_010",
            "crime_category": "Special & Local Laws (PCPNDT)",
            "crime_subtype": "Illegal Sex-Determination & Foeticide Racket Bust",
            "incident_date": "2026-10-07",
            "incident_time": "Not Reported by Source",
            "time_period": "Time Not Specified",
            "district": "Bagalkote",
            "city": "District-Border",
            "locality": "Bagalkot-Maharashtra Border Area",
            "police_station": "Bagalkot District Authorities",
            "latitude": np.nan,
            "longitude": np.nan,
            "spatial_granularity": "District-Level (Not Geolocated)",
            "coordinate_source": "Excluded from GeoJSON (Border Area Unnamed)",
            "severity_weight": 0.70,
            "source_url": "https://timesofindia.indiatimes.com/city/hubballi/women-officials-go-undercover-bust-sex-test-racket-in-bagalkot/articleshow/134754061.cms",
            "source_name": "The Times of India",
            "source_publication_date": "2026-10-07",
            "verification_status": "Media-Reported (Official Undercover Operation)",
            "anonymized_summary": "Women health and revenue officials busted an illegal sex-determination racket operating along the Bagalkote-Maharashtra border and seized portable scanning equipment.",
        },
    ]
    return pd.DataFrame(records)


def build_annual_trends():
    # Combine 2014 NCRB baseline + KSP 2023-2026 YTD
    rows = []
    gh_df = pd.read_csv(RAW_CRIME / "github_indian_crime_data.csv")
    bgk_2014 = gh_df[(gh_df["District"].str.lower() == "bagalkot") & (gh_df["States/UTs"].str.lower() == "karnataka")]
    for _, r in bgk_2014.iterrows():
        rows.append({
            "year": int(r["Year"]),
            "period_covered": "Full Year (Jan-Dec)",
            "source_agency": "NCRB (via Indian-Crime-Data GitHub Mirror)",
            "source_url": "https://github.com/navneet-nmk/Indian-Crime-Data/blob/master/crime_data.csv",
            "spatial_granularity": "District-Level (Bagalkot)",
            "total_ipc_bns": int(r["Total Cognizable IPC crimes"]),
            "total_sll": np.nan,
            "murder": int(r["Murder"]),
            "attempt_to_murder": int(r["Attempt to commit Murder"]),
            "rape": int(r["Rape"]),
            "molestation_outraging_modesty": int(r["Assault on Women with intent to outrage her Modesty"]),
            "cruelty_by_husband": int(r["Cruelty by Husband or his Relatives"]),
            "dowry_deaths": int(r["Dowry Deaths"]),
            "kidnapping_abduction": int(r["Kidnapping & Abduction_Total"]),
            "robbery": int(r["Robbery"]),
            "dacoity": int(r["Dacoity"]),
            "theft": int(r["Theft"]),
            "riots": int(r["Riots"]),
            "pocso_rape": np.nan,
            "pocso_others": np.nan,
            "cyber_crime": np.nan,
        })

    ytd = pd.read_csv(RAW_CRIME / "ksp_bagalkot_annual_ytd.csv")
    # Pick latest available YTD snapshot per year (Nov 2023, Dec 2024, Dec 2025, Oct 2026)
    for yr in sorted(ytd["year"].unique()):
        sub = ytd[ytd["year"] == yr].sort_values("through_month")
        r = sub.iloc[-1]
        tm = int(r["through_month"])
        period = "Full Year (Jan-Dec)" if tm == 12 else f"Partial YTD (Jan-Month {tm})"
        rows.append({
            "year": int(yr),
            "period_covered": period,
            "source_agency": "Karnataka State Police (SCRB Monthly Crime Review)",
            "source_url": r["source_url"],
            "spatial_granularity": "District-Level (Bagalkot)",
            "total_ipc_bns": int(r["IPC_BNS_YTD"]) if pd.notna(r.get("IPC_BNS_YTD")) else np.nan,
            "total_sll": int(r["SLL_YTD"]) if pd.notna(r.get("SLL_YTD")) else np.nan,
            "murder": int(r["MURDER"]) if pd.notna(r.get("MURDER")) else np.nan,
            "attempt_to_murder": int(r["ATTEMPT_TO_MURDER"]) if pd.notna(r.get("ATTEMPT_TO_MURDER")) else np.nan,
            "rape": int(r["RAPE"]) if pd.notna(r.get("RAPE")) else np.nan,
            "molestation_outraging_modesty": int(r["MOLESTATION_OUTRAGING_MODESTY"]) if pd.notna(r.get("MOLESTATION_OUTRAGING_MODESTY")) else np.nan,
            "cruelty_by_husband": int(r["CRUELTY_BY_HUSBAND"]) if pd.notna(r.get("CRUELTY_BY_HUSBAND")) else np.nan,
            "dowry_deaths": int(r["DOWRY_DEATHS"]) if pd.notna(r.get("DOWRY_DEATHS")) else np.nan,
            "kidnapping_abduction": np.nan,
            "robbery": int(r["ROBBERY"]) if pd.notna(r.get("ROBBERY")) else np.nan,
            "dacoity": int(r["DACOITY"]) if pd.notna(r.get("DACOITY")) else np.nan,
            "theft": int(r["THEFT"]) if pd.notna(r.get("THEFT")) else np.nan,
            "riots": int(r["RIOTS"]) if pd.notna(r.get("RIOTS")) else np.nan,
            "pocso_rape": int(r["POCSO_RAPE"]) if pd.notna(r.get("POCSO_RAPE")) else np.nan,
            "pocso_others": int(r["POCSO_OTHERS"]) if pd.notna(r.get("POCSO_OTHERS")) else np.nan,
            "cyber_crime": int(r["CYBER_CRIME"]) if pd.notna(r.get("CYBER_CRIME")) else np.nan,
        })
    return pd.DataFrame(rows)


def classify_road_hierarchy(hw_type):
    if hw_type in ("trunk", "primary", "trunk_link", "primary_link"):
        return "Main Road"
    if hw_type in ("secondary", "tertiary", "secondary_link", "tertiary_link"):
        return "Secondary Road"
    if hw_type in ("residential", "living_street"):
        return "Residential Street"
    if hw_type in ("unclassified", "service"):
        return "Local / Service Road"
    return "Isolated / Pedestrian Path"


def base_isolation_by_type(hw_type):
    if hw_type in ("path", "footway", "track", "cycleway", "steps"):
        return 0.90
    if hw_type == "service":
        return 0.70
    if hw_type == "unclassified":
        return 0.55
    if hw_type == "residential":
        return 0.45
    if hw_type == "living_street":
        return 0.40
    if hw_type in ("tertiary", "secondary"):
        return 0.25
    return 0.15


def build_road_network_and_ml(nodes, ways, df_poi, df_incidents, df_ksp_m):
    hw_ways = {wid: w for wid, w in ways.items() if "highway" in w["tags"]}

    # Node degree for intersection / connectivity analysis
    node_degree = Counter()
    for wid, w in hw_ways.items():
        for nid in set(w["nodes"]):
            node_degree[nid] += 1

    # Prepare spatial lookup arrays for POIs and geolocated incidents
    urban_police = df_poi[(df_poi["poi_category"] == "Police Station") & (df_poi["coordinate_validation_status"].isin(["VALID_URBAN", "VALID_URBAN_BAGALKOTE"]))]
    hospitals = df_poi[df_poi["poi_category"] == "Hospital / Healthcare"]
    transit = df_poi[df_poi["poi_category"].isin(["Bus Station / Stop", "Railway Station"])]
    active_pois = df_poi[df_poi["poi_category"].isin([
        "College / University", "School", "Hospital / Healthcare",
        "Bus Station / Stop", "Railway Station", "Market / Shopping Area",
        "Public Service / Commercial", "Police Station"
    ])]

    geoloc_inc = df_incidents[df_incidents["latitude"].notna() & df_incidents["longitude"].notna()].copy()

    # District context baselines from KSP 2024-2026 monthly data
    recent_ksp = df_ksp_m[df_ksp_m["year"] >= 2024]
    dist_avg_ipc = round(float(recent_ksp["IPC_BNS_MONTH"].dropna().mean()), 2)
    dist_avg_molest = round(float(recent_ksp["MOLESTATION_OUTRAGING_MODESTY"].dropna().mean()), 2)
    dist_avg_rape = round(float(recent_ksp["RAPE"].dropna().mean()), 2)
    dist_avg_theft = round(float(recent_ksp["THEFT"].dropna().mean()), 2)

    road_features = []
    road_rows = []
    env_rows = []
    ml_rows = []

    for wid, w in hw_ways.items():
        tags = w["tags"]
        nds = [r for r in w["nodes"] if r in nodes]
        if len(nds) < 2:
            continue
        coords_latlon = [(nodes[r][0], nodes[r][1]) for r in nds]
        coords_geojson = [[round(nodes[r][1], 7), round(nodes[r][0], 7)] for r in nds]

        seg_len = sum(
            haversine_m(coords_latlon[k][0], coords_latlon[k][1], coords_latlon[k + 1][0], coords_latlon[k + 1][1])
            for k in range(len(coords_latlon) - 1)
        )
        clat = sum(p[0] for p in coords_latlon) / len(coords_latlon)
        clon = sum(p[1] for p in coords_latlon) / len(coords_latlon)
        if not in_bbox(clat, clon, URBAN_BBOX):
            continue

        hw_type = tags["highway"]
        hierarchy = classify_road_hierarchy(hw_type)
        raw_name = " ".join(str(tags.get("name", "")).split())
        road_name = raw_name if raw_name else f"Unnamed {hw_type.replace('_', ' ').title()} Road"
        is_named = bool(raw_name)

        deg_start = node_degree[nds[0]]
        deg_end = node_degree[nds[-1]]
        intersections_along = sum(1 for r in set(nds) if node_degree[r] >= 3)
        connectivity_count = max(0, deg_start - 1) + max(0, deg_end - 1)

        dist_vc = round(haversine_m(VIDYAGIRI_CIRCLE_LAT, VIDYAGIRI_CIRCLE_LON, clat, clon), 1)
        if dist_vc <= 1000:
            cov_zone = "Primary_1km"
        elif dist_vc <= 2000:
            cov_zone = "Primary_2km"
        else:
            cov_zone = "Secondary_City"

        # Nearest emergency / transit distances
        d_pol_list = [(haversine_m(clat, clon, r["latitude"], r["longitude"]), r["name"]) for _, r in urban_police.iterrows()]
        d_pol, nearest_pol = min(d_pol_list, key=lambda x: x[0]) if d_pol_list else (np.nan, "Unknown")

        d_hosp_list = [(haversine_m(clat, clon, r["latitude"], r["longitude"]), r["name"]) for _, r in hospitals.iterrows()]
        d_hosp, nearest_hosp = min(d_hosp_list, key=lambda x: x[0]) if d_hosp_list else (np.nan, "Unknown")

        d_tr_list = [(haversine_m(clat, clon, r["latitude"], r["longitude"]), r["name"]) for _, r in transit.iterrows()]
        d_tr, nearest_tr = min(d_tr_list, key=lambda x: x[0]) if d_tr_list else (np.nan, "Unknown")

        # Count active POIs within 300m
        poi_300m = sum(
            1 for _, r in active_pois.iterrows()
            if abs(r["latitude"] - clat) < 0.004 and abs(r["longitude"] - clon) < 0.004
            and haversine_m(clat, clon, r["latitude"], r["longitude"]) <= 300.0
        )

        # Isolation score (structural OSM)
        iso_base = base_isolation_by_type(hw_type)
        if connectivity_count <= 1:
            iso_base += 0.12
        elif connectivity_count >= 4:
            iso_base -= 0.08
        if poi_300m == 0:
            iso_base += 0.10
        elif poi_300m >= 5:
            iso_base -= 0.12
        iso_struct = max(0.05, min(1.0, iso_base))

        if iso_struct >= 0.65:
            iso_label = "High"
        elif iso_struct >= 0.40:
            iso_label = "Moderate"
        else:
            iso_label = "Low"

        if poi_300m >= 5 or hw_type in ("primary", "trunk", "tertiary"):
            act_label = "High"
            act_base = 0.80
        elif poi_300m >= 2 or hw_type in ("residential", "living_street"):
            act_label = "Moderate"
            act_base = 0.50
        else:
            act_label = "Low"
            act_base = 0.20

        osm_lit = tags.get("lit", "Not Mapped in OSM")
        streetlight_status = "Unknown - Not Mapped in OSM (Field Survey Required)" if osm_lit == "Not Mapped in OSM" else osm_lit
        surface = tags.get("surface", "Not Mapped in OSM")
        oneway = tags.get("oneway", "no")
        lanes = tags.get("lanes", "Not Mapped in OSM")
        sidewalk = tags.get("sidewalk", "Not Mapped in OSM")

        # Local verified incident proximity within 500m
        nearby_inc = []
        for _, inc in geoloc_inc.iterrows():
            d_inc = haversine_m(clat, clon, inc["latitude"], inc["longitude"])
            if d_inc <= 500.0:
                nearby_inc.append((d_inc, inc))
        hist_inc_count_500m = len(nearby_inc)
        dominant_crime_cat = nearby_inc[0][1]["crime_category"] if nearby_inc else "None Recorded Within 500m"

        seg_id = f"OSM_WAY_{wid}"
        props = {
            "road_segment_id": seg_id,
            "osm_way_id": int(wid),
            "road_name": road_name,
            "is_named": is_named,
            "highway_type": hw_type,
            "road_hierarchy": hierarchy,
            "length_m": round(seg_len, 2),
            "centroid_lat": round(clat, 7),
            "centroid_lon": round(clon, 7),
            "start_lat": round(coords_latlon[0][0], 7),
            "start_lon": round(coords_latlon[0][1], 7),
            "end_lat": round(coords_latlon[-1][0], 7),
            "end_lon": round(coords_latlon[-1][1], 7),
            "start_node_id": nds[0],
            "end_node_id": nds[-1],
            "intersection_degree_start": deg_start,
            "intersection_degree_end": deg_end,
            "intersections_along_segment": intersections_along,
            "connectivity_count": connectivity_count,
            "coverage_zone": cov_zone,
            "distance_from_vidyagiri_circle_m": dist_vc,
            "osm_lit_tag": osm_lit,
            "streetlight_status": streetlight_status,
            "surface": surface,
            "oneway": oneway,
            "lanes": lanes,
            "sidewalk": sidewalk,
            "nearby_poi_count_300m": poi_300m,
            "road_isolation_level": iso_label,
            "public_activity_level": act_label,
            "nearest_police_station": nearest_pol,
            "distance_from_police_station_m": round(d_pol, 1),
            "nearest_hospital": nearest_hosp,
            "distance_from_hospital_m": round(d_hosp, 1),
            "nearest_transit": nearest_tr,
            "distance_from_transit_m": round(d_tr, 1),
            "verified_incidents_within_500m": hist_inc_count_500m,
            "data_source": "OpenStreetMap /api/0.6/map",
            "retrieval_date": RETRIEVAL_DATE,
        }
        road_features.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": coords_geojson},
            "properties": props,
        })
        road_rows.append(props)

        env_rows.append({
            "road_segment_id": seg_id,
            "road_name": road_name,
            "coverage_zone": cov_zone,
            "highway_type": hw_type,
            "osm_lit_tag": osm_lit,
            "streetlight_status": streetlight_status,
            "streetlight_observation_source": "Not Available in Public Maps (Requires Field Survey / Municipal Audit)",
            "road_isolation_level": iso_label,
            "isolation_observation_source": "Derived from OSM Road Hierarchy, Connectivity & 300m POI Density",
            "public_activity_level": act_label,
            "nearby_poi_count_300m": poi_300m,
            "nearest_police_station": nearest_pol,
            "distance_from_police_station_m": round(d_pol, 1),
            "nearest_hospital": nearest_hosp,
            "distance_from_hospital_m": round(d_hosp, 1),
            "nearest_transit": nearest_tr,
            "distance_from_transit_m": round(d_tr, 1),
            "public_transport_accessibility": "High" if d_tr <= 500 else ("Moderate" if d_tr <= 1200 else "Low"),
            "emergency_service_accessibility": "High" if d_pol <= 1000 and d_hosp <= 1000 else ("Moderate" if d_pol <= 2500 else "Low"),
        })

        # Emergency service risk component E_i
        e_comp = 0.65 * min(1.0, d_pol / 3000.0) + 0.35 * min(1.0, d_hosp / 2000.0)

        for t_name, t_window, w_t in TIME_PERIODS:
            # 1. Crime proximity component C_{i,t}
            c_raw = 0.0
            for d_inc, inc in nearby_inc:
                decay = math.exp(-d_inc / 250.0)
                t_match = 1.3 if inc["time_period"] == t_name else (1.1 if inc["time_period"] in ("Time Not Specified", "Daytime (Unspecified)") else 0.85)
                c_raw += float(inc["severity_weight"]) * decay * t_match
            c_comp = min(1.0, c_raw)

            # 2. Time-modulated isolation
            i_comp = min(1.0, iso_struct * (0.55 + 0.45 * w_t))

            # 3. Protective activity decays at night
            prot_act = act_base * (1.0 - 0.70 * w_t)

            # 4. Streetlight unmapped uncertainty penalty in darker hours
            l_comp = 0.50 * w_t if t_name in ("Evening", "Night", "Late Night") else 0.0

            risk_0_1 = (
                0.35 * c_comp
                + 0.25 * i_comp
                + 0.20 * e_comp
                + 0.12 * (1.0 - prot_act)
                + 0.08 * l_comp
            )
            risk_score = round(100.0 * min(1.0, max(0.0, risk_0_1)), 2)
            safety_score = round(100.0 - risk_score, 2)
            if risk_score >= 60:
                risk_tier = "High Risk"
            elif risk_score >= 35:
                risk_tier = "Moderate Risk"
            else:
                risk_tier = "Low Risk"

            ml_rows.append({
                "record_id": f"{seg_id}__{t_name.upper().replace(' ', '_')}",
                "road_segment_id": seg_id,
                "road_name": road_name,
                "highway_type": hw_type,
                "road_hierarchy": hierarchy,
                "coverage_zone": cov_zone,
                "latitude": round(clat, 7),
                "longitude": round(clon, 7),
                "length_m": round(seg_len, 2),
                "connectivity_count": connectivity_count,
                "time_period": t_name,
                "time_window_ist": t_window,
                "time_exposure_weight": w_t,
                "historical_incident_count_500m": hist_inc_count_500m,
                "crime_frequency_weighted_500m": round(c_comp, 4),
                "dominant_local_crime_category": dominant_crime_cat,
                "distance_from_police_station_m": round(d_pol, 1),
                "distance_from_hospital_m": round(d_hosp, 1),
                "distance_from_transit_m": round(d_tr, 1),
                "nearby_poi_count_300m": poi_300m,
                "streetlight_status": streetlight_status,
                "streetlight_numeric_observed": np.nan,
                "lighting_uncertainty_factor": round(l_comp, 4),
                "road_isolation_level": iso_label,
                "road_isolation_score": round(i_comp, 4),
                "public_activity_level": act_label,
                "user_safety_rating_avg": np.nan,
                "user_report_count": 0,
                "district_context_avg_monthly_ipc": dist_avg_ipc,
                "district_context_avg_monthly_molestation": dist_avg_molest,
                "district_context_avg_monthly_rape": dist_avg_rape,
                "district_context_avg_monthly_theft": dist_avg_theft,
                "spatial_granularity": "Segment-Level Spatial + Locality Incident Buffer + District Crime Context",
                "source_reliability_score": 0.82 if hist_inc_count_500m == 0 else 0.78,
                "safety_risk_score": risk_score,
                "safety_score": safety_score,
                "risk_tier": risk_tier,
                "is_synthetic": False,
                "record_type": "ACTUAL_INTEGRATED",
            })

    return (
        {"type": "FeatureCollection", "name": "SafeRoute_Road_Network_Bagalkote", "features": road_features},
        pd.DataFrame(road_rows),
        pd.DataFrame(env_rows),
        pd.DataFrame(ml_rows),
    )


def build_temporal_analysis(df_incidents):
    rows = []
    counts = Counter(df_incidents["time_period"])
    total = len(df_incidents)
    all_periods = [
        ("Morning", "06:00-12:00", "High daylight commuter/student activity"),
        ("Afternoon", "12:00-17:00", "Active commercial and institutional hours"),
        ("Evening", "17:00-21:00", "Transition to dusk; high commuter/market crowd"),
        ("Night", "21:00-00:00", "Decreasing street activity; festival/junction risks observed"),
        ("Late Night", "00:00-06:00", "Lowest public presence; hospital & commercial burglary incidents verified"),
        ("Daytime (Unspecified)", "06:00-18:00 (Broad Daylight)", "Source reported 'broad daylight' without exact hour"),
        ("Time Not Specified", "Unknown", "Source did not report incident time; NOT imputed or assumed"),
    ]
    for tp, win, desc in all_periods:
        c = counts.get(tp, 0)
        cats = ", ".join(sorted(set(df_incidents[df_incidents["time_period"] == tp]["crime_category"]))) if c > 0 else "None Recorded"
        rows.append({
            "time_period": tp,
            "ist_window": win,
            "verified_local_incident_count": c,
            "share_of_media_incidents_pct": round(100.0 * c / total, 1) if total else 0.0,
            "observed_crime_categories": cats,
            "contextual_notes": desc,
            "imputation_policy": "No time values assumed where source omitted time",
        })
    return pd.DataFrame(rows)


def build_user_report_schema():
    # Structured schema for application users (0 fabricated user reports; strictly template/schema rows)
    schema = [
        {"field_name": "report_id", "data_type": "STRING (UUID)", "required": True, "allowed_values_or_example": "USR_RPT_2027_0001", "description": "Unique user report identifier (kept strictly separate from police FIRs)"},
        {"field_name": "reported_at_iso", "data_type": "DATETIME (ISO-8601)", "required": True, "allowed_values_or_example": "2027-01-15T21:40:00+05:30", "description": "Timestamp when user submitted the report"},
        {"field_name": "incident_time_period", "data_type": "ENUM", "required": True, "allowed_values_or_example": "Morning | Afternoon | Evening | Night | Late Night", "description": "Time period of observed safety condition"},
        {"field_name": "latitude", "data_type": "FLOAT (WGS84)", "required": True, "allowed_values_or_example": "16.174199 (Range: 16.135 to 16.225)", "description": "Latitude validated within Bagalkote bounding box"},
        {"field_name": "longitude", "data_type": "FLOAT (WGS84)", "required": True, "allowed_values_or_example": "75.659264 (Range: 75.610 to 75.740)", "description": "Longitude validated within Bagalkote bounding box"},
        {"field_name": "nearest_road_segment_id", "data_type": "STRING (FK)", "required": False, "allowed_values_or_example": "OSM_WAY_127555918", "description": "Snapped foreign key to SafeRoute_Road_Network.geojson"},
        {"field_name": "report_category", "data_type": "ENUM", "required": True, "allowed_values_or_example": "Unsafe_Location | Poor_Street_Lighting | Isolated_Road | Harassment_Concern | Suspicious_Activity", "description": "Structured hazard / safety report category"},
        {"field_name": "streetlight_observed_status", "data_type": "ENUM", "required": False, "allowed_values_or_example": "Working | Flickering | Broken | Absent", "description": "Crowdsourced street lighting observation to fill OSM data gap"},
        {"field_name": "safety_rating_1_to_5", "data_type": "INTEGER (1-5)", "required": True, "allowed_values_or_example": "1 (Very Unsafe) to 5 (Very Safe)", "description": "User perceived safety score"},
        {"field_name": "description_anonymized", "data_type": "TEXT", "required": False, "allowed_values_or_example": "Redacted of PII/names/phone numbers", "description": "Free-text observation scrubbed of personal identifiers"},
        {"field_name": "verification_status", "data_type": "ENUM", "required": True, "allowed_values_or_example": "User-Reported (Unverified) | Crowd-Corroborated | Flagged-Spam", "description": "Strictly separated from Official Police / Media-Reported records"},
        {"field_name": "source_reliability_weight", "data_type": "FLOAT (0-1)", "required": True, "allowed_values_or_example": "0.35 (single report) up to 0.70 (corroborated)", "description": "Down-weighted relative to official police records"},
    ]
    return pd.DataFrame(schema)


def build_synthetic_ml_dataset(df_ml_actual, n_rows=1000):
    rng = random.Random(42)
    sample_base = df_ml_actual.sample(n=min(n_rows, len(df_ml_actual)), random_state=42).reset_index(drop=True)
    syn_rows = []
    lit_states = ["Lit", "Dim", "Unlit"]
    for idx, r in sample_base.iterrows():
        lit_sim = rng.choice(lit_states)
        lit_pen = {"Lit": 0.0, "Dim": 0.45, "Unlit": 0.90}[lit_sim]
        usr_cnt = rng.randint(1, 15)
        usr_rat = round(rng.uniform(1.5, 4.8), 2)
        sim_inc_freq = round(max(0.0, float(r["crime_frequency_weighted_500m"]) + rng.uniform(0.0, 0.35)), 4)
        # Recompute synthetic test risk score
        t_w = float(r["time_exposure_weight"])
        e_comp = 0.65 * min(1.0, float(r["distance_from_police_station_m"]) / 3000.0) + 0.35 * min(1.0, float(r["distance_from_hospital_m"]) / 2000.0)
        usr_risk = (5.0 - usr_rat) / 4.0
        syn_risk = round(100.0 * min(1.0, 0.30 * sim_inc_freq + 0.22 * float(r["road_isolation_score"]) + 0.18 * e_comp + 0.15 * lit_pen * t_w + 0.15 * usr_risk), 2)
        syn_rows.append({
            "synthetic_id": f"SYN_TEST_{idx+1:04d}",
            "record_type": "SYNTHETIC",
            "is_synthetic": True,
            "synthetic_warning": "SYNTHETIC TEST DATA FOR ML PIPELINE ONLY - NOT REAL CRIME OR FIELD OBSERVATION",
            "road_segment_id": r["road_segment_id"],
            "highway_type": r["highway_type"],
            "coverage_zone": r["coverage_zone"],
            "latitude": r["latitude"],
            "longitude": r["longitude"],
            "time_period": r["time_period"],
            "time_exposure_weight": t_w,
            "simulated_crime_frequency_500m": sim_inc_freq,
            "distance_from_police_station_m": r["distance_from_police_station_m"],
            "distance_from_hospital_m": r["distance_from_hospital_m"],
            "simulated_streetlight_status": lit_sim,
            "road_isolation_score": r["road_isolation_score"],
            "simulated_user_safety_rating_1_to_5": usr_rat,
            "simulated_user_report_count": usr_cnt,
            "synthetic_safety_risk_score": syn_risk,
            "synthetic_risk_tier": "High Risk" if syn_risk >= 60 else ("Moderate Risk" if syn_risk >= 35 else "Low Risk"),
        })
    return pd.DataFrame(syn_rows)


def style_and_write_excel(sheets_dict, out_path):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10)
    syn_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")

    for sheet_name, df in sheets_dict.items():
        ws = wb.create_sheet(title=sheet_name[:31])
        ws.freeze_panes = "A2"
        cols = list(df.columns)
        for ci, col in enumerate(cols, 1):
            cell = ws.cell(row=1, column=ci, value=str(col))
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        is_syn_sheet = "Synthetic" in sheet_name
        for ri, row in enumerate(df.itertuples(index=False, name=None), 2):
            for ci, val in enumerate(row, 1):
                if pd.isna(val):
                    v_clean = None
                elif isinstance(val, (np.integer,)):
                    v_clean = int(val)
                elif isinstance(val, (np.floating,)):
                    v_clean = float(val)
                elif isinstance(val, (np.bool_,)):
                    v_clean = bool(val)
                else:
                    v_clean = val
                cell = ws.cell(row=ri, column=ci, value=v_clean)
                cell.font = body_font
                if is_syn_sheet:
                    cell.fill = syn_fill

        # Auto-width capped nicely
        for ci, col in enumerate(cols, 1):
            max_len = max(
                [len(str(col))] + [len(str(v)) for v in df.iloc[:100, ci - 1].tolist() if pd.notna(v)]
            )
            ws.column_dimensions[get_column_letter(ci)].width = min(max(max_len + 3, 12), 45)

    wb.save(out_path)
    print(f"Saved Excel: {out_path} ({len(sheets_dict)} sheets)")


def build_data_dictionary(sheets_dict, ml_csv_df):
    dict_rows = []
    # Describe every column of every sheet + GeoJSONs
    col_descriptions = {
        "crime_id": "Unique identifier for the incident record",
        "crime_category": "Standardized SafeRoute crime category (e.g., Sexual Assault, Robbery, Burglary, Public Disorder)",
        "crime_subtype": "Detailed crime subtype / legal section where reported",
        "incident_date": "Standardized ISO-8601 date (YYYY-MM-DD) of the incident",
        "incident_time": "Reported incident time or 'Not Reported by Source'",
        "time_period": "Standardized temporal bucket: Morning, Afternoon, Evening, Night, Late Night, or Time Not Specified",
        "district": "Administrative district name (Bagalkote)",
        "city": "City or town name",
        "locality": "Neighborhood, sector, cross, or landmark locality",
        "police_station": "Jurisdictional police station name",
        "latitude": "Latitude in WGS84 decimal degrees (validated)",
        "longitude": "Longitude in WGS84 decimal degrees (validated)",
        "spatial_granularity": "Precision level: Landmark-Level, Locality-Level, Town-Level, or District-Level",
        "source_url": "Canonical URL of original public source",
        "source_publication_date": "Publication date of source report (YYYY-MM-DD)",
        "verification_status": "Official / Media-Reported / User-Reported provenance tier",
        "road_segment_id": "Unique OSM way identifier (OSM_WAY_<id>)",
        "highway_type": "Raw OpenStreetMap highway classification tag",
        "road_hierarchy": "Standardized road class: Main Road, Secondary Road, Residential Street, Local/Service Road, Isolated Path",
        "length_m": "Geodesic segment length in meters",
        "connectivity_count": "Number of connected road segments at start and end nodes",
        "coverage_zone": "Distance tier from Vidyagiri Circle (Primary_1km, Primary_2km, Secondary_City, District_Taluk)",
        "distance_from_vidyagiri_circle_m": "Haversine distance in meters from Vidyagiri Circle (16.174199, 75.659264)",
        "osm_lit_tag": "Raw OpenStreetMap 'lit' tag ('Not Mapped in OSM' when absent)",
        "streetlight_status": "Transparent lighting status; unmapped OSM roads marked for field survey",
        "road_isolation_level": "Structural isolation tier (Low, Moderate, High) from hierarchy, connectivity, and POI density",
        "public_activity_level": "Estimated ambient activity tier (Low, Moderate, High) from road class and nearby POIs",
        "distance_from_police_station_m": "Distance in meters to nearest coordinate-validated urban police station",
        "distance_from_hospital_m": "Distance in meters to nearest hospital/healthcare facility",
        "distance_from_transit_m": "Distance in meters to nearest bus stop/station or railway station",
        "safety_risk_score": "Composite AI/ML risk index (0=Safest, 100=Highest Risk) using documented weighted formula",
        "safety_score": "Complement of safety_risk_score (100 - safety_risk_score; higher=safer for routing)",
        "risk_tier": "Categorical risk band: Low Risk (<35), Moderate Risk (35-59.99), High Risk (>=60)",
        "is_synthetic": "Boolean flag: FALSE for actual integrated records, TRUE strictly for synthetic ML test rows",
    }

    for sheet_name, df in sheets_dict.items():
        for col in df.columns:
            dtype = str(df[col].dtype)
            non_null = int(df[col].notna().sum())
            desc = col_descriptions.get(col, f"Field '{col}' in {sheet_name} dataset")
            sample = ""
            non_na_vals = df[col].dropna()
            if len(non_na_vals) > 0:
                sample = str(non_na_vals.iloc[0])[:60]
            dict_rows.append({
                "deliverable_or_sheet": sheet_name,
                "column_name": col,
                "data_type": dtype,
                "non_null_count": non_null,
                "total_rows": len(df),
                "null_count": len(df) - non_null,
                "example_value": sample,
                "description": desc,
            })

    dd_df = pd.DataFrame(dict_rows)
    return dd_df


def main():
    print("Loading OSM XML tiles and crime files...")
    nodes, ways = load_osm_raw()
    sectors = get_sector_centroids(nodes, ways)
    df_ksp_m = pd.read_csv(RAW_CRIME / "ksp_bagalkot_monthly.csv")
    df_annual = build_annual_trends()
    df_ps, ps_audits = build_police_stations(nodes)
    df_poi = build_pois(nodes, ways, df_ps)
    df_incidents = build_local_incidents(sectors)

    # Check duplicates & geographic consistency audit
    audit_rows = list(ps_audits)
    audit_rows.extend([
        {
            "audit_id": "AUD_GEO_001",
            "dataset": "Crime_Local_Incidents",
            "issue_type": "Locality Disambiguation (Dharwad vs Bagalkote)",
            "record_ref": "Vidyagiri Police Station (Dharwad) Student Harassment Case (2026)",
            "action_taken": "Excluded Dharwad Vidyagiri PS incident from Bagalkote city dataset; only Vidyagiri (Bagalkote) records retained.",
        },
        {
            "audit_id": "AUD_GEO_002",
            "dataset": "Crime_Local_Incidents",
            "issue_type": "District-Level vs Locality-Level Separation",
            "record_ref": "5 District-wide media reports without named village/street",
            "action_taken": "Assigned NULL coordinates and excluded from SafeRoute_Crime_Locations.geojson; retained in Crime_Local_Incidents table.",
        },
        {
            "audit_id": "AUD_TIME_001",
            "dataset": "Crime_Local_Incidents",
            "issue_type": "Missing Incident Timestamp Preservation",
            "record_ref": "9 media reports omitting exact hour",
            "action_taken": "Preserved as 'Time Not Specified' / 'Daytime (Unspecified)'; zero fabricated timestamps.",
        },
        {
            "audit_id": "AUD_ENV_001",
            "dataset": "Road_Network / Environmental_Safety",
            "issue_type": "Unmapped Streetlight Tags in OSM",
            "record_ref": "All 2,438 OSM highway ways in Bagalkote",
            "action_taken": "0 ways have OSM 'lit' tag and 0 street_lamp nodes exist; flagged as 'Unknown - Not Mapped in OSM (Field Survey Required)'.",
        },
        {
            "audit_id": "AUD_PRIV_001",
            "dataset": "Crime_Local_Incidents",
            "issue_type": "Victim Privacy Anonymization",
            "record_ref": "All media-reported sexual assault, POCSO, and domestic cases",
            "action_taken": "Removed all victim and minor names from anonymized summaries.",
        },
        {
            "audit_id": "AUD_KSP_001",
            "dataset": "Crime_District_Monthly_KSP",
            "issue_type": "Scanned PDF (Dec 2023) & OCR Variability",
            "record_ref": "DECEMBER_REVIEW_-_2023.pdf",
            "action_taken": "Dec 2023 PDF is image-scanned with garbled OCR; retained Jan-Nov 2023 + full 2024-2026 digital tables.",
        },
    ])

    road_geojson, df_roads, df_env, df_ml_actual = build_road_network_and_ml(
        nodes, ways, df_poi, df_incidents, df_ksp_m
    )
    df_temporal = build_temporal_analysis(df_incidents)
    df_user_schema = build_user_report_schema()
    df_synthetic = build_synthetic_ml_dataset(df_ml_actual, n_rows=1000)
    df_audit = pd.DataFrame(audit_rows)

    # Overview metadata sheet
    geoloc_inc = df_incidents[df_incidents["latitude"].notna() & df_incidents["longitude"].notna()].copy()
    overview_rows = [
        {"metric": "Project Title", "value": "SafeRoute: AI-Based Safety-Aware Navigation System for Women"},
        {"metric": "Primary Coverage Center", "value": f"Vidyagiri Circle, Bagalkote ({VIDYAGIRI_CIRCLE_LAT}, {VIDYAGIRI_CIRCLE_LON})"},
        {"metric": "Primary 1 km Road Segments", "value": int((df_roads["coverage_zone"] == "Primary_1km").sum())},
        {"metric": "Primary 2 km Road Segments (incl. 1 km)", "value": int(df_roads["coverage_zone"].isin(["Primary_1km", "Primary_2km"]).sum())},
        {"metric": "Secondary City Road Segments (Total Urban Network)", "value": len(df_roads)},
        {"metric": "Total POIs Collected (SafeRoute_POI.geojson)", "value": len(df_poi)},
        {"metric": "Official KSP Bagalkot Police Stations Registry", "value": len(df_ps)},
        {"metric": "Official KSP District Monthly Records (2023-2026)", "value": len(df_ksp_m)},
        {"metric": "Annual Multi-Year District Records (NCRB 2014 + KSP 2023-2026)", "value": len(df_annual)},
        {"metric": "Verified Local / Regional Media Incidents", "value": len(df_incidents)},
        {"metric": "Geolocated Crime Incidents (SafeRoute_Crime_Locations.geojson)", "value": len(geoloc_inc)},
        {"metric": "Actual Integrated ML Records (SafeRoute_Master_Dataset.csv)", "value": len(df_ml_actual)},
        {"metric": "Synthetic ML Pipeline Test Records (Strictly Separate)", "value": len(df_synthetic)},
        {"metric": "User-Reported Incidents Included", "value": "0 (Structured schema provided in User_Reported_Safety_Schema)"},
        {"metric": "Data Retrieval Date", "value": RETRIEVAL_DATE},
    ]
    df_overview = pd.DataFrame(overview_rows)

    # 1. Write SafeRoute_Road_Network.geojson
    (ROOT / "SafeRoute_Road_Network.geojson").write_text(
        json.dumps(road_geojson, indent=2), encoding="utf-8"
    )
    print(f"Saved SafeRoute_Road_Network.geojson: {len(road_geojson['features'])} features")

    # 2. Write SafeRoute_POI.geojson
    poi_features = []
    for _, r in df_poi.iterrows():
        props = {k: (None if pd.isna(v) else v) for k, v in r.items()}
        poi_features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [float(r["longitude"]), float(r["latitude"])]},
            "properties": props,
        })
    (ROOT / "SafeRoute_POI.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "name": "SafeRoute_POI_Bagalkote", "features": poi_features}, indent=2),
        encoding="utf-8",
    )
    print(f"Saved SafeRoute_POI.geojson: {len(poi_features)} features")

    # 3. Write SafeRoute_Crime_Locations.geojson (geolocated verified incidents only)
    crime_features = []
    for _, r in geoloc_inc.iterrows():
        props = {k: (None if pd.isna(v) else v) for k, v in r.items()}
        crime_features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [float(r["longitude"]), float(r["latitude"])]},
            "properties": props,
        })
    (ROOT / "SafeRoute_Crime_Locations.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "name": "SafeRoute_Verified_Crime_Locations", "features": crime_features}, indent=2),
        encoding="utf-8",
    )
    print(f"Saved SafeRoute_Crime_Locations.geojson: {len(crime_features)} features")

    # 4. Write SafeRoute_Master_Dataset.csv (Actual AI/ML-ready records ONLY)
    df_ml_actual.to_csv(ROOT / "SafeRoute_Master_Dataset.csv", index=False)
    print(f"Saved SafeRoute_Master_Dataset.csv: {len(df_ml_actual)} rows x {len(df_ml_actual.columns)} cols")

    # 5. Write SafeRoute_Complete_Dataset.xlsx
    sheets = {
        "Overview_Metadata": df_overview,
        "Crime_District_Monthly_KSP": df_ksp_m,
        "Crime_District_Annual_Trends": df_annual,
        "Crime_Local_Incidents": df_incidents,
        "Police_Stations_Bagalkot": df_ps,
        "Important_Places_POI": df_poi,
        "Road_Network_Summary": df_roads,
        "Environmental_Safety": df_env,
        "Temporal_Safety_Analysis": df_temporal,
        "User_Reported_Safety_Schema": df_user_schema,
        "ML_Master_Actual": df_ml_actual,
        "ML_Pipeline_Synthetic_Test": df_synthetic,
        "Data_Cleaning_Audit_Log": df_audit,
    }
    style_and_write_excel(sheets, ROOT / "SafeRoute_Complete_Dataset.xlsx")

    # 6. Write SafeRoute_Data_Dictionary.xlsx
    dd_df = build_data_dictionary(sheets, df_ml_actual)
    geo_notes = pd.DataFrame([
        {"file_name": "SafeRoute_Road_Network.geojson", "geometry_type": "LineString", "crs": "EPSG:4326 (WGS84)", "feature_count": len(road_geojson["features"]), "notes": "All Bagalkote OSM highway segments with length, hierarchy, connectivity, and environmental fields"},
        {"file_name": "SafeRoute_POI.geojson", "geometry_type": "Point", "crs": "EPSG:4326 (WGS84)", "feature_count": len(poi_features), "notes": "Validated Police Stations (KSP+OSM), Hospitals, Colleges, Schools, Bus/Railway Stations, Markets"},
        {"file_name": "SafeRoute_Crime_Locations.geojson", "geometry_type": "Point", "crs": "EPSG:4326 (WGS84)", "feature_count": len(crime_features), "notes": "Verified geolocated media/police-actioned incidents ONLY; district totals excluded"},
        {"file_name": "SafeRoute_Master_Dataset.csv", "geometry_type": "Tabular (Lat/Lon centroids)", "crs": "EPSG:4326 (WGS84)", "feature_count": len(df_ml_actual), "notes": "100% non-synthetic road-segment x time-period ML feature table"},
    ])
    style_and_write_excel({"Data_Dictionary": dd_df, "File_Inventory": geo_notes}, ROOT / "SafeRoute_Data_Dictionary.xlsx")

    # Save summary JSON for PDF report generator
    summary_stats = {
        "road_segments_total": len(df_roads),
        "road_primary_1km": int((df_roads["coverage_zone"] == "Primary_1km").sum()),
        "road_primary_2km": int(df_roads["coverage_zone"].isin(["Primary_1km", "Primary_2km"]).sum()),
        "road_secondary_city": int((df_roads["coverage_zone"] == "Secondary_City").sum()),
        "road_hierarchy_counts": df_roads["road_hierarchy"].value_counts().to_dict(),
        "poi_total": len(df_poi),
        "poi_category_counts": df_poi["poi_category"].value_counts().to_dict(),
        "ps_total_registry": len(df_ps),
        "ksp_monthly_rows": len(df_ksp_m),
        "ksp_months_range": f"{df_ksp_m['year_month'].min()} to {df_ksp_m['year_month'].max()}",
        "annual_rows": len(df_annual),
        "media_incidents_total": len(df_incidents),
        "media_incidents_geolocated": len(geoloc_inc),
        "media_incidents_district_unmapped": int(len(df_incidents) - len(geoloc_inc)),
        "ml_actual_rows": len(df_ml_actual),
        "ml_synthetic_rows": len(df_synthetic),
        "risk_tier_counts_actual": df_ml_actual["risk_tier"].value_counts().to_dict(),
        "mean_risk_by_time": df_ml_actual.groupby("time_period")["safety_risk_score"].mean().round(2).to_dict(),
    }
    (ROOT / "raw_data" / "pipeline_summary.json").write_text(json.dumps(summary_stats, indent=2), encoding="utf-8")
    print("Pipeline completed successfully!")
    print(json.dumps(summary_stats, indent=2))


if __name__ == "__main__":
    main()
