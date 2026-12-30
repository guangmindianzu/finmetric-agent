# -*- coding: utf-8 -*-
"""并行下载 FDIC BankFind 财务面板（2005–2023 每半年，共 38 期），带进度输出。"""
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "workspace", "data")
os.makedirs(DATA_DIR, exist_ok=True)
FIELDS = ("CERT,NAMEFULL,STNAME,REPDTE,ASSET,DEP,EQ,NETINC,ROA,ROE,NIM,EFF,NONII,INTINC,LNLSNET,"
          "LIAB,SC,SPECGRP,ESTYMD,OFFDOM,OFFFOR,NUMEMP")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120 Safari/537.36"}


def fetch_date(rep):
    rows, offset = [], 0
    while True:
        url = ("https://banks.data.fdic.gov/api/financials?filters=REPDTE:" + rep +
               "&fields=" + FIELDS + f"&limit=10000&offset={offset}&format=json&download=true")
        data = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers=UA)
                with urllib.request.urlopen(req, timeout=90) as r:
                    j = json.loads(r.read())
                data = j
                break
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(2)
        if data is None:
            return rep, [], f"failed: {last}"
        batch = data.get("data", [])
        if not batch:
            break
        rows.extend([d.get("data", {}) for d in batch])
        total = data.get("meta", {}).get("total", 0)
        offset += len(batch)
        if offset >= total:
            break
    return rep, rows, None


def main():
    dates = [f"{y}{md}" for y in range(2005, 2024) for md in ("0630", "1231")]
    all_rows = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(fetch_date, rep): rep for rep in dates}
        done = 0
        for fut in as_completed(futs):
            rep, rows, err = fut.result()
            done += 1
            if err:
                print(f"[{done}/{len(dates)}] {rep} ERROR {err}", flush=True)
            else:
                all_rows.extend(rows)
                print(f"[{done}/{len(dates)}] {rep} rows={len(rows)} total={len(all_rows)} ({time.time()-t0:.0f}s)", flush=True)
    df = pd.DataFrame(all_rows)
    print("raw rows", len(df), "cols", list(df.columns), flush=True)
    df["REPDTE"] = pd.to_datetime(df["REPDTE"].astype(str), format="%Y%m%d", errors="coerce")
    df["CERT"] = pd.to_numeric(df["CERT"], errors="coerce")
    for c in ["ASSET", "DEP", "EQ", "NETINC", "ROA", "ROE", "NIM", "EFF", "NONII", "INTINC",
              "LNLSNET", "LIAB", "SC", "OFFDOM", "OFFFOR", "NUMEMP", "SPECGRP"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["CERT", "REPDTE"]).drop_duplicates(["CERT", "REPDTE"]).sort_values(["REPDTE", "CERT"])
    out = df.rename(columns={
        "CERT": "cert", "NAMEFULL": "name", "STNAME": "state", "REPDTE": "date", "ASSET": "assets",
        "DEP": "deposits", "EQ": "equity", "NETINC": "net_income", "ROA": "roa", "ROE": "roe",
        "NIM": "nim", "EFF": "efficiency_ratio", "NONII": "noninterest_income", "INTINC": "interest_income",
        "LNLSNET": "net_loans", "LIAB": "liabilities", "SC": "securities", "SPECGRP": "specialty_group",
        "ESTYMD": "established", "OFFDOM": "offices_domestic", "OFFFOR": "offices_foreign", "NUMEMP": "employees",
    })
    path = os.path.join(DATA_DIR, "fdic_bank_panel.csv")
    out.to_csv(path, index=False)
    print("saved", path, out.shape, flush=True)
    # provenance
    import hashlib
    pv_path = os.path.join(DATA_DIR, "PROVENANCE.json")
    prov = json.load(open(pv_path, encoding="utf-8")) if os.path.exists(pv_path) else []
    sha = hashlib.sha256(open(path, "rb").read()).hexdigest()
    entry = {"file": "fdic_bank_panel.csv", "source": "FDIC BankFind Suite API (Financials)",
             "url": "https://banks.data.fdic.gov/api/financials", "rows": int(len(out)),
             "cols": int(out.shape[1]), "columns": [str(c) for c in out.columns],
             "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S"), "sha256": sha,
             "notes": "美国 FDIC 承保银行 2005–2023 年半年度（6/30 与 12/31）财务面板；assets/equity/deposits/noninterest_income 等为千美元；roa/roe/nim/efficiency_ratio 为百分比数值；cert 为银行证书号"}
    prov = [p for p in prov if p.get("file") != "fdic_bank_panel.csv"] + [entry]
    json.dump(prov, open(pv_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
