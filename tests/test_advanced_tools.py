# -*- coding: utf-8 -*-
"""第二阶段新增工具与评分器规则的回归测试（基于真实官方派生数据）。"""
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
from eval.grader import grade  # noqa: E402

WS = os.path.join(ROOT, "workspace")


class Ctx:
    def __init__(self, tmp):
        self.workspace = WS
        self.derived_dir = os.path.join(tmp, "derived")
        os.makedirs(self.derived_dir, exist_ok=True)
        self.run_dir = os.path.join(tmp, "run")
        os.makedirs(self.run_dir, exist_ok=True)
        self.cfg = load_config()
        self.memory = RunMemory("adv", "adv", WS)
        self.current_step = 1


class TestAdvancedTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="finmetric_adv_")
        cls.ctx = Ctx(cls.tmp)

    def call(self, name, **args):
        return execute_tool(name, args, self.ctx)

    def test_registry_and_data_files(self):
        expected = {"factor_regression", "fama_macbeth", "event_study", "ts_diagnostics", "cointegration_test",
                    "var_granger", "garch_model", "rdd_estimate", "synthetic_control", "read_text"}
        self.assertTrue(expected.issubset(set(REGISTRY)))
        for fn in ["ff25_size_bm_monthly.csv", "ff_factors_monthly.csv", "ff49_industry_daily.csv",
                   "fdic_rdd_2013.csv", "wb_macro_panel.csv", "sim_staggered_did.csv", "paper_cards/P037.md"]:
            self.assertTrue(os.path.exists(os.path.join(WS, "data", fn)), fn)

    def test_factor_regression(self):
        r = self.call("factor_regression", path="data/ff25_size_bm_monthly.csv", date="date", ret="ret",
                      where="portfolio == 'SMALL LoBM'", factors=["mkt_rf"], factor_data="data/ff_factors_monthly.csv",
                      start="1990-01-01", end="2024-12-31")
        self.assertTrue(r["ok"], r.get("error"))
        d = r["data"]
        self.assertEqual(d["n"], 420)
        self.assertAlmostEqual(d["alpha_annualized"], -0.0874, delta=0.005)
        self.assertAlmostEqual(d["r2"], 0.5750, delta=0.01)
        r2 = self.call("factor_regression", path="data/ff25_size_bm_monthly.csv", date="date", ret="ret",
                       where="portfolio == 'SMALL LoBM'", factors=["mkt_rf", "smb", "hml"],
                       factor_data="data/ff_factors_monthly.csv", start="1990-01-01", end="2024-12-31")
        self.assertAlmostEqual(r2["data"]["r2"], 0.8810, delta=0.01)
        self.assertAlmostEqual(r2["data"]["alpha_annualized"], -0.0708, delta=0.005)

    def test_event_study_entity_results(self):
        r = self.call("event_study", path="data/ff49_industry_daily.csv", date="date", ret="ret", entity="industry",
                      event_dates=["2023-03-10"], factors_data="data/ff_factors_daily.csv", model="market",
                      est_window=[-120, -11], event_window=[0, 3])
        self.assertTrue(r["ok"], r.get("error"))
        d = r["data"]
        self.assertEqual(d["n_obs_used"], 49)
        banks = next(x for x in d["entity_results"] if x["entity"] == "Banks")
        self.assertAlmostEqual(banks["car"], -0.06028, delta=0.005)
        self.assertEqual(banks["rank_worst"], 8)
        self.assertAlmostEqual(d["car_mean"], -0.02075, delta=0.004)

    def test_time_series_tools(self):
        r = self.call("ts_diagnostics", path="data/macro_ts_monthly.csv", date="date", columns=["y10y", "log_vix"])
        self.assertTrue(r["ok"], r.get("error"))
        rec = {x["variable"]: x for x in r["data"]["records"]}
        self.assertEqual(rec["y10y"]["integration_order"], 1)
        self.assertEqual(rec["log_vix"]["integration_order"], 0)
        c = self.call("cointegration_test", path="data/macro_ts_monthly.csv", date="date", y="y10y", x="y30y")
        self.assertTrue(c["ok"], c.get("error"))
        self.assertAlmostEqual(c["data"]["eg_p"], 0.3874, delta=0.03)
        self.assertFalse(c["data"]["reject_no_cointegration_5pct"])
        g = self.call("garch_model", path="data/ff_factors_daily.csv", date="date", ret="mkt_rf", p=1, q=1, dist="t",
                      start="2000-01-01", end="2024-12-31")
        self.assertTrue(g["ok"], g.get("error"))
        self.assertAlmostEqual(g["data"]["persistence"], 0.9934, delta=0.003)
        v = self.call("var_granger", path="data/macro_ts_monthly.csv", date="date",
                      columns=["d_y10", "d_y2", "d_log_vix"], maxlag=6, ic="bic")
        self.assertTrue(v["ok"], v.get("error"))
        self.assertEqual(v["data"]["selected_lag"], 1)
        self.assertTrue(v["data"]["stable"])
        hit = next(x for x in v["data"]["granger_tests"] if x["causing"] == "d_log_vix" and x["caused"] == "d_y10")
        self.assertAlmostEqual(hit["p"], 0.0404, delta=0.01)

    def test_rdd_and_synthetic_control(self):
        r = self.call("rdd_estimate", path="data/fdic_rdd_2013.csv", y="fee_share", running="assets",
                      cutoff=10000000, placebo=True, density=True)
        self.assertTrue(r["ok"], r.get("error"))
        self.assertAlmostEqual(r["data"]["main"]["estimate"], -0.01047, delta=0.003)
        self.assertAlmostEqual(r["data"]["main"]["p"], 0.1018, delta=0.03)
        self.assertAlmostEqual(r["data"]["density_test"]["p"], 0.0832, delta=0.02)
        oecd = ["AUS", "CAN", "DEU", "FRA", "ITA", "JPN", "KOR", "NLD", "ESP", "SWE", "CHE", "NZL", "IRL",
                "FIN", "BEL", "AUT", "NOR", "DNK", "PRT", "ISR"]
        s = self.call("synthetic_control", path="data/wb_macro_panel.csv", unit="iso3", time="year", outcome="gdp_pc",
                      treated_unit="GBR", treat_time="2016", donors=oecd)
        self.assertTrue(s["ok"], s.get("error"))
        d = s["data"]
        self.assertAlmostEqual(d["pre_r2"], 0.887, delta=0.03)
        self.assertAlmostEqual(d["ratio_post_pre_rmspe"], 8.15, delta=0.5)
        self.assertAlmostEqual(d["weights"][0]["weight"], 0.5117, delta=0.05)
        self.assertEqual(d["placebo"]["rank"], 5)

    def test_iv_and_panel_cluster_col(self):
        r = self.call("iv_2sls", path="data/sec_peer_iv.csv", y="roa_w", endog=["leverage_w"],
                      instruments=["peer_leverage", "peer_cash"], exog=["log_assets", "sales_growth_w"],
                      cov_type="robust")
        self.assertTrue(r["ok"], r.get("error"))
        fs = r["data"]["first_stage"][0]
        self.assertAlmostEqual(fs["f_stat"], 89.37, delta=4)
        self.assertLess(r["data"]["overid_test"]["p"], 0.01)
        p = self.call("panel_model", path="data/sec_panel.csv", y="roa", x=["leverage", "log_assets"],
                      entity="cik", time="year", model="fe", cluster_col="sic2", tests=False)
        self.assertTrue(p["ok"], p.get("error"))
        self.assertIn("sic2", p["data"]["cov_type"])


