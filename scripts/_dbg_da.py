# -*- coding: utf-8 -*-
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from agent.config import load_config
from agent.memory import RunMemory
from agent.tools import execute_tool

WS = os.path.join(ROOT, "workspace")
tmp = tempfile.mkdtemp(prefix="fin_dbg_")


class Ctx:
    workspace = WS
    derived_dir = os.path.join(tmp, "derived")
    run_dir = os.path.join(tmp, "run")
    cfg = load_config()
    memory = RunMemory("t", "t", WS)
    current_step = 1


os.makedirs(Ctx.derived_dir, exist_ok=True); os.makedirs(Ctx.run_dir, exist_ok=True)
r2 = execute_tool("estimate_discretionary_accruals", {
    "path": "data/csmar/china_annual_panel.csv", "firm": "Stkcd", "year": "year",
    "assets": "assets", "net_income": "net_income", "cfo": "cfo", "revenue": "revenue",
    "receivables": "receivables", "ppe": "ppe", "winsorize": True}, Ctx())
print("tool da_summary", r2["data"]["da_summary"])
print("tool n_groups", r2["data"]["n_groups_used"], "median_r2", r2["data"]["median_group_r2"])
print("tool by_year first", r2["data"]["by_year"][:2])
o = json.load(open(os.path.join(ROOT, "eval", "results", "new_N_solution.json"), encoding="utf-8"))["N14"]
print("ref jones", o["jones"]["n"], o["jones"]["DA_median"], o["jones"]["DA_sd"], o["jones"]["mean_abs_DA"], o["jones"]["DA_pos_share"])
print("tool n_used", r2["data"]["n_used"])
