import json
import re
from pathlib import Path
import pandas as pd
import pdfplumber

RAW_CRIME = Path("raw_data/crime")
PDF_DIR = RAW_CRIME / "ksp_pdfs"

MONTH_MAP = {
    "JANUARY": 1, "FEBRUARY": 2, "MARCH": 3, "APRIL": 4,
    "MAY": 5, "JUNE": 6, "JULY": 7, "AUGUST": 8,
    "SEPTEMBER": 9, "OCTOBER": 10, "NOVEMBER": 11, "DECEMBER": 12,
}


def parse_year_month(fname):
    up = fname.upper()
    ym = re.search(r"(202[0-9])", up)
    year = int(ym.group(1)) if ym else None
    month = None
    for mname, mnum in MONTH_MAP.items():
        if mname in up:
            month = mnum
            break
    return year, month


def clean_cell(val):
    if val is None:
        return ""
    return " ".join(str(val).replace("\n", " ").split())


def clean_int(val):
    s = clean_cell(val).replace(",", "")
    if not s:
        return None
    m = re.search(r"-?\d+", s)
    return int(m.group(0)) if m else None


def canonicalize_major_col(raw_col):
    # Remove hyphens and spaces inserted by narrow column wrapping
    c = raw_col.upper().replace("-", "").replace(" ", "")
    mapping = [
        ("ATTEMPTTOMURDER", "ATTEMPT_TO_MURDER"),
        ("MURDER", "MURDER"),
        ("POCSORAPE", "POCSO_RAPE"),
        ("POCSOOTHERS", "POCSO_OTHERS"),
        ("POCSO", "POCSO_TOTAL"),
        ("RAPE", "RAPE"),
        ("DACOITY", "DACOITY"),
        ("ROBBERY", "ROBBERY"),
        ("BURGLARYDAY", "BURGLARY_DAY"),
        ("BURGLARYNIGHT", "BURGLARY_NIGHT"),
        ("THEFT", "THEFT"),
        ("SNATCHING", "SNATCHING"),
        ("RIOTS", "RIOTS"),
        ("RIOTING", "RIOTS"),
        ("CASESOFHURT", "CASES_OF_HURT"),
        ("HURT", "CASES_OF_HURT"),
        ("CRUELTYBYHUSBAND", "CRUELTY_BY_HUSBAND"),
        ("DOWRYDEATHS", "DOWRY_DEATHS"),
        ("NONFATAL", "ACCIDENT_NON_FATAL"),
        ("FATAL", "ACCIDENT_FATAL"),
        ("MOLESTATION", "MOLESTATION_OUTRAGING_MODESTY"),
        ("SC/ST", "SC_ST_POA"),
        ("GAMBLING", "GAMBLING_ACT"),
        ("DPACT", "DOWRY_PROHIBITION_ACT"),
        ("CYBERCRIME", "CYBER_CRIME"),
    ]
    for needle, canon in mapping:
        if needle in c:
            return canon
    return None


def find_bagalkot_row(table):
    for row in table:
        if not row:
            continue
        joined = " ".join(clean_cell(c) for c in row[:3]).lower()
        if "bagalkot" in joined:
            return row
    return None


def parse_major_table(page):
    tables = page.extract_tables()
    if not tables:
        return None
    tbl = max(tables, key=lambda t: len(t))
    header_idx = None
    for idx, row in enumerate(tbl[:5]):
        txt = " ".join(clean_cell(c) for c in row).upper()
        if "MURDER" in txt and ("DISTRICT" in txt or "DIST" in txt):
            header_idx = idx
            break
    if header_idx is None:
        return None
    headers = [clean_cell(c) for c in tbl[header_idx]]
    brow = find_bagalkot_row(tbl[header_idx + 1 :])
    if not brow:
        return None
    record = {}
    for col_name, val in zip(headers, brow):
        canon = canonicalize_major_col(col_name)
        if canon:
            record[canon] = clean_int(val)
    return record


def parse_ipc_sll(page):
    tables = page.extract_tables()
    if not tables:
        return {}
    tbl = max(tables, key=lambda t: len(t))
    brow = find_bagalkot_row(tbl)
    if not brow or len(brow) < 6:
        return {}
    return {
        "IPC_BNS_MONTH": clean_int(brow[2]),
        "IPC_BNS_YTD": clean_int(brow[3]),
        "SLL_MONTH": clean_int(brow[4]),
        "SLL_YTD": clean_int(brow[5]),
    }


def parse_district_wise(page):
    tables = page.extract_tables()
    if not tables:
        return {}
    tbl = max(tables, key=lambda t: len(t))
    bag_col = None
    for row in tbl[:4]:
        for ci, cell in enumerate(row):
            c = clean_cell(cell).replace(" ", "").lower()
            if "bagalkot" in c or "toklagab" in c or "tokalagb" in c:
                bag_col = ci
                break
        if bag_col is not None:
            break
    if bag_col is None and len(tbl) > 2 and len(tbl[1]) > 2:
        c2 = clean_cell(tbl[1][2]).replace(" ", "").lower()
        if "b" in c2 and "g" in c2 and "l" in c2:
            bag_col = 2
    if bag_col is None:
        return {}
    out = {}
    for row in tbl[2:]:
        if len(row) <= bag_col:
            continue
        head = clean_cell(row[1])
        if not head or "CRIME HEAD" in head.upper():
            continue
        val = clean_int(row[bag_col])
        if val is not None:
            out[head] = val
    return out


