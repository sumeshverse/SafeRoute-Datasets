import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

nodes = {}
ways = {}
for xf in sorted(Path("raw_data/osm").glob("osm_tile_*.xml")):
    root = ET.parse(xf).getroot()
    for el in root:
        if el.tag == "node":
            nodes[el.attrib["id"]] = (float(el.attrib["lat"]), float(el.attrib["lon"]))
        elif el.tag == "way":
            tags = {t.attrib["k"]: t.attrib["v"] for t in el.findall("tag")}
            if "highway" in tags:
                ways[el.attrib["id"]] = ([n.attrib["ref"] for n in el.findall("nd")], tags)

deg = Counter()
way_names = {}
for wid, (nds, tags) in ways.items():
    for r in set(nds):
        deg[r] += 1
        way_names.setdefault(r, []).append(f"{tags.get('name', '?')}({tags['highway']})")

for nid, cnt in deg.items():
    if cnt >= 3 and nid in nodes:
        lat, lon = nodes[nid]
        if 16.171 <= lat <= 16.179 and 75.654 <= lon <= 75.662:
            print(f"Junction {nid}: ({lat:.6f}, {lon:.6f}) deg={cnt} roads={way_names[nid]}")
