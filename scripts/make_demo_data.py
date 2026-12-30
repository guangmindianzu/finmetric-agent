# -*- coding: utf-8 -*-
"""生成演示数据（固定随机种子，可复现）。运行：python scripts/make_demo_data.py"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "workspace", "demo")
os.makedirs(DEMO, exist_ok=True)


def save(df, name):
    path = os.path.join(DEMO, name)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"wrote {name}: {df.shape}")


def make_did_demo():
    rows = [
        ("C1", 0, 0, 8), ("C1", 0, 1, 9), ("C2", 0, 0, 10), ("C2", 0, 1, 11),
        ("T1", 1, 0, 10), ("T1", 1, 1, 13), ("T2", 1, 0, 12), ("T2", 1, 1, 15),
    ]
    df = pd.DataFrame(rows, columns=["firm", "treated", "post", "y"])
    save(df, "did_demo.csv")


def make_firm_panel():
    rng = np.random.default_rng(2026)
    n_firm, years = 60, list(range(2018, 2024))
    rows = []
    fe = rng.normal(0, 0.5, n_firm)
    for i in range(n_firm):
        treated = 1 if i < 30 else 0
        for t in years:
            post = 1 if t >= 2021 else 0
            policy = treated * post
            size = rng.normal(22, 1.2)
            lev = rng.uniform(0.2, 0.7)
            roa = 0.05 + 0.02 * policy + 0.004 * (size - 22) - 0.03 * (lev - 0.45) \
                  + fe[i] + 0.01 * (t - 2018) + rng.normal(0, 0.015)
            rows.append({"firm_id": f"F{i+1:03d}", "year": t, "roa": round(roa, 5),
                         "policy": policy, "treated": treated, "post": post,
                         "size": round(size, 4), "lev": round(lev, 4)})
    save(pd.DataFrame(rows), "firm_panel.csv")


def make_city_panel():
    rng = np.random.default_rng(2027)
    n_city, years = 40, list(range(2010, 2020))
    cohorts = [0] * 12 + [2014] * 10 + [2016] * 9 + [2018] * 9
    rng.shuffle(cohorts)
    rows = []
    for i, ft in enumerate(cohorts):
        fe = rng.normal(0, 0.3)
        for t in years:
            ever = 1 if ft > 0 else 0
            post = 1 if (ft > 0 and t >= ft) else 0
            k = (t - ft) if ft > 0 else None
            eff = max(0, (t - ft + 1)) * 0.4 if (ft > 0 and t >= ft) else 0.0
            y = 2.0 + eff + fe + 0.02 * (t - 2010) + rng.normal(0, 0.25)
            rows.append({"city_id": f"C{i+1:02d}", "year": t, "y": round(y, 5),
                         "first_treat": ft, "treated": ever, "post": post,
                         "event_time": k})
    save(pd.DataFrame(rows), "city_panel.csv")


def make_psm_demo():
    rng = np.random.default_rng(2028)
    n = 500
    size = rng.normal(22, 1.5, n)
    lev = rng.uniform(0.15, 0.75, n)
    roa = rng.normal(0.04, 0.03, n)
    lin = -0.8 * (size - 22) + 2.5 * (lev - 0.45) + 8 * (roa - 0.04)
    ps_true = 1 / (1 + np.exp(-lin))
    treat = (rng.uniform(0, 1, n) < ps_true).astype(int)
    y = 1.0 + 1.2 * treat + 0.15 * (size - 22) + 0.8 * (roa - 0.04) + 0.5 * (lev - 0.45) + rng.normal(0, 0.6, n)
    df = pd.DataFrame({"firm_id": [f"P{i+1:03d}" for i in range(n)], "treat": treat,
                       "size": size.round(4), "lev": lev.round(4), "roa": roa.round(5),
                       "y": y.round(5)})
    save(df, "psm_demo.csv")


def make_iv_demo():
    rng = np.random.default_rng(2029)
    n = 500
    w = rng.normal(0, 1, n)
    z1 = rng.normal(0, 1, n)
    z2 = rng.normal(0, 1, n)
    u = rng.normal(0, 1, n)
    x = 0.9 * z1 + 0.7 * z2 + 0.3 * w + 0.8 * u + rng.normal(0, 0.5, n)
    y = 2.0 + 1.5 * x + 0.6 * w + 1.0 * u + rng.normal(0, 0.6, n)
    df = pd.DataFrame({"firm_id": [f"I{i+1:03d}" for i in range(n)], "y": y.round(5),
                       "x": x.round(5), "z1": z1.round(5), "z2": z2.round(5), "w": w.round(5)})
    save(df, "iv_demo.csv")


def make_merge_demo():
    rng = np.random.default_rng(2030)
    left = pd.DataFrame({
        "firm_id": [f"M{i:02d}" for i in range(1, 31) for _ in (2019, 2020)],
        "year": [y for _ in range(1, 31) for y in (2019, 2020)],
        "roa": rng.normal(0.05, 0.03, 60).round(5),
    })
    ids = [f"M{i:02d}" for i in range(1, 31)]
    # 右表缺少 M30，且多出左表没有的 M31/M32
    right_ids = ids[:-1] + ["M31", "M32"]
    right = pd.DataFrame({
        "firm_id": [f for f in right_ids for _ in (2019, 2020)],
        "year": [y for _ in right_ids for y in (2019, 2020)],
        "size": rng.normal(22, 1.2, len(right_ids) * 2).round(4),
        "lev": rng.uniform(0.2, 0.7, len(right_ids) * 2).round(4),
    })
    save(left, "merge_left.csv")
    save(right, "merge_right.csv")
    # 右表带重复键（同公司同年度两条记录）的版本，用于演示 fan-out 与 validate 失败
    dup = pd.concat([right, right.iloc[[0, 1]].assign(size=right.iloc[[0, 1]]["size"] + 1.0)], ignore_index=True)
    save(dup, "merge_right_dup.csv")


def make_earnings_demo():
    rng = np.random.default_rng(2031)
    industries = ["C1", "C2", "C3"]
    rows = []
    for i in range(36):
        ind = industries[i % 3]
        firm = f"E{i+1:03d}"
        assets_prev = rng.uniform(800, 3000)
        revenue_prev = assets_prev * rng.uniform(0.5, 1.1)
        rec_prev = revenue_prev * rng.uniform(0.08, 0.2)
        for year in range(2015, 2021):
            growth = rng.uniform(0.02, 0.15)
            assets = assets_prev * (1 + growth) + rng.normal(0, 30)
            revenue = revenue_prev * (1 + growth) + rng.normal(0, 40)
            rec = revenue * rng.uniform(0.08, 0.2)
            ppe = assets * rng.uniform(0.2, 0.5)
            d_rev = revenue - revenue_prev
            d_rec = rec - rec_prev
            eps = rng.normal(0, 0.015) + (0.03 if (i % 9 == 0) else 0.0)  # 部分公司有正向可操控应计
            ta_scaled = 0.02 + 0.08 * (1.0 / assets_prev) + 0.10 * ((d_rev - d_rec) / assets_prev) \
                        - 0.06 * (ppe / assets_prev) + eps
            ta = ta_scaled * assets_prev
            cfo = 0.09 * assets_prev + rng.normal(0, 0.015 * assets_prev)
            ni = cfo + ta
            rows.append({"firm_id": firm, "year": year, "industry": ind,
                         "assets": round(assets, 2), "ni": round(ni, 2), "cfo": round(cfo, 2),
                         "revenue": round(revenue, 2), "rec": round(rec, 2), "ppe": round(ppe, 2)})
            assets_prev, revenue_prev, rec_prev = assets, revenue, rec
    save(pd.DataFrame(rows), "earnings_demo.csv")


if __name__ == "__main__":
    make_did_demo()
    make_firm_panel()
    make_city_panel()
    make_psm_demo()
    make_iv_demo()
    make_merge_demo()
    make_earnings_demo()
