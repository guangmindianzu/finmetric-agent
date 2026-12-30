# -*- coding: utf-8 -*-
"""从 SEC EDGAR 官方 Financial Statement Data Sets（2023q4 sub.txt）批量提取 CIK→SIC 行业代码，
并与已抓取的 sec_sic.csv 合并，更新 sec_sic.csv 与 sec_fundamentals_industry.csv。"""
import io
import os
import sys
import time
import urllib.request
import zipfile

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "workspace", "data")
CACHE = os.path.join(ROOT, "workspace", "data", "_cache")
os.makedirs(CACHE, exist_ok=True)
UA = {"User-Agent": "FinMetric-Agent Research finmetric.research@example.com"}
URL = "https://www.sec.gov/files/dera/data/financial-statement-data-sets/2023q4.zip"

zpath = os.path.join(CACHE, "2023q4.zip")
if not os.path.exists(zpath) or os.path.getsize(zpath) < 100_000_000:
    print("downloading", URL)
    req = urllib.request.Request(URL, headers=UA)
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=300) as r, open(zpath, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    print("downloaded", round(os.path.getsize(zpath) / 1e6, 1), "MB in", round(time.time() - t0, 1), "s")

print("reading sub.txt ...")
with zipfile.ZipFile(zpath) as zf:
    names = zf.namelist()
    subname = [n for n in names if n.lower().endswith("sub.txt")][0]
    with zf.open(subname) as f:
        sub = pd.read_csv(io.BytesIO(f.read()), sep="\t", usecols=["cik", "name", "sic", "countryba", "form", "period"],
                          dtype=str, low_memory=False)
print("sub rows", len(sub))
sub["cik"] = pd.to_numeric(sub["cik"], errors="coerce")
sub["sic"] = pd.to_numeric(sub["sic"], errors="coerce")
sub = sub.dropna(subset=["cik", "sic"]).drop_duplicates("cik", keep="last")
bulk = sub.rename(columns={"name": "name_sub", "countryba": "country_inc"}).copy()
bulk["cik"] = bulk["cik"].astype(int)
bulk["sic"] = bulk["sic"].astype(int)
bulk["sic2"] = bulk["sic"] // 100
bulk["sic_desc"] = ""  # bulk 文件不含行业文字描述；用已有抓取或留空
out = bulk[["cik", "sic", "sic2", "sic_desc", "country_inc"]].copy()
old_path = os.path.join(DATA, "sec_sic.csv")
if os.path.exists(old_path):
    old = pd.read_csv(old_path)
    desc = old.dropna(subset=["sic"]).copy()
    desc["cik"] = desc["cik"].astype(int)
    desc["sic"] = desc["sic"].astype(int)
    desc["sic2"] = (desc["sic"] // 100).astype(int)
    desc_map = desc.drop_duplicates("sic").set_index("sic")["sic_desc"].to_dict()
    out["sic_desc"] = out["sic"].map(desc_map)
    # 保留旧表中 bulk 未覆盖的 cik
    extra = desc[~desc["cik"].isin(set(out["cik"]))][["cik", "sic", "sic2", "sic_desc"]]
    out = pd.concat([out, extra], ignore_index=True)
out = out.drop_duplicates("cik", keep="last").sort_values("cik")
out.to_csv(os.path.join(DATA, "sec_sic.csv"), index=False)
print("sec_sic merged:", out.shape, "unique sic2:", out.sic2.nunique())

clean = pd.read_csv(os.path.join(DATA, "sec_fundamentals_clean.csv"))
print("clean ciks:", clean.cik.nunique(), "matched:", clean.cik.isin(set(out.cik)).sum(), "of rows", len(clean),
      "matched share:", round(clean.cik.isin(set(out.cik)).mean(), 4))
m = clean.merge(out[["cik", "sic", "sic2", "sic_desc"]].rename(columns={"sic_desc": "industry"}), on="cik", how="left")
m.to_csv(os.path.join(DATA, "sec_fundamentals_industry.csv"), index=False)
print("saved sec_fundamentals_industry.csv", m.shape)