class TestGraderV2(unittest.TestCase):
    def _run(self, evidence_numbers, answer="", verification=None, tool_ok=None, events=None):
        return {
            "run_id": "t", "question": "q", "answer": answer, "key_results": [],
            "assumptions": [], "limitations": [], "verification": verification or {"status": "pass", "checks": [], "evidence": {}},
            "memory": {"plan": [{"id": 1, "step": "a", "status": "done"}], "datasets": {}, "facts": []},
            "events": events or [], "tool_ok": tool_ok or [], "tool_all": tool_ok or [], "artifacts": [],
            "evidence_numbers": evidence_numbers, "info": {}, "result": {}, "status": "done",
        }

    def test_numeric_evidence_scope_and_propagation(self):
        ev = [(2.0, "key_results[0]", None, 0), (2.0, "step2.did_estimate.data.estimate", 2, 1),
              (999.0, "answer", None, 2)]
        rubric = {"question_id": "T", "max_score": 100, "items": [
            {"id": "S2.1", "step": "S2", "desc": "样本量正确=5", "points": 40, "check": {"type": "numeric", "expected": 5.0, "abs_tol": 0.01}},
            {"id": "S5.1", "step": "S5", "desc": "依赖样本项的核心数值", "points": 40, "depends_on": ["S2.1"],
             "check": {"type": "numeric", "expected": 2.0, "abs_tol": 1e-4, "evidence_scope": "computed"}},
            {"id": "S5.2", "step": "S5", "desc": "只在答案中的数字不应作为 computed 证据", "points": 20,
             "check": {"type": "numeric", "expected": 999.0, "abs_tol": 1e-4, "evidence_scope": "computed"}},
        ]}
        rep = grade(rubric, self._run(ev))
        items = {i["id"]: i for i in rep["items"]}
        self.assertFalse(items["S2.1"]["passed"])
        self.assertFalse(items["S5.1"]["passed"])          # 上游污染：即使数值存在也 0 分
        self.assertIn("上游", items["S5.1"]["reason"])
        self.assertFalse(items["S5.2"]["passed"])          # 答案中的数字不算计算证据
        self.assertEqual(rep["auto_score"], 0.0)

    def test_tool_field_and_plan_checks(self):
        tool_ok = [{"step": 1, "tool": "rdd_estimate", "result": {"data": {"main": {"p": 0.10}, "density_test": {"p": 0.03}}}},
                   {"step": 2, "tool": "rdd_estimate", "result": {"data": {"main": {"p": 0.4}, "density_test": {"p": 0.2}}}}]
        ev = []
        ev.append({"seq": 1, "type": "plan"}); ev.append({"seq": 2, "type": "tool_result"}); ev.append({"seq": 3, "type": "verification"}); ev.append({"seq": 4, "type": "final"})
        run = self._run(ev, verification={"status": "pass", "checks": [{"id": "C2", "status": "pass"}], "evidence": {"n_key_results": 1, "grounded_key_results": 1}},
                        tool_ok=tool_ok, events=ev)
        run["key_results"] = [{"name": "x", "value": 1.0}]
        run["memory"]["facts"] = [{"name": "x"}]
        recs = [e["data"] for e in [{"data": {"step": 1, "tool": "rdd_estimate", "ok": True, "result": r["result"]}} for r in tool_ok]]
        run["tool_ok"] = recs
        rubric = {"question_id": "T2", "max_score": 100, "items": [
            {"id": "S4.1", "step": "S4", "desc": "主估计 p>0.05", "points": 20,
             "check": {"type": "tool_field", "tool": "rdd_estimate", "path": "main.p", "op": ">", "value": 0.05}},
            {"id": "S4.2", "step": "S4", "desc": "密度检验 p<0.05", "points": 20,
             "check": {"type": "tool_field", "tool": "rdd_estimate", "path": "density_test.p", "op": "<", "value": 0.05}},
            {"id": "S8.1", "step": "S8", "desc": "计划闭合", "points": 20, "check": {"type": "plan_closed", "min_steps": 1}},
            {"id": "S8.2", "step": "S8", "desc": "无捏造", "points": 20, "check": {"type": "no_fabrication", "min_key_results": 1}},
            {"id": "S8.3", "step": "S8", "desc": "事件链完整", "points": 20, "check": {"type": "chain_events", "types": ["plan", "tool_result", "verification", "final"], "min_tool_results": 1}},
        ]}
        rep = grade(rubric, run)
        self.assertEqual(rep["auto_score"], 100.0, rep["items"])
        # 没有工具时 S8 全链路项失败，且无法靠文字拿 tool_field 分
        run2 = self._run([], events=[{"seq": 1, "type": "final"}], tool_ok=[])
        rep2 = grade(rubric, run2)
        self.assertLessEqual(rep2["auto_score"], 20.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
