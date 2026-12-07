import json
from pathlib import Path
import requests

RAW_CRIME = Path("raw_data/crime")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
}

# 1. Official Bagalkot Police Station list from KSP AJAX endpoint
try:
    r = requests.get("https://ksp.karnataka.gov.in/myform/ajax/1", headers=HEADERS, timeout=25)
    print("KSP Bagalkot PS list status:", r.status_code)
    (RAW_CRIME / "ksp_bagalkot_police_stations.json").write_text(r.text, encoding="utf-8")
    print("Saved ksp_bagalkot_police_stations.json:", r.text[:400])
except Exception as exc:
    print("KSP PS list err:", exc)

# 2. Check CrimeBase GitHub tree recursively for Bagalkot / NCRB data files
for repo in ["chandranshB/CrimeBase", "thrilokmanjunath/KarnatakaGovData"]:
    try:
        r = requests.get(f"https://api.github.com/repos/{repo}/git/trees/main?recursive=1", headers=HEADERS, timeout=25)
        if r.status_code != 200:
            r = requests.get(f"https://api.github.com/repos/{repo}/git/trees/master?recursive=1", headers=HEADERS, timeout=25)
        if r.status_code == 200:
            tree = r.json().get("tree", [])
            files = [t["path"] for t in tree if t["type"] == "blob"]
            print(f"\n{repo} files ({len(files)}):")
            for f in files[:60]:
                if any(ext in f.lower() for ext in [".csv", ".json", ".parquet", ".xlsx", "crime", "women", "karnataka"]):
                    print("  ", f)
            (RAW_CRIME / f"tree_{repo.replace('/','_')}.json").write_text(json.dumps(files, indent=2), encoding="utf-8")
    except Exception as exc:
        print(repo, "err:", exc)

# 3. Check Dataful public dataset API for dataset 2 (Crimes against Women) and 5 (IPC 2021-2024)
for did in [2, 5, 14, 15]:
    for endpoint in [
        f"https://distcrimes-server.dataful.in/public/datasets/{did}",
        f"https://distcrimes-server.dataful.in/public/datasets/{did}/download?format=csv",
    ]:
        try:
            r = requests.get(endpoint, headers=HEADERS, timeout=20)
            print(f"Dataful {endpoint} -> {r.status_code} len={len(r.content)} ct={r.headers.get('content-type')}")
            if r.status_code == 200 and len(r.content) < 50000:
                print("  body:", r.text[:300])
        except Exception as exc:
            print(f"Dataful {endpoint} err: {exc}")
