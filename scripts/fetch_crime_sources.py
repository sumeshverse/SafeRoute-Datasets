import json
import re
from pathlib import Path
from urllib.parse import urljoin
import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "raw_data" / "crime"
RAW_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SafeRoute-Research/1.0"
}


def fetch_opencity():
    out = {}
    base = "https://data.opencity.in"
    for q in ["Karnataka Crime", "Bagalkot", "Police Karnataka"]:
        try:
            r = requests.get(
                f"{base}/api/3/action/package_search",
                params={"q": q, "rows": 25},
                headers=HEADERS,
                timeout=30,
            )
            r.raise_for_status()
            data = r.json()
            results = data.get("result", {}).get("results", [])
            out[q] = [
                {
                    "id": pkg.get("id"),
                    "name": pkg.get("name"),
                    "title": pkg.get("title"),
                    "url": f"{base}/dataset/{pkg.get('name')}",
                    "resources": [
                        {
                            "name": res.get("name"),
                            "format": res.get("format"),
                            "url": res.get("url"),
                            "last_modified": res.get("last_modified"),
                        }
                        for res in pkg.get("resources", [])
                    ],
                }
                for pkg in results
            ]
        except Exception as exc:
            out[q] = {"error": str(exc)}
    (RAW_DIR / "opencity_catalog.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    print("OpenCity catalog saved.")
    return out


def download_file(url, dest_path):
    r = requests.get(url, headers=HEADERS, timeout=60, allow_redirects=True)
    r.raise_for_status()
    dest_path.write_bytes(r.content)
    print(f"Downloaded {len(r.content)} bytes -> {dest_path.name}")
    return len(r.content)


def check_github_indian_crime():
    url = "https://raw.githubusercontent.com/navneet-nmk/Indian-Crime-Data/master/crime_data.csv"
    try:
        download_file(url, RAW_DIR / "github_indian_crime_data.csv")
    except Exception as exc:
        print(f"GitHub crime_data.csv failed: {exc}")


def probe_urls():
    urls = {
        "bagalkot_nic_police": "https://bagalkot.nic.in/en/police/",
        "bagalkot_nic_home": "https://bagalkot.nic.in/en/",
        "ksp_scrb": "https://ksp.karnataka.gov.in/info-2/SCRB/en",
        "ksp_home": "https://ksp.karnataka.gov.in/english",
        "ncrb_home": "https://ncrb.gov.in/",
        "ncrb_cii_2022": "https://ncrb.gov.in/crime-in-india-table-addtional-table-and-chapter-contents.html",
        "dataful_distcrimes": "https://distcrimes.dataful.in/",
        "data_gov_in_search": "https://www.data.gov.in/backend/dmspublic/v1/resources?format=json&limit=20&filters[title]=crime%20against%20women%20karnataka",
    }
    probe_report = {}
    for name, url in urls.items():
        try:
            r = requests.get(url, headers=HEADERS, timeout=25, allow_redirects=True)
            probe_report[name] = {
                "status_code": r.status_code,
                "final_url": r.url,
                "content_type": r.headers.get("content-type"),
                "length": len(r.content),
            }
            if r.status_code == 200 and len(r.content) < 2_000_000:
                ext = "json" if "json" in (r.headers.get("content-type") or "") else "html"
                (RAW_DIR / f"probe_{name}.{ext}").write_bytes(r.content)
        except Exception as exc:
            probe_report[name] = {"error": str(exc)}
    (RAW_DIR / "probe_report.json").write_text(
        json.dumps(probe_report, indent=2), encoding="utf-8"
    )
    print("Probe report saved.")


def main():
    oc = fetch_opencity()
    # Download all Karnataka Crime resources from OpenCity
    downloaded = []
    seen_urls = set()
    for q, pkgs in oc.items():
        if not isinstance(pkgs, list):
            continue
        for pkg in pkgs:
            title = (pkg.get("title") or "").lower()
            if "crime" in title or "police" in title or "bagalkot" in title:
                for res in pkg.get("resources", []):
                    u = res.get("url")
                    fmt = (res.get("format") or "").lower()
                    if u and u not in seen_urls and fmt in ("csv", "xlsx", "xls", "json", "geojson", "pdf"):
                        seen_urls.add(u)
                        safe_name = re.sub(r"[^a-zA-Z0-9_.-]+", "_", f"{pkg['name']}_{res['name']}.{fmt}")
                        try:
                            sz = download_file(u, RAW_DIR / safe_name)
                            downloaded.append({"pkg": pkg["title"], "url": u, "file": safe_name, "bytes": sz})
                        except Exception as exc:
                            downloaded.append({"pkg": pkg["title"], "url": u, "error": str(exc)})
    (RAW_DIR / "opencity_downloads.json").write_text(
        json.dumps(downloaded, indent=2), encoding="utf-8"
    )
    check_github_indian_crime()
    probe_urls()


if __name__ == "__main__":
    main()
