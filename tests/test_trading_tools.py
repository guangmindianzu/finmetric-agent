# -*- coding: utf-8 -*-
"""CSMAR 月/日个股交易数据（TRD_Mnth/TRD_Dalyr）与 N05/N14 收益侧工具的回归测试。"""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from agent.config import load_config  # noqa: E402
from agent.memory import RunMemory  # noqa: E402
from agent.tools import REGISTRY, execute_tool  # noqa: E402

WS = os.path.join(ROOT, "workspace")


class Ctx:
    def __init__(self, tmp):
        self.workspace = WS
        self.derived_dir = os.path.join(tmp, "derived")
        os.makedirs(self.derived_dir, exist_ok=True)
        self.run_dir = os.path.join(tmp, "run")
        os.makedirs(self.run_dir, exist_ok=True)
        self.cfg = load_config()
        self.memory = RunMemory("trd", "trd", WS)
        self.current_step = 1


class TestTradingTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="finmetric_trd_")
        cls.ctx = Ctx(cls.tmp)

    def call(self, name, **args):
        return execute_tool(name, args, self.ctx)

    def test_registry_and_files(self):
        self.assertIn("amihud_illiq", REGISTRY)
        self.assertIn("accrual_anomaly_test", REGISTRY)
        for fn in ["csmar/trd_mnth/TRD_Mnth.csv", "csmar/trd_mnth/TRD_Mnth.xlsx",
                   "csmar/trd_mnth_annual.csv", "csmar/trd_dalyr_annual_2009_2013.csv"]:
            self.assertTrue(os.path.exists(os.path.join(WS, "data", fn)), fn)
        # 原始月度表覆盖 1990-12~2026-11、965,204 行、无重复
        import pandas as pd
        p = os.path.join(WS, "data", "csmar", "trd_mnth", "TRD_Mnth.csv")
        with open(p, encoding="utf-8") as f:
            self.assertEqual(sum(1 for _ in f) - 1, 965204)

    def test_amihud_illiq(self):
        r = self.call("amihud_illiq", path="data/csmar/trd_mnth/TRD_Mnth.csv",
                      merge_with="data/csmar/china_annual_panel.csv",
                      daily_path="data/csmar/trd_dalyr_annual_2009_2013.csv")
        self.assertTrue(r["ok"], r.get("error"))
        d = r["data"]
        self.assertEqual(d["sample"]["n"], 60596)
        self.assertEqual(d["sample"]["firms"], 5635)
        raw = d["raw"]
        self.assertAlmostEqual(raw["mean"], 0.0400, delta=0.0005)
        self.assertAlmostEqual(raw["median"], 0.0012, delta=0.0002)
        self.assertAlmostEqual(raw["sd"], 6.5803, delta=0.02)
        self.assertAlmostEqual(raw["p99"], 0.0457, delta=0.001)
        self.assertAlmostEqual(raw["max"], 1587.4110, delta=0.1)
        self.assertEqual(d["extreme_top5"][0]["Stkcd"], "000736")
        self.assertEqual(d["extreme_top5"][0]["year"], 2007)
        w = d["winsor_1_99_by_year"]
        self.assertAlmostEqual(w["mean"], 0.0035, delta=0.0003)
        self.assertAlmostEqual(w["max"], 0.1925, delta=0.002)
        mg = d["merge_diag"]
        self.assertEqual(mg["panel_rows"], 58797)
        self.assertEqual(mg["panel_dup"], 0)
        self.assertEqual(mg["matched_rows"], 50687)
        self.assertAlmostEqual(mg["match_rate"], 0.8621, delta=0.001)
        dr = d["daily_robustness"]
        self.assertEqual(dr["merged_firm_years"], 10039)
        self.assertAlmostEqual(dr["corr_levels_pearson"], 0.8697, delta=0.005)
        self.assertAlmostEqual(dr["corr_levels_spearman"], 0.5335, delta=0.005)
        self.assertTrue(os.path.exists(os.path.join(WS, d["output_path"])))

    def test_accrual_anomaly_test(self):
        da = self.call("estimate_discretionary_accruals", path="data/csmar/china_annual_panel.csv",
                       firm="Stkcd", year="year", assets="assets", net_income="net_income", cfo="cfo",
                       revenue="revenue", receivables="receivables", ppe="ppe", winsorize=True)
        self.assertTrue(da["ok"], da.get("error"))
        self.assertEqual(da["data"]["n_used"], 51814)
        self.assertAlmostEqual(da["data"]["da_summary"]["median"], 0.0012, delta=0.0003)
        self.assertAlmostEqual(da["data"]["da_summary"]["sd"], 0.0870, delta=0.002)
        self.assertAlmostEqual(da["data"]["da_summary"]["mean_absDA"], 0.0588, delta=0.002)
        self.assertAlmostEqual(da["data"]["da_summary"]["n_positive"] / da["data"]["n_used"], 0.5085, delta=0.003)
        r = self.call("accrual_anomaly_test", path=da["data"]["output_path"],
                      trading_path="data/csmar/trd_mnth_annual.csv")
        self.assertTrue(r["ok"], r.get("error"))
        m = r["data"]["main"]
        self.assertEqual(m["sample"]["n"], 45004)
        self.assertEqual(m["sample"]["firms"], 5419)
        ds = m["da_sort"]
        self.assertAlmostEqual(ds["ew_deciles"][0], 0.1056, delta=0.003)
        self.assertAlmostEqual(ds["ew_deciles"][9], 0.0824, delta=0.003)
        self.assertAlmostEqual(ds["ew_spread_D10_D1"], -0.0232, delta=0.002)
        self.assertAlmostEqual(ds["ew_t"], -1.49, delta=0.1)
        self.assertAlmostEqual(ds["vw_spread_D10_D1"], -0.0266, delta=0.002)
        self.assertAlmostEqual(ds["spearman_ew"], -0.867, delta=0.02)
        self.assertAlmostEqual(m["accr_sort"]["ew_spread_D10_D1"], -0.0067, delta=0.002)
        self.assertAlmostEqual(m["fm_da"]["coef"], -0.0882, delta=0.003)
        self.assertAlmostEqual(m["fm_da"]["nw_t"], -2.05, delta=0.1)
        self.assertAlmostEqual(m["fm_da"]["nw_p"], 0.0404, delta=0.01)
        self.assertAlmostEqual(m["fm_accr"]["coef"], -0.0231, delta=0.003)
        rob = r["data"]["robust_all_nmonth"]
        self.assertEqual(rob["sample_n"], 48548)
        self.assertAlmostEqual(rob["fm_da_coef"], -0.0825, delta=0.003)
        sup = r["data"]["supplementary_fm_roa_next"]
        self.assertAlmostEqual(sup["mean_coef"], -0.1104, delta=0.005)

    def test_rubrics_rebuilt(self):
        qs = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(ROOT, "eval", "questions_new.jsonl"), encoding="utf-8")}
        self.assertIn("Amihud", qs["N05"]["question"])
        self.assertIn("accrual_anomaly_test", qs["N05"]["question"] + qs["N14"]["question"])
        for qid in ["N05", "N14"]:
            rb = json.load(open(os.path.join(ROOT, "eval", "rubrics_new", qid + ".json"), encoding="utf-8"))
            self.assertEqual(len(rb["items"]), 18)
            self.assertAlmostEqual(sum(i["points"] for i in rb["items"]), 100.0, delta=0.01)


if __name__ == "__main__":
    unittest.main()
