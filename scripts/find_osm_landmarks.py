import xml.etree.ElementTree as ET
from pathlib import Path

for xf in sorted(Path("raw_data/osm").glob("osm_tile_*.xml")):
    root = ET.parse(xf).getroot()
    for el in root:
        tags = {t.attrib["k"]: t.attrib["v"] for t in el.findall("tag")}
        name = tags.get("name", "")
        if any(
            k in name.lower()
            for k in [
                "vidyagiri",
                "circle",
                "ambedkar",
                "police",
                "hospital",
                "bus",
                "college",
                "market",
                "station",
                "hostel",
                "navanagar",
                "sector",
            ]
        ):
            if el.tag == "node":
                print(f"NODE {el.attrib['id']} ({el.attrib['lat']}, {el.attrib['lon']}) | {name} | {tags}")
            elif el.tag == "way" and ("highway" in tags or "amenity" in tags or "junction" in tags):
                print(f"WAY {el.attrib['id']} | {name} | {tags}")
        elif tags.get("junction") == "roundabout":
            print(f"ROUNDABOUT {el.tag} {el.attrib['id']} | {tags}")
