# -*- coding: utf-8 -*-
"""下载并整理官方公开数据，作为 50 题的真实数据底座。

数据来源（全部为官方/权威公开渠道）：
1. Kenneth R. French Data Library（达特茅斯学院官方学术数据库）：Fama-French 因子、49 行业组合、25 规模-账面市值比组合、动量因子
2. U.S. Department of the Treasury（美国财政部）：Daily Treasury Par Yield Curve Rates
3. CBOE（芝加哥期权交易所）：VIX 历史日度收盘价
4. Federal Reserve（美联储）：FOMC 会议日历（官方网页）
5. SEC EDGAR XBRL Frames API（美国证监会）：上市公司财务报表面板（2019–2023）
6. FDIC BankFind API（美国联邦存款保险公司）：银行季度财务面板（2005–2023）
7. World Bank Open Data API（世界银行）：国家宏观面板与国别元数据

运行：python scripts/download_official_data.py [--only sec,ff,...]
输出：workspace/data/*.csv 与 workspace/data/PROVENANCE.json
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "workspace", "data")
os.makedirs(DATA_DIR, exist_ok=True)

UA_BROWSER = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
UA_SEC = {"User-Agent": "FinMetric-Agent Research finmetric.research@example.com"}
PROV = []


def fetch(url, headers=None, timeout=90, retries=3, delay=0.2):
    last = None
    for attempt in range(retries):
        try:
            time.sleep(delay)
            req = urllib.request.Request(url, headers=headers or UA_BROWSER)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"下载失败 {url}: {last}")


def record(name, source, url, df, notes=""):
    path = os.path.join(DATA_DIR, name)
    sha = hashlib.sha256(open(path, "rb").read()).hexdigest()
    entry = {
        "file": name, "source": source, "url": url, "rows": int(len(df)),
        "cols": int(df.shape[1]), "columns": [str(c) for c in df.columns],
        "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S"), "sha256": sha, "notes": notes,
    }
    PROV[:] = [p for p in PROV if p.get("file") != name]
    PROV.append(entry)
    print(f"[saved] {name}: {df.shape}  ({notes})")


# ============================================================================
# 1. Ken French Data Library
# ============================================================================
KF_BASE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
KF_HEADERS = ["Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom", "RF"]


def parse_kf_block(text, kind):
    """解析 French CSV：返回 (列名, DataFrame[date, ...])；只取第一个数据块（月度或日度）。"""
    lines = text.replace("\r", "").split("\n")
    date_re = re.compile(r"^\s*(\d{6}|\d{8})\s*,")
    start = None
    for i, ln in enumerate(lines):
        if date_re.match(ln):
            start = i
            break
    if start is None:
        raise ValueError("找不到数据块")
    header = None
    for j in range(start - 1, max(start - 5, -1), -1):
        toks = [t.strip() for t in lines[j].split(",")]
        if any(t in KF_HEADERS for t in toks) or (len(toks) > 2 and toks[1] and not toks[1].replace(".", "").replace("-", "").isdigit()):
            header = toks
            break
    rows = []
    for ln in lines[start:]:
        if not date_re.match(ln):
            break
        rows.append([t.strip() for t in ln.split(",")])
    ncol = len(rows[0])
    if header is None or len(header) < ncol:
        names = ["date"] + [f"v{k}" for k in range(1, ncol)]
    else:
        h = header[:ncol]
        h[0] = "date"
        # French 文件表头可能为空串/日期列名
        names = [x if x else f"v{k}" for k, x in enumerate(h)]
    df = pd.DataFrame(rows, columns=names)
    df = df.loc[:, ~df.columns.duplicated()]
    if kind == "monthly":
        df["date"] = pd.to_datetime(df["date"].astype(str).str.strip(), format="%Y%m", errors="coerce")
    else:
        df["date"] = pd.to_datetime(df["date"].astype(str).str.strip(), format="%Y%m%d", errors="coerce")
    df = df.dropna(subset=["date"])
    for c in df.columns:
        if c != "date":
            df[c] = pd.to_numeric(df[c], errors="coerce")
    # 删除全空列
    df = df.dropna(axis=1, how="all")
    return df


def rename_known(df):
    ren = {"Mkt-RF": "mkt_rf", "SMB": "smb", "HML": "hml", "RMW": "rmw", "CMA": "cma",
           "Mom": "mom", "RF": "rf", "MOM": "mom"}
    out = {}
    for c in df.columns:
        if c == "date":
            out[c] = c
        else:
            key = ren.get(c, str(c).strip())
            out[c] = re.sub(r"[^0-9a-zA-Z_]+", "_", key).strip("_").lower()
    return df.rename(columns=out)


def download_kf():
    # --- 日度 FF3 + 动量 ---
    z = fetch(KF_BASE + "F-F_Research_Data_Factors_daily_CSV.zip")
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        txt = zf.read(zf.namelist()[0]).decode("latin1")
    d3 = rename_known(parse_kf_block(txt, "daily"))
    z2 = fetch(KF_BASE + "F-F_Momentum_Factor_daily_CSV.zip")
    with zipfile.ZipFile(io.BytesIO(z2)) as zf:
        txt2 = zf.read(zf.namelist()[0]).decode("latin1")
    dm = rename_known(parse_kf_block(txt2, "daily"))
    dm = dm.rename(columns={"mom": "mom"})
    if "mom" not in dm.columns:
        dm.columns = ["date", "mom"]
    d3 = d3.merge(dm[["date", "mom"]], on="date", how="left")
    for c in ["mkt_rf", "smb", "hml", "rf", "mom"]:
        if c in d3.columns:
            d3[c] = d3[c] / 100.0  # 转为小数
    d3 = d3[d3["date"] >= "2000-01-01"].sort_values("date").reset_index(drop=True)
    d3.to_csv(os.path.join(DATA_DIR, "ff_factors_daily.csv"), index=False)
    record("ff_factors_daily.csv", "Kenneth R. French Data Library",
           KF_BASE + "F-F_Research_Data_Factors_daily_CSV.zip ; F-F_Momentum_Factor_daily_CSV.zip", d3,
           "日度因子（小数收益）；列：date, mkt_rf, smb, hml, mom, rf；2000-01-01 起")

    # --- 月度 FF3 + FF5 + 动量 ---
    z = fetch(KF_BASE + "F-F_Research_Data_Factors_CSV.zip")
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        txt = zf.read(zf.namelist()[0]).decode("latin1")
    m3 = rename_known(parse_kf_block(txt, "monthly"))
    z = fetch(KF_BASE + "F-F_Research_Data_5_Factors_2x3_CSV.zip")
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        txt = zf.read(zf.namelist()[0]).decode("latin1")
    m5 = rename_known(parse_kf_block(txt, "monthly"))
    z = fetch(KF_BASE + "F-F_Momentum_Factor_CSV.zip")
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        txt = zf.read(zf.namelist()[0]).decode("latin1")
    mm = rename_known(parse_kf_block(txt, "monthly"))
    if "mom" not in mm.columns:
        mm.columns = ["date", "mom"]
    m = m3.merge(m5[["date", "rmw", "cma"]], on="date", how="left").merge(mm[["date", "mom"]], on="date", how="left")
    for c in ["mkt_rf", "smb", "hml", "rmw", "cma", "mom", "rf"]:
        if c in m.columns:
            m[c] = m[c] / 100.0
    m = m[m["date"] >= "1990-01-01"].sort_values("date").reset_index(drop=True)
    m.to_csv(os.path.join(DATA_DIR, "ff_factors_monthly.csv"), index=False)
    record("ff_factors_monthly.csv", "Kenneth R. French Data Library",
           KF_BASE + "F-F_Research_Data_Factors_CSV.zip ; F-F_Research_Data_5_Factors_2x3_CSV.zip ; F-F_Momentum_Factor_CSV.zip",
           m, "月度因子（小数收益）：date, mkt_rf, smb, hml, rmw, cma, mom, rf；1990-01 起")

    # --- 49 行业日度（2000 起，长表）---
    z = fetch(KF_BASE + "49_Industry_Portfolios_daily_CSV.zip", timeout=180)
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        txt = zf.read(zf.namelist()[0]).decode("latin1")
    ind = parse_kf_block(txt, "daily")
    ind = ind[ind["date"] >= "2000-01-01"]
    long = ind.melt(id_vars="date", var_name="industry", value_name="ret").dropna(subset=["ret"])
    long["ret"] = long["ret"] / 100.0
    long = long.sort_values(["industry", "date"]).reset_index(drop=True)
    long.to_csv(os.path.join(DATA_DIR, "ff49_industry_daily.csv"), index=False)
    record("ff49_industry_daily.csv", "Kenneth R. French Data Library", KF_BASE + "49_Industry_Portfolios_daily_CSV.zip",
           long, "49 行业组合日度价值加权收益（小数），长表 date, industry, ret；2000-01 起")

    # --- 25 规模-BM 组合月收益（长表）---
    z = fetch(KF_BASE + "25_Portfolios_5x5_CSV.zip", timeout=180)
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        txt = zf.read(zf.namelist()[0]).decode("latin1")
    p25 = parse_kf_block(txt, "monthly")
    # 列名为 "SMALL LoBM" 等，保留原始名并给 portfolio 标识
    val_cols = [c for c in p25.columns if c != "date"]
    long = p25.melt(id_vars="date", value_name="ret", var_name="portfolio").dropna(subset=["ret"])
    long["ret"] = long["ret"] / 100.0
    long = long[long["date"] >= "1990-01-01"].sort_values(["portfolio", "date"]).reset_index(drop=True)
    long.to_csv(os.path.join(DATA_DIR, "ff25_size_bm_monthly.csv"), index=False)
    record("ff25_size_bm_monthly.csv", "Kenneth R. French Data Library", KF_BASE + "25_Portfolios_5x5_CSV.zip",
           long, "25 个 5×5 规模-账面市值比组合月度收益（小数），长表 date, portfolio, ret；1990-01 起；portfolio 列名形如 'SMALL LoBM'")


# ============================================================================
# 2. U.S. Treasury yields
# ============================================================================
def download_treasury():
    frames = []
    colmap = {"1 Mo": "y1m", "2 Mo": "y2m", "3 Mo": "y3m", "4 Mo": "y4m", "6 Mo": "y6m",
              "1 Yr": "y1y", "2 Yr": "y2y", "3 Yr": "y3y", "5 Yr": "y5y", "7 Yr": "y7y",
              "10 Yr": "y10y", "20 Yr": "y20y", "30 Yr": "y30y"}
    for year in range(2000, 2027):
        url = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
               f"{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv")
        try:
            raw = fetch(url, timeout=60).decode("utf-8-sig", errors="replace")
        except Exception as e:  # noqa: BLE001
            print(f"  treasury {year} skip: {e}")
            continue
        if "Date" not in raw.split("\n")[0]:
            print(f"  treasury {year} unexpected header: {raw[:80]}")
            continue
        df = pd.read_csv(io.StringIO(raw))
        df.columns = [str(c).strip().strip('"') for c in df.columns]
        df = df.rename(columns={c: colmap.get(c, c) for c in df.columns})
        df["date"] = pd.to_datetime(df["Date"], errors="coerce")
        keep = ["date"] + [v for k, v in colmap.items() if v in df.columns]
        df = df[keep]
        for c in keep[1:]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        frames.append(df)
    out = pd.concat(frames, ignore_index=True).dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
    out = out.drop_duplicates(subset=["date"], keep="last")
    out.to_csv(os.path.join(DATA_DIR, "treasury_yields.csv"), index=False)
    record("treasury_yields.csv", "U.S. Department of the Treasury", "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve",
           out, "美国国债日度平价收益率（%，如 4.25 表示 4.25%）；列 y1m..y30y；2000 至今")


# ============================================================================
# 3. CBOE VIX
# ============================================================================
def download_vix():
    raw = fetch("https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv").decode("utf-8-sig")
    df = pd.read_csv(io.StringIO(raw))
    df.columns = [c.strip().lower() for c in df.columns]
    df["date"] = pd.to_datetime(df["date"], format="%m/%d/%Y", errors="coerce")
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    out = df[["date", "close"]].dropna().sort_values("date")
    out = out[out["date"] >= "2000-01-01"].reset_index(drop=True)
    out.to_csv(os.path.join(DATA_DIR, "vix_daily.csv"), index=False)
    record("vix_daily.csv", "Cboe Global Markets (CBOE)", "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv",
           out, "VIX 日度收盘价；2000-01 起")


# ============================================================================
# 4. FOMC meeting dates (Federal Reserve)
# ============================================================================
MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                      "August", "September", "October", "November", "December"], start=1)}


def parse_fomc_text(text, year, pattern):
    rows = []
    for mm in re.finditer(pattern, text):
        mon = MONTHS[mm.group(1)]
        day = int(mm.group(3) or mm.group(2))
        try:
            d = pd.Timestamp(year=year, month=mon, day=day)
        except Exception:
            continue
        rows.append({"meeting_date": d, "year": year, "month": mon,
                     "days": f"{mm.group(2)}-{mm.group(3)}" if mm.group(3) else mm.group(2)})
    return rows


def download_fomc():
    rows = []
    # 2000–2020：逐年历史会议页（官方）
    for year in range(2000, 2021):
        url = f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{year}.htm"
        try:
            html = fetch(url, timeout=60).decode("utf-8", "ignore")
        except Exception as e:  # noqa: BLE001
            print(f"  FOMC {year} page failed: {str(e)[:60]}")
            continue
        text = re.sub(r"<[^>]+>", " ", html)
        text = re.sub(r"&nbsp;", " ", text)
        text = re.sub(r"\s+", " ", text)
        rows.extend(parse_fomc_text(text, year, r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\s+Meeting"))
    # 2025+：当前日历页（只取声明日，排除非会议条目：只认 "Month D-D" 或后接 "Statement"/"Meeting" 的条目）
    try:
        html = fetch("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", timeout=60).decode("utf-8", "ignore")
        text = re.sub(r"<[^>]+>", " ", html)
        text = re.sub(r"&nbsp;", " ", text)
        text = re.sub(r"\s+", " ", text)
        for year in (2021, 2022, 2023, 2024, 2025):
            m = re.search(rf"{year} FOMC Meetings", text)
            if not m:
                continue
            seg = text[m.end(): m.end() + 2500]
            nxt = re.search(r"20\d\d FOMC Meetings", seg)
            if nxt:
                seg = seg[:nxt.start()]
            rows.extend(parse_fomc_text(seg, year, r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})\s*[-–]\s*(\d{1,2})"))
    except Exception as e:  # noqa: BLE001
        print("  FOMC current page failed:", e)
    out = pd.DataFrame(rows).drop_duplicates(subset=["meeting_date"]).sort_values("meeting_date").reset_index(drop=True)
    out = out[out["year"] <= 2025]
    out.to_csv(os.path.join(DATA_DIR, "fomc_dates.csv"), index=False)
    record("fomc_dates.csv", "Board of Governors of the Federal Reserve System",
           "https://www.federalreserve.gov/monetarypolicy/fomchistorical{year}.htm ; https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
           out, "FOMC 会议日期（取会议最后一天/声明日）；2000–2025；由美联储官方历史会议页与日历页解析")


# ============================================================================
# 5. SEC XBRL Frames -> 上市公司年度面板
# ============================================================================
SEC_FRAMES = {
    "Assets": ("CY{y}Q4I", "assets"),
    "Liabilities": ("CY{y}Q4I", "liabilities"),
    "StockholdersEquity": ("CY{y}Q4I", "equity"),
    "AssetsCurrent": ("CY{y}Q4I", "assets_current"),
    "LiabilitiesCurrent": ("CY{y}Q4I", "liabilities_current"),
    "CashAndCashEquivalentsAtCarryingValue": ("CY{y}Q4I", "cash"),
    "AccountsReceivableNetCurrent": ("CY{y}Q4I", "receivables"),
    "PropertyPlantAndEquipmentNet": ("CY{y}Q4I", "ppe"),
    "NetIncomeLoss": ("CY{y}", "net_income"),
    "NetCashProvidedByUsedInOperatingActivities": ("CY{y}", "cfo"),
    "Revenues": ("CY{y}", "revenues_old"),
    "RevenueFromContractWithCustomerExcludingAssessedTax": ("CY{y}", "revenues_new"),
    "DepreciationDepletionAndAmortization": ("CY{y}", "dda"),
}
SEC_YEARS = [2019, 2020, 2021, 2022, 2023]


def download_sec():
    frames = {}
    for tag, (ccp_fmt, col) in SEC_FRAMES.items():
        for y in SEC_YEARS:
            ccp = ccp_fmt.format(y=y)
            url = f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/{ccp}.json"
            try:
                raw = fetch(url, headers=UA_SEC, timeout=90, delay=0.16)
                j = json.loads(raw)
            except Exception as e:  # noqa: BLE001
                print(f"  SEC frame missing {tag} {ccp}: {str(e)[:80]}")
                continue
            rows = [{"cik": int(d["cik"]), "name": d.get("entityName"), "year": y, "val": d.get("val"),
                     "end": d.get("end")} for d in j.get("data", []) if d.get("val") is not None]
            if not rows:
                continue
            df = pd.DataFrame(rows)
            # 同一 cik-year 若因 frame 出现多值，取绝对值最大（并记录）
            df = df.sort_values("val", key=lambda s: s.abs(), ascending=False).drop_duplicates(["cik", "year"])
            frames.setdefault(col, []).append(df.set_index(["cik", "year"])[["val", "name", "end"]].rename(columns={"val": col}))
        print(f"  SEC concept {tag} -> {col} done")
    base = None
    for col, dfs in frames.items():
        d = pd.concat(dfs)
        d = d[~d.index.duplicated(keep="first")]
        base = d[[col]] if base is None else base.join(d[[col]], how="outer")
        if "name" not in base.columns:
            base["name"] = d["name"]
    base = base.reset_index()
    base["revenue"] = base["revenues_new"].fillna(base["revenues_old"]) if "revenues_new" in base.columns else base.get("revenues_old")
    keep = ["cik", "name", "year", "assets", "liabilities", "equity", "assets_current", "liabilities_current",
            "cash", "receivables", "ppe", "net_income", "cfo", "revenue", "dda"]
    for c in keep:
        if c not in base.columns:
            base[c] = np.nan
    base = base[keep].sort_values(["cik", "year"]).reset_index(drop=True)
    base.to_csv(os.path.join(DATA_DIR, "sec_fundamentals_raw.csv"), index=False)
    record("sec_fundamentals_raw.csv", "U.S. SEC EDGAR XBRL Frames API", "https://data.sec.gov/api/xbrl/frames/",
           base, "SEC XBRL Frames 2019–2023 年度面板（USD）；含全部申报主体；revenue = 新准则收入优先、旧准则兜底；未做样本筛选")

    # 分析样本：非金融/正常经营企业筛选（按常见实证口径，可复现）
    df = base.copy()
    for c in ["assets", "liabilities", "equity", "assets_current", "liabilities_current", "cash",
              "receivables", "ppe", "net_income", "cfo", "revenue"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    mask = (df["assets"] >= 10_000_000) & (df["assets"] > 0) & (df["equity"] > 0) & \
           (df["revenue"] > 0) & df[["liabilities", "assets_current", "liabilities_current", "cash",
                                      "receivables", "ppe", "net_income", "cfo", "revenue"]].notna().all(axis=1)
    clean = df[mask].copy()
    clean = clean.sort_values(["cik", "year"]).reset_index(drop=True)
    clean.to_csv(os.path.join(DATA_DIR, "sec_fundamentals_clean.csv"), index=False)
    record("sec_fundamentals_clean.csv", "U.S. SEC EDGAR XBRL Frames API（衍生清洗样本）", "https://data.sec.gov/api/xbrl/frames/",
           clean, "清洗样本：总资产≥$10M、权益>0、营收>0 且核心科目完整；未剔除金融业（XBRL Frames 无 SIC，另见 sec_sic.csv）")

    # 抓取 SIC（行业）用于行业固定效应 / Jones 分组：对清洗样本中 2023 年总资产最大的至多 1400 家公司
    top = clean[clean["year"] == 2023].sort_values("assets", ascending=False).head(1400)
    sic_rows = []
    for i, (cik, name) in enumerate(zip(top["cik"], top["name"]), start=1):
        url = f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json"
        try:
            raw = fetch(url, headers=UA_SEC, timeout=60, delay=0.13)
            j = json.loads(raw)
            sic_rows.append({"cik": int(cik), "name": name, "sic": j.get("sic"), "sic_desc": j.get("sicDescription"),
                             "state": j.get("stateOfIncorporation"), "fiscal_year_end": j.get("fiscalYearEnd")})
        except Exception:
            continue
        if i % 200 == 0:
            print(f"  SEC SIC {i}/{len(top)}")
            pd.DataFrame(sic_rows).to_csv(os.path.join(DATA_DIR, "sec_sic.csv"), index=False)
    sic = pd.DataFrame(sic_rows).drop_duplicates("cik")
    sic["sic"] = pd.to_numeric(sic["sic"], errors="coerce")
    sic["sic2"] = (sic["sic"] // 100).astype("Int64")
    sic["industry"] = sic["sic_desc"]
    sic.to_csv(os.path.join(DATA_DIR, "sec_sic.csv"), index=False)
    record("sec_sic.csv", "U.S. SEC EDGAR Submissions API", "https://data.sec.gov/submissions/",
           sic, "2023 年总资产前 1400 家公司的 SIC 行业代码（用于行业分组与固定效应；其余公司行业缺失）")

    merged = clean.merge(sic[["cik", "sic", "sic2", "industry"]], on="cik", how="left")
    merged.to_csv(os.path.join(DATA_DIR, "sec_fundamentals_industry.csv"), index=False)
    record("sec_fundamentals_industry.csv", "SEC XBRL Frames + Submissions（合并）", "https://data.sec.gov/",
           merged, "清洗样本左连接 SIC 行业；sic2 为两位 SIC 行业码；未匹配公司的行业为空")


# ============================================================================
# 6. FDIC BankFind financials
# ============================================================================
FDIC_FIELDS = ("CERT,NAMEFULL,STNAME,REPDTE,ASSET,DEP,EQ,NETINC,ROA,ROE,NIM,EFF,NONII,INTINC,LNLSNET,"
               "LIAB,SC,SPECGRP,ESTYMD,OFFDOM,OFFFOR,NUMEMP")


def download_fdic():
    rows = []
    dates = [f"{y}{m:02d}{d:02d}" for y in range(2005, 2024) for (m, d) in ((3, 31), (6, 30), (9, 30), (12, 31))]
    # 只取每年 Q2 与 Q4 以控制体积：Q2 (0630) 与 Q4 (1231)
    dates = [f"{y}{md}" for y in range(2005, 2024) for md in ("0630", "1231")]
    for rep in dates:
        offset = 0
        while True:
            url = ("https://banks.data.fdic.gov/api/financials?filters=REPDTE:" + rep +
                   "&fields=" + FDIC_FIELDS + f"&limit=10000&offset={offset}&format=json&download=true")
            try:
                raw = fetch(url, timeout=120, delay=0.15)
                j = json.loads(raw)
            except Exception as e:  # noqa: BLE001
                print(f"  FDIC {rep} offset {offset} failed: {str(e)[:80]}")
                break
            data = j.get("data", [])
            if not data:
                break
            rows.extend([d.get("data", {}) for d in data])
            total = j.get("meta", {}).get("total", 0)
            offset += len(data)
            if offset >= total:
                break
        if rep.endswith("1231"):
            print(f"  FDIC {rep} cumulative rows {len(rows)}")
    df = pd.DataFrame(rows)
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
    out.to_csv(os.path.join(DATA_DIR, "fdic_bank_panel.csv"), index=False)
    record("fdic_bank_panel.csv", "FDIC BankFind Suite API (Financials)", "https://banks.data.fdic.gov/api/financials",
           out, "美国 FDIC 承保银行 2005–2023 年半年度（6/30 与 12/31）财务面板；assets/equity/deposits/noninterest_income 等为千美元；roa/roe/nim/efficiency_ratio 为百分比数值；cert 为银行证书号")


# ============================================================================
# 7. World Bank macro panel
# ============================================================================
WB_INDICATORS = {
    "NY.GDP.PCAP.CD": "gdp_pc",
    "NY.GDP.MKTP.KD.ZG": "gdp_growth",
    "FP.CPI.TOTL.ZG": "inflation",
    "NE.TRD.GNFS.ZS": "trade_openness",
    "SP.POP.TOTL": "population",
    "SL.UEM.TOTL.ZS": "unemployment",
    "NE.GDI.TOTL.ZS": "gfcf",
}


def download_worldbank():
    meta_raw = fetch("https://api.worldbank.org/v2/country?format=json&per_page=400").decode("utf-8")
    pages = json.loads(meta_raw)
    meta = pd.DataFrame(pages[1])
    meta = meta[["id", "iso2Code", "name", "region", "incomeLevel", "capitalCity", "latitude", "longitude"]].copy()
    meta["region"] = meta["region"].apply(lambda x: x.get("value") if isinstance(x, dict) else None)
    meta["income_level"] = meta["incomeLevel"].apply(lambda x: x.get("value") if isinstance(x, dict) else None)
    meta["region"] = meta["region"].astype(str).str.strip()
    meta = meta[meta["region"].notna() & (meta["region"] != "Aggregates") & (meta["region"] != "")]
    meta = meta.rename(columns={"id": "iso3", "iso2Code": "country_code", "name": "country_name"})
    # 只用 ISO3 作为合并键（World Bank 数据端点用 iso3）
    countries = meta["iso3"].dropna().tolist()
    # 分块请求（每块 60 个国家）
    frames = []
    for ind_id, col in WB_INDICATORS.items():
        rows = []
        for i in range(0, len(countries), 60):
            chunk = ";".join(countries[i:i + 60])
            url = (f"https://api.worldbank.org/v2/country/{chunk}/indicator/{ind_id}"
                   "?format=json&per_page=20000&date=2000:2024")
            for attempt in range(3):
                try:
                    raw = fetch(url, timeout=90, delay=0.15)
                    j = json.loads(raw)
                    if isinstance(j, list) and len(j) > 1 and j[1]:
                        rows.extend(j[1])
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"  WB {ind_id} chunk {i} retry: {str(e)[:60]}")
                    time.sleep(1)
        d = pd.DataFrame(rows)
        if d.empty:
            continue
        d = d[["countryiso3code", "date", "value"]].rename(columns={"countryiso3code": "iso3", "date": "year", "value": col})
        d["year"] = pd.to_numeric(d["year"], errors="coerce")
        d[col] = pd.to_numeric(d[col], errors="coerce")
        frames.append(d.dropna(subset=["year"]))
        print(f"  WB indicator {ind_id} -> {col}: {len(d)} rows")
    panel = frames[0]
    for f in frames[1:]:
        panel = panel.merge(f, on=["iso3", "year"], how="outer")
    panel = panel.merge(meta[["iso3", "country_code", "country_name", "region", "income_level"]], on="iso3", how="left")
    panel["year"] = panel["year"].astype(int)
    panel = panel.sort_values(["iso3", "year"]).reset_index(drop=True)
    panel.to_csv(os.path.join(DATA_DIR, "wb_macro_panel.csv"), index=False)
    record("wb_macro_panel.csv", "World Bank Open Data API", "https://api.worldbank.org/v2/",
           panel, "2000–2024 国家-年度宏观面板（iso3, year, gdp_pc 现价美元, gdp_growth 年增长率%, inflation 消费者价格通胀%, trade_openness 贸易占GDP%, population, unemployment 占劳动力%, gfcf 资本形成占GDP%）")
    meta.to_csv(os.path.join(DATA_DIR, "wb_country_meta.csv"), index=False)
    record("wb_country_meta.csv", "World Bank Open Data API", "https://api.worldbank.org/v2/country",
           meta, "国家元数据：country_code, iso3, country_name, region, income_level, capitalCity, 经纬度")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="逗号分隔：kf,treasury,vix,fomc,sec,fdic,wb")
    args = ap.parse_args()
    only = set(x.strip() for x in args.only.split(",") if x.strip())
    global PROV
    prov_path = os.path.join(DATA_DIR, "PROVENANCE.json")
    if os.path.exists(prov_path):
        try:
            PROV = json.load(open(prov_path, encoding="utf-8"))
        except Exception:
            PROV = []
    steps = [("kf", download_kf), ("treasury", download_treasury), ("vix", download_vix),
             ("fomc", download_fomc), ("sec", download_sec), ("fdic", download_fdic), ("wb", download_worldbank)]
    for key, fn in steps:
        if only and key not in only:
            continue
        print(f"\n=== {key} ===")
        t0 = time.time()
        fn()
        print(f"=== {key} done in {time.time() - t0:.1f}s ===")
        json.dump(PROV, open(prov_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n完成。数据目录：", DATA_DIR)


if __name__ == "__main__":
    main()
