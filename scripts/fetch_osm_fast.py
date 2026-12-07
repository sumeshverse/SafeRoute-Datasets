import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path
import requests

RAW_OSM = Path("raw_data/osm")
RAW_OSM.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "SafeRoute-Academic-Research-Bagalkote/1.0"
}

# Bagalkote full urban coverage:
# Lat: 16.145 to 16.215 (0.070 deg -> 3 rows)
# Lon: 75.620 to 75.730 (0.110 deg -> 4 cols)
# Vidyagiri Circle is at ~16.1748, 75.6575 (suburb node 16.1786, 75.6575)
# Old Bagalkote / Railway Station is at ~16.1793, 75.6999
# Navanagar is ~16.170-16.185, 75.635-75.665

def fetch_osm_api_tiles():
    lats = [16.145, 16.168, 16.192, 16.215]
    lons = [75.620, 75.647, 75.675, 75.702, 75.730]
    tiles = []
    for i in range(len(lats) - 1):
        for j in range(len(lons) - 1):
            tiles.append((i, j, lons[j], lats[i], lons[j + 1], lats[i + 1]))

    print(f"Fetching {len(tiles)} OSM /api/0.6/map tiles for Bagalkote...", flush=True)
    ok_count = 0
    for i, j, min_lon, min_lat, max_lon, max_lat in tiles:
        out_file = RAW_OSM / f"osm_tile_{i}_{j}.xml"
        if out_file.exists() and out_file.stat().st_size > 500:
            print(f"  Tile {i}_{j} already exists ({out_file.stat().st_size} bytes)", flush=True)
            ok_count += 1
            continue
        url = f"https://api.openstreetmap.org/api/0.6/map?bbox={min_lon},{min_lat},{max_lon},{max_lat}"
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            if r.status_code == 200 and "<osm" in r.text[:200]:
                out_file.write_bytes(r.content)
                print(f"  Tile {i}_{j} ({min_lat},{min_lon}..{max_lat},{max_lon}): {len(r.content)} bytes", flush=True)
                ok_count += 1
            else:
                print(f"  Tile {i}_{j} FAILED: status={r.status_code} {r.text[:150]}", flush=True)
        except Exception as exc:
            print(f"  Tile {i}_{j} ERROR: {exc}", flush=True)
        time.sleep(0.6)
    print(f"Completed {ok_count}/{len(tiles)} OSM tiles.", flush=True)


if __name__ == "__main__":
    fetch_osm_api_tiles()
