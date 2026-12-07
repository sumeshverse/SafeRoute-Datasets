import json
from pathlib import Path
from pypdf import PdfReader

pdfs = sorted(Path("raw_data/crime/ksp_pdfs").glob("*.pdf"))
index = []
for p in pdfs:
    try:
        reader = PdfReader(str(p))
        pages_info = {}
        for idx, page in enumerate(reader.pages):
            txt = page.extract_text() or ""
            up = txt.upper()
            if "DISTRICT-WISE REPORTED CASES" in up:
                pages_info["district_wise"] = idx
            if "MAJOR HEADS FOR THE MONTH" in up:
                pages_info["major_month"] = idx
            if "MAJOR HEADS FOR THE YEAR" in up:
                pages_info["major_year"] = idx
            if "CASES REPORTED UNDER IPC" in up:
                pages_info["ipc_sll"] = idx
        index.append({"file": p.name, "pages": len(reader.pages), "found": pages_info})
        print(f"{p.name}: pages={len(reader.pages)} found={pages_info}", flush=True)
    except Exception as exc:
        print(f"{p.name}: ERR {exc}", flush=True)
        index.append({"file": p.name, "error": str(exc)})

Path("raw_data/crime/ksp_pdf_page_index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
