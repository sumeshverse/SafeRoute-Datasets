import json
import re
from pathlib import Path
import requests

RAW_CRIME = Path("raw_data/crime")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
}

meta = json.loads((RAW_CRIME / "resolved_news_metadata.json").read_text(encoding="utf-8"))
meta.append({
    "key": "om_jewellers_sec26_nov2026",
    "canonical_url": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFH9Jkm0I9NGBx4oPtGlTGSKx2uK3LmJ7CKlUGibm9ZkkJUeYppTrcyBQWhv6RMWxb4MjhJ8DuVCE_C34qr2lIx-EKHzHBwzXIVPBjGwl6q0RSUGhO4v2tt51Ag4L7lKrVZcfTbiVPwCVbmhJn_8fCga3YTKU4gT1oKzOYW0qHveESJyhGOSwBOuM4Iz5CbYHgy8TXVfNk9MNwkOBP2eeO7U5eLBEz6TqMKQUAnrv-84n8ilQqq_4scP6uwt4rwYrol8g==",
    "title": "Om Jewellers burglary Sector 26 Navanagar",
    "published_date": ""
})
meta.append({
    "key": "sec52_chain_snatching_navanagar",
    "canonical_url": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEso9zJMXegtdGzSLx1vPHupk1t0LTbStK416dkvNq6xBYMwdghqAyvw_Sa7sNOq-tHK-KncpXi-Jmu_bKUv7WbJgFulQj85nlXzLXYy-I_LoC_yaeaxZsiEuJnKm2hFLwVvM5SSwcI6gA=",
    "title": "Broad-daylight chain snatching Sector 52 Navanagar Bagalkot",
    "published_date": ""
})
out = []
for item in meta:
    url = item.get("canonical_url")
    if not url:
        continue
    try:
        r = requests.get(url, headers=HEADERS, timeout=20, allow_redirects=True)
        html = r.text
        # Extract JSON-LD or paragraph text
        clean_html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
        paras = re.findall(r"<p[^>]*>(.*?)</p>", clean_html, re.S | re.I)
        text = " ".join(" ".join(re.sub(r"<[^>]+>", " ", p).split()) for p in paras)
        # Also look for date in text/json-ld
        date_m = re.findall(r"(202[3-6]-[0-9]{2}-[0-9]{2})", html)
        title_m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        t_clean = " ".join(title_m.group(1).split()) if title_m else item["title"]
        out.append({
            "key": item["key"],
            "url": r.url,
            "title": t_clean[:200],
            "published_date": item["published_date"] or (date_m[0] if date_m else ""),
            "snippet": text[:2000],
        })
        print(f"{item['key']}: {r.status_code} | {r.url[:80]} | text_len={len(text)}", flush=True)
    except Exception as exc:
        out.append({"key": item["key"], "url": url, "error": str(exc)})

(RAW_CRIME / "news_details.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
