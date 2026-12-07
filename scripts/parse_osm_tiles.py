import json
import math
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

RAW_OSM = Path("raw_data/osm")


def haversine_m(lat1, lon1, lat2, lon2):
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def main():
    nodes = {}  # id -> (lat, lon, tags)
    ways = {}   # id -> {"nodes": [...], "tags": {...}}
    relations = {}

    xml_files = sorted(RAW_OSM.glob("osm_tile_*.xml"))
    print(f"Parsing {len(xml_files)} OSM XML tiles...")
    for xf in xml_files:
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
            elif el.tag == "relation":
                rid = el.attrib["id"]
                tags = {t.attrib["k"]: t.attrib["v"] for t in el.findall("tag")}
                members = [m.attrib for m in el.findall("member")]
                if rid not in relations:
                    relations[rid] = {"members": members, "tags": tags}

    print(f"Total unique nodes: {len(nodes)}, ways: {len(ways)}, relations: {len(relations)}")

    hw_ways = {wid: w for wid, w in ways.items() if "highway" in w["tags"]}
    hw_types = Counter(w["tags"]["highway"] for w in hw_ways.values())
    lit_vals = Counter(w["tags"].get("lit", "MISSING") for w in hw_ways.values())
    print(f"Highway ways: {len(hw_ways)}")
    print("Top highway types:", hw_types.most_common(15))
    print("Highway 'lit' tag distribution:", lit_vals)

    # Check street_lamp nodes
    street_lamps = [nid for nid, (_, _, t) in nodes.items() if t.get("highway") == "street_lamp"]
    print(f"Mapped street_lamp nodes in OSM: {len(street_lamps)}")

    # Check POI counts
    poi_keys = Counter()
    named_pois = []
    for nid, (lat, lon, t) in nodes.items():
        if not t:
            continue
        for k in ("amenity", "railway", "healthcare", "emergency", "shop", "public_transport"):
            if k in t:
                poi_keys[(k, t[k])] += 1
                named_pois.append((nid, lat, lon, k, t[k], t.get("name", "")))
        if t.get("highway") in ("bus_stop", "traffic_signals"):
            poi_keys[("highway", t["highway"])] += 1
            named_pois.append((nid, lat, lon, "highway", t["highway"], t.get("name", "")))

    for wid, w in ways.items():
        t = w["tags"]
        for k in ("amenity", "railway", "healthcare", "emergency", "shop", "landuse"):
            if k in t:
                poi_keys[(f"way_{k}", t[k])] += 1

    print("Top POI tag counts:", poi_keys.most_common(30))

    # Check police, hospital, college, bus_stop, railway specifically
    for cat in ["police", "hospital", "clinic", "college", "university", "school", "bus_station", "bus_stop", "station", "marketplace"]:
        matches = []
        for nid, (lat, lon, t) in nodes.items():
            if cat in (t.get("amenity"), t.get("highway"), t.get("railway")):
                matches.append((t.get("name", "<unnamed>"), lat, lon, t))
        for wid, w in ways.items():
            t = w["tags"]
            if cat in (t.get("amenity"), t.get("highway"), t.get("railway")):
                coords = [nodes[r][:2] for r in w["nodes"] if r in nodes]
                if coords:
                    clat = sum(c[0] for c in coords) / len(coords)
                    clon = sum(c[1] for c in coords) / len(coords)
                    matches.append((t.get("name", "<unnamed>"), clat, clon, t))
        print(f"  Category '{cat}': {len(matches)} items")
        for m in matches[:10]:
            print(f"    - {m[0]} ({m[1]:.5f}, {m[2]:.5f})")


if __name__ == "__main__":
    main()
