import json
import re
import time
from pathlib import Path
import requests

RAW_CRIME = Path("raw_data/crime")
RAW_OSM = Path("raw_data/osm")
RAW_CRIME.mkdir(parents=True, exist_ok=True)
RAW_OSM.mkdir(parents=True, exist_ok=True)

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def fetch_dataful():
    print("--- Fetching Dataful distcrimes datasets ---")
    summary = []
    for i in range(1, 16):
        url = f"https://distcrimes.dataful.in/datasets/{i}/"
        try:
            r = requests.get(url, headers=BROWSER_HEADERS, timeout=25)
            title_m = re.search(r"<title>(.*?)</title>", r.text, re.S)
            title = title_m.group(1).strip() if title_m else ""
            # Find any csv/xlsx/json/parquet/s3/storage/api URLs in HTML
            links = re.findall(r"""(?:href|src)=["']([^"']+)["']""", r.text)
            dl_links = [
                l
                for l in links
                if any(ext in l.lower() for ext in [".csv", ".xlsx", ".json", ".parquet", "download", "api"])
            ]
            # Also check __NEXT_DATA__ or RSC payload for file urls
            rsc_urls = re.findall(r"https?://[^\s\"'<>]+\.(?:csv|xlsx|parquet|json)", r.text)
            summary.append(
                {
                    "id": i,
                    "url": url,
                    "status": r.status_code,
                    "title": title,
                    "dl_links": list(dict.fromkeys(dl_links))[:15],
                    "rsc_urls": list(dict.fromkeys(rsc_urls))[:15],
                }
            )
            (RAW_CRIME / f"dataful_ds_{i}.html").write_text(r.text, encoding="utf-8")
        except Exception as exc:
            summary.append({"id": i, "url": url, "error": str(exc)})
    (RAW_CRIME / "dataful_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    for item in summary:
        print(f"  DS {item['id']}: {item.get('status')} | {item.get('title', '')[:70]} | links={len(item.get('dl_links', []))} rsc={len(item.get('rsc_urls', []))}")


def fetch_ksp_pages():
    print("--- Fetching KSP pages ---")
    pages = {
        "ksp_crimes": "https://ksp.karnataka.gov.in/page/Crime/Crimes/en",
        "ksp_caw": "https://ksp.karnataka.gov.in/page/Women+and+Children/Crime+Against+Women/en",
        "ksp_monthly": "https://ksp.karnataka.gov.in/new-page/Monthly%20Crime%20Review/en",
        "ksp_firsearch": "https://ksp.karnataka.gov.in/firsearch/en",
        "ksp_fircases": "https://ksp.karnataka.gov.in/page/Crime/FIR+Cases/en",
    }
    res = {}
    for name, url in pages.items():
        try:
            r = requests.get(url, headers=BROWSER_HEADERS, timeout=25)
            (RAW_CRIME / f"{name}.html").write_bytes(r.content)
            pdfs = re.findall(r"""href=["']([^"']+\.(?:pdf|csv|xlsx|xls))["']""", r.text, re.I)
            res[name] = {"status": r.status_code, "len": len(r.content), "files": list(dict.fromkeys(pdfs))[:30]}
            print(f"  {name}: {r.status_code}, len={len(r.content)}, files={len(res[name]['files'])}")
        except Exception as exc:
            res[name] = {"error": str(exc)}
            print(f"  {name}: ERR {exc}")
    (RAW_CRIME / "ksp_pages_summary.json").write_text(json.dumps(res, indent=2), encoding="utf-8")


def fetch_opencity_pages():
    print("--- Probing OpenCity dataset pages ---")
    urls = [
        "https://data.opencity.in/dataset/karnataka-crime-data-2025",
        "https://data.opencity.in/dataset/karnataka-crime-data-2024",
        "https://data.opencity.in/dataset/karnataka-crime-data-2023",
        "https://data.opencity.in/dataset/karnataka-crime-data-2022",
        "https://data.opencity.in/dataset?q=Karnataka+Crime",
    ]
    res = {}
    for u in urls:
        try:
            r = requests.get(u, headers=BROWSER_HEADERS, timeout=25)
            print(f"  {u} -> {r.status_code} ({len(r.content)} bytes)")
            res[u] = {"status": r.status_code, "len": len(r.content)}
            if r.status_code == 200:
                fname = u.split("/")[-1].replace("?", "_") + ".html"
                (RAW_CRIME / f"opencity_{fname}").write_text(r.text, encoding="utf-8")
        except Exception as exc:
            res[u] = {"error": str(exc)}
    (RAW_CRIME / "opencity_probe.json").write_text(json.dumps(res, indent=2), encoding="utf-8")


def fetch_osm_tiled():
    print("--- Testing Overpass API tiled ---")
    # Check status first
    for ep_base in ["https://overpass-api.de/api", "https://lz4.overpass-api.de/api", "https://overpass.kumi.systems/api"]:
        try:
            r = requests.get(f"{ep_base}/status", headers=BROWSER_HEADERS, timeout=15)
            print(f"Status {ep_base}: {r.status_code} -> {r.text[:200].strip()}")
        except Exception as exc:
            print(f"Status {ep_base} err: {exc}")

    # Divide Bagalkote bbox (16.140..16.220, 75.615..75.735) into 4 quadrants so each Overpass query is tiny and fast
    tiles = {
        "tile_sw_vidyagiri_south": "16.140,75.615,16.182,75.675",
        "tile_nw_vidyagiri_navanagar": "16.180,75.615,16.220,75.675",
        "tile_se_old_bagalkot_south": "16.140,75.673,16.182,75.735",
        "tile_ne_old_bagalkot_north": "16.180,75.673,16.220,75.735",
    }
    endpoints = [
        "https://overpass-api.de/api/interpreter",
        "https://lz4.overpass-api.de/api/interpreter",
        "https://z.overpass-api.de/api/interpreter",
    ]
    for tname, bbox in tiles.items():
        q = f'[out:json][timeout:45];(way["highway"]({bbox}););out geom;'
        saved = False
        for ep in endpoints:
            try:
                r = requests.post(ep, data={"data": q}, headers=BROWSER_HEADERS, timeout=55)
                if r.status_code == 200 and r.text.strip().startswith("{"):
                    data = r.json()
                    (RAW_OSM / f"roads_{tname}.json").write_text(json.dumps(data), encoding="utf-8")
                    print(f"  {tname} via {ep}: {len(data.get('elements', []))} ways")
                    saved = True
                    break
                else:
                    print(f"  {tname} via {ep}: status={r.status_code} body={r.text[:150]}")
            except Exception as exc:
                print(f"  {tname} via {ep}: err={exc}")
            time.sleep(2)
        if not saved:
            print(f"  WARNING: {tname} failed on all endpoints")
        time.sleep(1.5)

    # Now fetch POIs across whole bbox (much fewer elements than roads)
    bbox_all = "16.140,75.615,16.220,75.735"
    poi_q = f"""[out:json][timeout:45];
    (
      nwr["amenity"~"police|hospital|clinic|doctors|pharmacy|college|university|school|bus_station|marketplace|fire_station|bank|atm|fuel"]({bbox_all});
      node["highway"~"bus_stop|street_lamp|traffic_signals"]({bbox_all});
      nwr["public_transport"]({bbox_all});
      nwr["railway"~"station|halt"]({bbox_all});
      nwr["healthcare"]({bbox_all});
      nwr["emergency"]({bbox_all});
      nwr["shop"~"mall|supermarket|department_store"]({bbox_all});
    );
    out center;"""
    for ep in endpoints:
        try:
            r = requests.post(ep, data={"data": poi_q}, headers=BROWSER_HEADERS, timeout=55)
            if r.status_code == 200 and r.text.strip().startswith("{"):
                data = r.json()
                (RAW_OSM / "bagalkote_pois.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
                print(f"  POIs via {ep}: {len(data.get('elements', []))} elements")
                break
            else:
                print(f"  POIs via {ep}: status={r.status_code} body={r.text[:150]}")
        except Exception as exc:
            print(f"  POIs via {ep}: err={exc}")


if __name__ == "__main__":
    fetch_dataful()
    fetch_ksp_pages()
    fetch_opencity_pages()
    fetch_osm_tiled()
