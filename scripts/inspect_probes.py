import re
from pathlib import Path

raw = Path("raw_data/crime")
for fn in ["dataful_ds_2.html", "ksp_monthly.html", "ksp_caw.html", "ksp_crimes.html", "ksp_firsearch.html"]:
    txt = (raw / fn).read_text(encoding="utf-8", errors="ignore")
    print(f"=== {fn} ===")
    if "dataful" in fn:
        urls = re.findall(r"""https?://[^\s"'<>]+""", txt)
        print("URLs:", [u for u in set(urls) if any(k in u for k in ["dataful", "s3", "api", "csv", "parquet", "storage", "cloudfront"])][:25])
        m = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', txt)
        print("next_f chunks:", len(m))
        for i, c in enumerate(m):
            if any(k in c.lower() for k in ["download", "api", "csv", "columns", "bagalkot", "dataset"]):
                print(f"  chunk[{i}] ({len(c)} chars):", c[:400])
    else:
        pdfs = re.findall(r"""href=["']([^"']+\.pdf[^"']*)["']""", txt, re.I)
        print("PDFs count:", len(pdfs))
        for p in pdfs[:20]:
            print("  ", p)
        if "firsearch" in fn:
            forms = re.findall(r"<(?:form|iframe|select|input)[^>]+>", txt, re.I)
            print("FIR form elements:", forms[:15])
        if "caw" in fn or "crimes" in fn:
            body_m = re.search(r"<main[^>]*>(.*?)</main>", txt, re.S | re.I)
            snippet = body_m.group(1) if body_m else txt[len(txt)//3:]
            clean = " ".join(re.sub(r"<[^>]+>", " ", snippet).split())
            print("Text snippet:", clean[:800])
