import json
import re
from pathlib import Path
import requests

RAW_CRIME = Path("raw_data/crime")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
}

URLS = [
    ("janmashtami_vidyagiri_clash", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHNoAOlbwG73RB2E9EpG9iXKiCKRIsFtcDG-kSEwmZcgU9KYyPpQql2AAN3cTWPQSSr-81W76ddg_d8bkcHbDi7HgTKM_NxT7RUEiaQTpfl1x0sFCIzTaJtJB9NWZrpkZs1VwLuX639FfEtT5ncFMj6xnOn39ArmowIFyvaO1xRwMiQAc0lwHs="),
    ("shivaji_jayanti_nie", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFnURhUuN2MrcjG4DhccI60gMKp_aI-ohtsQCXCMp9kdDPWx9igxpBbGq6ZKyYJhXEGQketKkI9oXivwJSY7Qz_84cVwLNHYHsDcIO6Vm5Aw9ZdvBwTqy5ETxRwUSMXp7ifYbEHB78jTRWhvMU966Fiy6Jf-aZNSLfWJcmxtc56D9pBXjrnCthtzU637bggaohPdzsNAxQjr3orOCZ0rB7EqkGIapg_SU71pVsqZxDJYJjd-iwcvhHzNQGffKN7YETizwBNZtYk"),
    ("shivaji_jayanti_tnm", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFQ8nf_N0y96octH72m7WSydFcJU_noakQiBm7uBefOZV6LEZ0WbEg0hVDOY59s9ygPddn5Bcf8ZCyM7PpoFYTNJo-kDLoyWJ49dq4QXhS7-y_HlaOupUNAH4MHh-xQY_Dw-zDA7jwxHdNEikh1wygty6AExIIZ2UZaY5jZdgKw5qM3XYIhb5URQ-KAsj1Cye0fje4HDAJenMyBirfDQ5Fxej3uffahwBuuS0_zrSwR"),
    ("shivaji_jayanti_ht", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG9DfozxHWhUgv2-Pq3qw69Dlgorg30kZ9vnS_WQnY_lscYfrdTAYBFR9SCXWtDtUlFcBeov4irOxlFVmAYmBldzq2XAKAp8VRsEVKWa0JXth2HpreXYBlVweSMOUrJ8OkkFsvMbfLAKoYiS4xVTEJc799ToVN9Smw3pOrmMfNSRbGsM9134PGvHt92rHL4DlvT2ou1sLqamPkq8pM7L3SxRlMeV75fqA=="),
    ("dist_hospital_assault_2026", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFd8jjDjShDsA6lzqXBjTwYRi1ZxUtXKYQuRO5If9myuTUdDbShb6r_qAE2NwQJiLxFbeW74_87KpqA6qOLBTGsXWdur65M_U4zLDuYOBnAlR_VDgKgs3H_gU6g9XSW7s3RCts="),
    ("dist_hospital_baby_2025", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFZFsFEKoqqdovHBfS4TTUSUfsmKHfmCEIk16x9WH0fahODwWT3J1vaX2n85p5O1vML3LKga2xZ50s4KlnT_ji9Gjr9JrScWxBaWqm89DHRkJVgqe-_u0gbwsLneHlJqc3r0QYWQb3IZxadKtW9ZgllGenf2MT_3wk1Ox2xyOr4AiNcbJ6-V4avZRFkXxc3PY3bIlOS89AqQCoH8ydF-QvQu_vnAxhZZJWtzydigDC9Pg=="),
    ("pocso_teacher_2025", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFOuW94TiNltefvGWxKRqmT77Gm47x0YebVKpJoO1wu7deGH_om4fx10Zs1jh7lbgXMd-yHRBAWeNwn_th_2Xox80vcyVxWlZ4Dai7nTeUGCDcJStRUaSRrsD3wXkzoRN7I4O2bT7VMY2mRlJG2VWyZlZFkKDqoZrhxu5eSnRIiTMUcjermUzrtQtE2Ikx95JsW6pKUwmcWLD8t3a1GEOLnt1p0LNgT"),
    ("pocso_residential_2025", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFRCOYZfv6MvGsEDTdwEhyA8vpj3ywBMMGPhV6TXQ_B4M5St5uCVpCQo4saTQjiOLmBAwcXCe_OMsMqjY0DpCcqAKEyLJE-NKEA6TxoozL-aE24Kv1PPRN5Or08HrjR6Hzn2lvpTUlKpvNLoULmBAubPGl1CxH5y5cLDS-UsDKe5aivg20f08iIrFnIBMviFReQ7tdtxeO5MJ4qICQolWzU-Gpl9ZKL8_77VNUlnq0HjWfXIE7usOQbNV4="),
    ("navanagar_school_assault_2025", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHrjDJQajHw6saxH_OFUbHz0m3yvv9dmspvEYpJ4KCv9aD7FJN2gtYcGg4sBJFsd_SRETCcq_zlD0lBx7U1N1q7fYniFJQ_7vQaFka3SCDKYNkveOzrF88yMCM724BXywP-Eyzu_I_U9R3AbzutxfkhWJt0npsjkdu9PAI-3BxQ37WjOD0hNLN9yhQZRwJlIukBTxYxjnoRM_yHeFflO9o0jX8WmN1TggA="),
    ("sangam_cross_harassment_2026", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFmBgrQfcAzlRbC-UmT6voqN97S_zCf6iEa2gVY6y4UvWajymGcMrSHgwj6kGzYUurte5lKoSacvjwN91Ig9NR4q8l8Ny3DucEL0kNv7eBhzhhrHHXptliFLh3S53xpi0On1kBr962vn5sjLgRgH4phWjXluf22-E0JW7n5LIH_QPr4lHHU6Zf1QNG8kM5nb8L6Y6kvS4sPE0IiP86sRvcedEyG7jNPlai6HP7j"),
    ("burglary_gang_2026", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFui92Eq9ik8Wx-1Iqr0f4Bz-r21aHqBcPj_PrDxCSExi3tp6Fnq4Y5UVA-CYtRIXByYLY7n02EQnppnStCorUnbVeuCbT6ZR_hHEtBR-9kzsWzNzPJAj9cJysmIUcztg7FbGq1RhA6a6RGgu9XnY66R8G4Fs26Vsoh5iNsN0FT92Hu37bTs0PG35t-23wgTRe-9W_T778zeDTyadMz-aNTDXi42g=="),
    ("gaddanakeri_murder_mar2026", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGCXpmcQrtX4K3ZX-Tu8agNInhQnbFDb4kiq3cbuRymXbKi6FmPoVGDhrm1xQWcuS09WlVVRCshiqFEydwNf5UMTT8hUWUe83zuGOSiU2Gwo72NhGa2O6rQ7GunYxZ-PQLwuGojnSmuWAuj5uoVS2x6iRzinwF6EtlB4Desc7JtQFbwMi0mHM2qAwdqOaUPGIVvBboBMHm2aWouw-zgkvDzR8-aWaqRArUPucyLVJntRtwFCg-eDpM="),
    ("gaddanakeri_dhaba_sep2026", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE2KGVj7WhM51bIeuAM3cFxYaYX70-ZhuqNB_ZxeU7FQenbQoEludy8ldXtkjKjgReBVqhZ72HnjJNth-bNyyWJ-4hnrAQECP4G0EJB2xtSDHJPYzDQ_q9vPU1Zt_cewJiCtHgteoFPB6NgTyOX2-2YwHDfY8plAzj0wobdhQ4aR_BIPr1JaqnANdLEB-gIWy9-xTBpTARoSTMJrvtoRD1IYesj"),
    ("domestic_assault_2025", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQECxP6whZSXeECPS3Oe0bDbInQukwYbm-RWcz_UC2dt7jyXJuwYN_xUQdWGBNMRwGNMX5Afs1LMSAFTvMtaTJ-RuWjmmy8SdB2WOftDWPz8-NWSL7NmykYE6IYdmYmQZ8nYAqgMXLhYmCPr20hvvU-QIWvI8KqOvublKs0CPYdqx7VVi9_uxSQUZv-BDfLlp213yK8bjsi2ANO4ND8_-gM="),
    ("arson_murder_2024", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGRkPzY5hHKZSuhUBeZM1vLz4AcEothQN3vsSfA44L3i2Ym53nU1gLKJRxw2S1n5TWtyPnz3KwLH2Q0iObRY2bwGdO-LGQtJsmjK7yv-SZEbNyIQ7hy1N8YpVnXkOsYR3LjlhfMM8cn13qkp1odXETuaJpGAKWBJuQy3tVwpWIEbRPiKc3s8UTuBIgoOw2z4lFB18uYFhfO0ACpsSGKa_NtKCyKICBNHA=="),
    ("sex_det_racket_oct2026", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHepAcQjvUYnFmN1c52wmzAi2eSuFdp_cz_XNJClxrYQP9ovwVTcImXF5o_fwrZ3Rwt8jFOduRSkKtqaTG-wEHD7X3EaYdihPOBFo6heK3GplenOJOZ7r4IYSdVUG2jLyb7sFfjXzkQ4Z7stjeGYV7rKa0tVyrUOMMqpFDGM0BJKc7p2M4hyYTgIfVIWx8teYbGVENco6TupUERemqCeIgCqalPw1k-syf8qSSLn_FTwayy1y9joEtO5cyE1GD8zFfc"),
]

results = []
for key, u in URLS:
    try:
        r = requests.get(u, headers=HEADERS, timeout=20, allow_redirects=True)
        html = r.text
        title_m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        title = " ".join(title_m.group(1).split()) if title_m else ""
        pub_m = re.search(
            r'(?:article:published_time|datePublished|publish-date|pubdate)["\']?\s*(?:content=|value=|[:=])\s*["\']?([0-9]{4}-[0-9]{2}-[0-9]{2}[^"\'<>\s]*)',
            html,
            re.I,
        )
        pub_date = pub_m.group(1) if pub_m else ""
        results.append(
            {
                "key": key,
                "status": r.status_code,
                "canonical_url": r.url,
                "title": title[:200],
                "published_date": pub_date[:32],
            }
        )
        print(f"{key}: {r.status_code} | {pub_date[:19]} | {r.url[:90]}", flush=True)
    except Exception as exc:
        results.append({"key": key, "error": str(exc)})
        print(f"{key}: ERR {exc}", flush=True)

(RAW_CRIME / "resolved_news_metadata.json").write_text(
    json.dumps(results, indent=2), encoding="utf-8"
)