def main():
    idx_data = json.loads((RAW_CRIME / "ksp_pdf_page_index.json").read_text(encoding="utf-8"))
    manifest = json.loads((RAW_CRIME / "ksp_pdfs_manifest.json").read_text(encoding="utf-8"))
    url_map = {m["file"]: m["url"] for m in manifest if "file" in m}

    monthly_rows = []
    ytd_rows = []
    dw_rows = []

    for entry in idx_data:
        fname = entry["file"]
        found = entry.get("found", {})
        if not found:
            continue
        year, month = parse_year_month(fname)
        pdf_path = PDF_DIR / fname
        src_url = url_map.get(fname, "https://ksp.karnataka.gov.in/new-page/Monthly%20Crime%20Review/en")

        with pdfplumber.open(pdf_path) as pdf:
            if not year or not month:
                p0_txt = (pdf.pages[0].extract_text() or "").upper()
                if not year:
                    ym = re.search(r"(202[0-9])", p0_txt)
                    year = int(ym.group(1)) if ym else None
                if not month:
                    for mname, mnum in MONTH_MAP.items():
                        if mname in p0_txt:
                            month = mnum
                            break
            if not year or not month:
                continue
            mm_rec = parse_major_table(pdf.pages[found["major_month"]]) if "major_month" in found else {}
            mm_rec = mm_rec or {}
            ipc_rec = parse_ipc_sll(pdf.pages[found["ipc_sll"]]) if "ipc_sll" in found else {}
            ipc_rec = ipc_rec or {}
            dw_rec = parse_district_wise(pdf.pages[found["district_wise"]]) if "district_wise" in found else {}
            dw_rec = dw_rec or {}

            if mm_rec or ipc_rec or dw_rec:
                row = {
                    "year": year,
                    "month": month,
                    "year_month": f"{year:04d}-{month:02d}",
                    "district": "Bagalkot",
                    "source_file": fname,
                    "source_url": src_url,
                }
                row.update(ipc_rec)
                # Backfill core fields from district_wise if major_month absent (e.g., Jan-Jul 2023)
                for k, v in dw_rec.items():
                    ku = k.upper()
                    if "CHAIN" in ku:
                        row["CHAIN_SNATCHING"] = v
                    elif "MOTOR" in ku:
                        row["MV_THEFT"] = v
                    elif "NDPS" in ku:
                        row["NDPS_CASES"] = v
                    elif "SPL" in ku:
                        row["SLL_DW"] = v
                    elif "CHEATING" in ku:
                        row["CHEATING"] = v
                    elif not mm_rec:
                        canon = canonicalize_major_col(k)
                        if canon:
                            row[canon] = v
                row.update(mm_rec)
                monthly_rows.append(row)

            if "major_year" in found:
                my_rec = parse_major_table(pdf.pages[found["major_year"]])
                if my_rec:
                    yrow = {
                        "year": year,
                        "through_month": month,
                        "year_month": f"{year:04d}-{month:02d}",
                        "district": "Bagalkot",
                        "source_file": fname,
                        "source_url": src_url,
                    }
                    yrow.update(ipc_rec)
                    yrow.update(my_rec)
                    ytd_rows.append(yrow)

            if dw_rec:
                drow = {
                    "year": year,
                    "month": month,
                    "year_month": f"{year:04d}-{month:02d}",
                    "district": "Bagalkot",
                    "source_file": fname,
                    "source_url": src_url,
                }
                drow.update(dw_rec)
                dw_rows.append(drow)

    df_m = pd.DataFrame(monthly_rows).sort_values(["year", "month"])
    df_y = pd.DataFrame(ytd_rows).sort_values(["year", "through_month"])
    df_d = pd.DataFrame(dw_rows).sort_values(["year", "month"])

    df_m.to_csv(RAW_CRIME / "ksp_bagalkot_monthly.csv", index=False)
    df_y.to_csv(RAW_CRIME / "ksp_bagalkot_annual_ytd.csv", index=False)
    df_d.to_csv(RAW_CRIME / "ksp_bagalkot_district_heads.csv", index=False)
    print(f"Saved clean monthly={len(df_m)} cols={len(df_m.columns)}, ytd={len(df_y)}, dw={len(df_d)}")
    print("Monthly columns:", list(df_m.columns))
    print(df_m[["year_month","IPC_BNS_MONTH","SLL_MONTH","MURDER","RAPE","MOLESTATION_OUTRAGING_MODESTY","CRUELTY_BY_HUSBAND","ROBBERY","THEFT","SNATCHING","CHAIN_SNATCHING"]].to_string(index=False))


if __name__ == "__main__":
    main()
