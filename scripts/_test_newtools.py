# -*- coding: utf-8 -*-
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from agent.config import load_config
from agent.memory import RunMemory
from agent.tools import execute_tool

WS = os.path.join(ROOT, "workspace")
tmp = tempfile.mkdtemp(prefix="fin_tool_")


class Ctx:
    workspace = WS
    derived_dir = os.path.join(tmp, "derived")
    run_dir = os.path.join(tmp, "run")
    cfg = load_config()
    memory = RunMemory("t", "t", WS)
    current_step = 1


os.makedirs(Ctx.derived_dir, exist_ok=True)
os.makedirs(Ctx.run_dir, exist_ok=True)
ctx = Ctx()
r = execute_tool("amihud_illiq", {"path": "data/csmar/trd_mnth/TRD_Mnth.csv",
                                  "merge_with": "data/csmar/china_annual_panel.csv",
                                  "daily_path": "data/csmar/trd_dalyr_annual_2009_2013.csv"}, ctx)
print("amihud ok", r["ok"], r.get("error"))
d = r["data"]
print("sample", d["sample"])
print("raw", d["raw"])
print("win", d["winsor_1_99_by_year"])
print("top", d["extreme_top5"][:2])
print("merge", d.get("merge_diag"))
print("daily", d.get("daily_robustness"))
print("summary", r["summary"])
print("warnings", r["warnings"])

r2 = execute_tool("estimate_discretionary_accruals", {
    "path": "data/csmar/china_annual_panel.csv", "firm": "Stkcd", "year": "year",
    "assets": "assets", "net_income": "net_income", "cfo": "cfo", "revenue": "revenue",
    "receivables": "receivables", "ppe": "ppe", "winsorize": True}, ctx)
print("da ok", r2["ok"], r2.get("error"), r2.get("summary"))
da_path = r2["data"]["output_path"]
print("da_path", da_path)
r3 = execute_tool("accrual_anomaly_test", {"path": da_path,
                                           "trading_path": "data/csmar/trd_mnth_annual.csv"}, ctx)
print("anom ok", r3["ok"], r3.get("error"))
m = r3["data"]["main"]
print("sample", m["sample"])
print("da_sort ew", m["da_sort"]["ew_deciles"])
print("da_sort vw", m["da_sort"]["vw_deciles"], m["da_sort"]["vw_spread_D10_D1"], m["da_sort"]["vw_t"])
print("da spread", m["da_sort"]["ew_spread_D10_D1"], m["da_sort"]["ew_t"], "rho", m["da_sort"]["spearman_ew"])
print("accr spread", m["accr_sort"]["ew_spread_D10_D1"], m["accr_sort"]["ew_t"], m["accr_sort"]["vw_spread_D10_D1"], m["accr_sort"]["vw_t"])
print("fm_da", {k: v for k, v in m["fm_da"].items() if k != "yearly"})
print("fm_accr", {k: v for k, v in m["fm_accr"].items() if k != "yearly"})
print("robust", r3["data"].get("robust_all_nmonth"))
print("supp", r3["data"].get("supplementary_fm_roa_next"))
print("summary", r3["summary"])
