import pdfplumber
from pathlib import Path

for fname in ["CRIME_REVIEW_-_OCTOBER_-_2026.pdf", "CRIME_REVIEW_-_DECEMBER_-Modified_2025.pdf"]:
    p = Path("raw_data/crime/ksp_pdfs") / fname
    print(f"================ {fname} ================")
    with pdfplumber.open(p) as pdf:
        for pno in [19, 20, 21, 39, 40, 41, 42]:
            if pno < len(pdf.pages):
                tables = pdf.pages[pno].extract_tables()
                txt = (pdf.pages[pno].extract_text() or "").splitlines()[:3]
                print(f"Page {pno+1}: header={txt} | tables={len(tables)}")
                for ti, tbl in enumerate(tables):
                    print(f"  Table {ti} rows={len(tbl)}, cols={len(tbl[0]) if tbl else 0}")
                    for row in tbl:
                        if row and len(row) > 3:
                            print("   ", [c.replace("\n", " ")[:28] if c else "" for c in row[:6]], "...", row[-1])
