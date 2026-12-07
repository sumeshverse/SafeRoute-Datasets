import json
import time
from pathlib import Path
import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "raw_data" / "osm"
RAW_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "SafeRoute-Academic-Research-Bagalkote/1.0 (college mini-project)"
}

OVERPASS_ENDPOINTS = [
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
]


def query_nominatim(q):
    url = "https://nominatim.openstreetmap.org/search"
    params = {"q": q, "format": "jsonv2", "addressdetails": 1, "limit": 5}
    resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    return resp.json()


def query_overpass(query_str, name):
    last_err = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            print(f"Querying {endpoint} for {name}...")
            resp = requests.post(
                endpoint,
                data={"data": query_str},
                headers=HEADERS,
                timeout=120,
            )
            resp.raise_for_status()
            data = resp.json()
            out_path = RAW_DIR / f"{name}.json"
            out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            print(f"Saved {len(data.get('elements', []))} elements to {out_path}")
            return data
        except Exception as exc:
            print(f"Failed on {endpoint}: {exc}")
            last_err = exc
            time.sleep(2)
    raise RuntimeError(f"All Overpass endpoints failed for {name}: {last_err}")


def main():
    # 1. Geocode key anchors in Bagalkote
    anchors = {}
    for label, q in [
        ("vidyagiri_bagalkot", "Vidyagiri, Bagalkot, Karnataka, India"),
        ("bec_bagalkot", "Basaveshwar Engineering College, Bagalkot, Karnataka, India"),
        ("navanagar_bagalkot", "Navanagar, Bagalkot, Karnataka, India"),
        ("bagalkot_city", "Bagalkot, Karnataka, India"),
    ]:
        try:
            res = query_nominatim(q)
            anchors[label] = res
            time.sleep(1.2)
        except Exception as exc:
            anchors[label] = {"error": str(exc)}

    (RAW_DIR / "nominatim_anchors.json").write_text(
        json.dumps(anchors, indent=2), encoding="utf-8"
    )

    # Bounding box covering entire Bagalkote urban area:
    # South: 16.135, West: 75.610, North: 16.225, East: 75.740
    # Covers Vidyagiri (~16.175, 75.657), Navanagar (~16.175, 75.640-75.665),
    # Old Bagalkot (~16.185, 75.695), Gaddankeri (~16.178, 75.625), Sigikeri (~16.16)
    bbox = "16.135,75.610,16.225,75.740"

    # 2. Fetch all highway ways with inline geometry in Bagalkote city bbox
    road_query = f"""
    [out:json][timeout:60];
    way["highway"]({bbox});
    out geom;
    """
    query_overpass(road_query, "bagalkote_roads")

    # 3. Fetch POIs, amenities, public transport, streetlights, emergency services
    poi_query = f"""
    [out:json][timeout:60];
    (
      node["amenity"~"police|hospital|clinic|doctors|pharmacy|college|university|school|bus_station|marketplace|fire_station|bank|atm|fuel"]({bbox});
      way["amenity"~"police|hospital|clinic|doctors|pharmacy|college|university|school|bus_station|marketplace|fire_station"]({bbox});
      relation["amenity"~"police|hospital|college|university|school|marketplace"]({bbox});
      node["highway"~"bus_stop|street_lamp|traffic_signals"]({bbox});
      node["public_transport"]({bbox});
      node["railway"~"station|halt"]({bbox});
      way["railway"~"station|halt"]({bbox});
      node["healthcare"]({bbox});
      way["healthcare"]({bbox});
      node["emergency"]({bbox});
      node["shop"~"mall|supermarket|department_store|convenience"]({bbox});
      way["shop"~"mall|supermarket|department_store"]({bbox});
      way["landuse"~"commercial|retail|education|industrial"]({bbox});
    );
    out center;
    """
    query_overpass(poi_query, "bagalkote_pois")


if __name__ == "__main__":
    main()
