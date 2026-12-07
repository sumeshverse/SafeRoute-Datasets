import json
import time
from pathlib import Path
import requests

RAW_CRIME = Path("raw_data/crime")
RAW_OSM = Path("raw_data/osm")

HEADERS = {
    "User-Agent": "SafeRoute-Academic-Research-Bagalkote/1.0"
}


def fetch_github_repo(owner, repo, subdir=""):
    url = f"https://api.github.com/repos/{owner}/{repo}/contents/{subdir}".rstrip("/")
    r = requests.get(url, headers=HEADERS, timeout=25)
    if r.status_code != 200:
        print(f"GitHub {owner}/{repo} status={r.status_code}")
        return []
    items = r.json()
    saved = []
    for item in items:
        if item["type"] == "file" and item["name"].lower().endswith((".csv", ".json", ".xlsx", ".parquet")):
            dl = item["download_url"]
            dest = RAW_CRIME / f"gh_{repo}_{item['name']}"
            if not dest.exists():
                fr = requests.get(dl, headers=HEADERS, timeout=40)
                if fr.status_code == 200:
                    dest.write_bytes(fr.content)
                    print(f"  Downloaded {dest.name} ({len(fr.content)} bytes)", flush=True)
                    saved.append(dest.name)
        elif item["type"] == "dir" and subdir == "":
            # check 1 level deep
            saved.extend(fetch_github_repo(owner, repo, item["path"]))
    return saved


def geocode_places():
    queries = {
        "vidyagiri_circle": "Vidyagiri Circle, Bagalkot, Karnataka, India",
        "eng_college_circle": "Engineering College Circle, Bagalkot, Karnataka, India",
        "bvvs_circle": "BVVS Circle, Bagalkot, Karnataka, India",
        "navanagar_bagalkot": "Navanagar, Bagalkot, Karnataka, India",
        "navanagar_sec25": "Sector 25, Navanagar, Bagalkot, Karnataka, India",
        "navanagar_sec26": "Sector 26, Navanagar, Bagalkot, Karnataka, India",
        "navanagar_sec33": "Sector 33, Navanagar, Bagalkot, Karnataka, India",
        "district_hospital_bagalkot": "District Hospital, Navanagar, Bagalkot, Karnataka, India",
        "bagalkot_town_ps": "Bagalkot Town Police Station, Bagalkot, Karnataka, India",
        "gaddankeri": "Gaddankeri, Bagalkot, Karnataka, India",
        "sigikeri": "Sigikeri, Bagalkot, Karnataka, India",
    }
    results = {}
    for k, q in queries.items():
        try:
            r = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": q, "format": "jsonv2", "addressdetails": 1, "limit": 3},
                headers=HEADERS,
                timeout=25,
            )
            results[k] = r.json()
            print(f"  Geocode {k}: {len(results[k])} hits", flush=True)
        except Exception as exc:
            results[k] = {"error": str(exc)}
        time.sleep(1.1)
    (RAW_OSM / "nominatim_extra.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8"
    )


def inspect_datagovin_hits():
    p = RAW_CRIME / "datagovin_crime_search.json"
    if not p.exists():
        return
    data = json.loads(p.read_text(encoding="utf-8"))
    for q, hits in data.items():
        if not isinstance(hits, list):
            continue
        print(f"\n=== data.gov.in: {q} ===")
        for h in hits[:10]:
            t = h.get("title")
            if isinstance(t, list):
                t = t[0] if t else ""
            print(f"  title={t} | url={h.get('datafile_url')} | field_url={h.get('field_datafile_url')} | idx={h.get('index_name')}")


if __name__ == "__main__":
    print("--- Checking GitHub crime repos ---")
    fetch_github_repo("chandranshB", "CrimeBase")
    fetch_github_repo("thrilokmanjunath", "KarnatakaGovData")
    print("--- Geocoding key Bagalkote locations ---")
    geocode_places()
    inspect_datagovin_hits()
