import json
import re
from pathlib import Path
from urllib.parse import unquote
import requests

RAW_CRIME = Path("raw_data/crime")
KSP_DIR = RAW_CRIME / "ksp_pdfs"
KSP_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
}


def download_ksp_pdfs():
    html = (RAW_CRIME / "ksp_monthly.html").read_text(encoding="utf-8", errors="ignore")
    pdfs = re.findall(r"""href=["']([^"']+\.pdf[^"']*)["']""", html, re.I)
    # Filter to crime review PDFs
    review_pdfs = [p for p in dict.fromkeys(pdfs) if "REVIEW" in p.upper() or "CRIME" in p.upper()]
    print(f"Found {len(review_pdfs)} KSP Crime Review PDFs", flush=True)
    downloaded = []
    for url in review_pdfs:
        fname = unquote(url.split("/")[-1]).replace(" ", "_")
        dest = KSP_DIR / fname
        if dest.exists() and dest.stat().st_size > 1000:
            downloaded.append({"url": url, "file": fname, "bytes": dest.stat().st_size})
            continue
        try:
            r = requests.get(url, headers=HEADERS, timeout=45)
            r.raise_for_status()
            dest.write_bytes(r.content)
            print(f"  Downloaded {fname} ({len(r.content)} bytes)", flush=True)
            downloaded.append({"url": url, "file": fname, "bytes": len(r.content)})
        except Exception as exc:
            print(f"  Failed {url}: {exc}", flush=True)
            downloaded.append({"url": url, "error": str(exc)})
    (RAW_CRIME / "ksp_pdfs_manifest.json").write_text(
        json.dumps(downloaded, indent=2), encoding="utf-8"
    )


def search_datagovin():
    queries = [
        "District-wise Crimes against Women",
        "District wise Crime",
        "Crime against Women Karnataka",
        "IPC crimes district",
    ]
    all_hits = {}
    for q in queries:
        url = "https://www.data.gov.in/backend/dmspublic/v1/resources"
        params = {"format": "json", "limit": 20, "filters[title]": q}
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=25)
            data = r.json()
            rows = data.get("data", {}).get("rows", [])
            hits = []
            for row in rows:
                hits.append(
                    {
                        "title": row.get("title"),
                        "nid": row.get("nid"),
                        "index_name": row.get("index_name"),
                        "datafile_url": row.get("datafile_url"),
                        "field_datafile_url": row.get("field_datafile_url"),
                        "external_ws_url": row.get("external_ws_url"),
                    }
                )
            all_hits[q] = hits
            print(f"data.gov.in '{q}': {len(hits)} rows", flush=True)
        except Exception as exc:
            all_hits[q] = {"error": str(exc)}
    (RAW_CRIME / "datagovin_crime_search.json").write_text(
        json.dumps(all_hits, indent=2), encoding="utf-8"
    )


def check_ksp_fir_stations():
    # Inspect ksp_firsearch.html for district_id options and JS endpoint for ps_id
    html = (RAW_CRIME / "ksp_firsearch.html").read_text(encoding="utf-8", errors="ignore")
    opts = re.findall(r'<option[^>]*value=["\']([^"\']*)["\'][^>]*>(.*?)</option>', html, re.I | re.S)
    bagalkot_opts = [(v, " ".join(t.split())) for v, t in opts if "bagalkot" in t.lower()]
    print("Bagalkot district option in KSP FIR search:", bagalkot_opts, flush=True)
    # Find AJAX URL in ksp_firsearch.html
    ajax_matches = re.findall(r"""(?:url|ajax|fetch|post|get)\s*[:(]\s*["']([^"']+)["']""", html, re.I)
    print("KSP FIR AJAX hints:", [m for m in ajax_matches if "ps" in m.lower() or "dist" in m.lower() or "fir" in m.lower()][:15], flush=True)
    # Save inline scripts from ksp_firsearch.html around district_id
    idx = html.find("district_id")
    while idx != -1:
        snippet = html[max(0, idx - 100) : idx + 600]
        if "ajax" in snippet.lower() or "url" in snippet.lower() or "change" in snippet.lower():
            print("FIR script snippet:\n", snippet[:500])
        idx = html.find("district_id", idx + 20)


def check_dataful_chunks():
    html = (RAW_CRIME / "dataful_ds_2.html").read_text(encoding="utf-8", errors="ignore")
    chunks = re.findall(r"/_next/static/chunks/[^\"'\\]+\.js", html)
    print(f"Found {len(set(chunks))} Next.js chunks in dataful_ds_2", flush=True)
    for c in list(dict.fromkeys(chunks))[:10]:
        url = f"https://distcrimes.dataful.in{c}"
        try:
            r = requests.get(url, headers=HEADERS, timeout=20)
            if any(k in r.text.lower() for k in ["download", "api", "s3", "bucket", "export"]):
                matches = re.findall(r".{0,60}(?:download|export|bucket|s3|graphql|api/)[^\n]{0,80}", r.text, re.I)
                if matches:
                    print(f"Chunk {c} hints:")
                    for m in matches[:8]:
                        print("  ", m[:140])
        except Exception:
            pass


if __name__ == "__main__":
    download_ksp_pdfs()
    search_datagovin()
    check_ksp_fir_stations()
    check_dataful_chunks()
