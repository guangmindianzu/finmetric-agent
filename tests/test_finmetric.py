# -*- coding: utf-8 -*-
"""自测：工具数值与独立参考计算对照 + 验证层 + 评分器 + 端到端 Mock 链路。

运行：  python -m unittest discover -s tests -v      （在 finmetric-agent 目录下）
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from agent.config import load_config  # noqa: E402
from agent.llm import parse_json_reply  # noqa: E402
from agent.memory import RunMemory  # noqa: E402
from agent.orchestrator import run_agent  # noqa: E402
from agent.tools import REGISTRY, execute_tool  # noqa: E402
from agent.verifier import verify_finish  # noqa: E402
from eval.grader import grade, load_run  # noqa: E402

WS = os.path.join(ROOT, "workspace")


class Ctx:
    def __init__(self, tmp):
        self.workspace = WS
        self.derived_dir = os.path.join(tmp, "derived")
        os.makedirs(self.derived_dir, exist_ok=True)
        self.run_dir = os.path.join(tmp, "run")
        os.makedirs(self.run_dir, exist_ok=True)
        self.cfg = load_config()
        self.memory = RunMemory("test", "test", WS)
        self.current_step = 1


class TestToolsNumerics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="finmetric_test_")
        cls.ctx = Ctx(cls.tmp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, name, **args):
        r = execute_tool(name, args, self.ctx)
        return r

    # ---------- 数据工具 ----------
    def test_describe_matches_independent_numpy(self):
        r = self.call("describe", path="sample_data/sales.csv", columns=["revenue"])
        self.assertTrue(r["ok"], r.get("error"))
        rec = r["data"]["records"][0]
        s = pd.read_csv(os.path.join(WS, "sample_data/sales.csv"))["revenue"]
        self.assertEqual(rec["n"], len(s))
        self.assertAlmostEqual(rec["mean"], float(s.mean()), places=9)
        self.assertAlmostEqual(rec["sd"], float(s.std(ddof=1)), places=9)
        self.assertAlmostEqual(rec["median"], float(s.median()), places=9)
        self.assertAlmostEqual(rec["p25"], float(s.quantile(0.25)), places=9)
        self.assertAlmostEqual(rec["p75"], float(s.quantile(0.75)), places=9)
        self.assertAlmostEqual(rec["min"], float(s.min()), places=9)
        self.assertAlmostEqual(rec["max"], float(s.max()), places=9)
        # 课件给出的参考值
        self.assertEqual(rec["n"], 36)
        self.assertAlmostEqual(rec["mean"], 10099.5444, places=3)
        self.assertAlmostEqual(rec["sd"], 2893.0436, places=3)
        self.assertAlmostEqual(rec["median"], 9728.5, places=6)
        self.assertEqual(rec["min"], 5394.0)
        self.assertEqual(rec["max"], 17940.0)

    def test_merge_diagnostics_and_validation(self):
        r = self.call("merge_data", left="demo/merge_left.csv", right="demo/merge_right.csv",
                      on=["firm_id", "year"], how="left", validate="m:1")
        self.assertTrue(r["ok"], r.get("error"))
        d = r["data"]["diagnostics"]
        self.assertEqual(d["left_rows"], 60)
        self.assertEqual(d["merged_rows"], 60)
        self.assertEqual(d["left_rows_matched"], 58)
        self.assertAlmostEqual(d["left_match_rate"], 58 / 60, places=3)
        self.assertFalse(d["fan_out"])
        # 右表有重复键：m:1 必须失败并给出诊断
        r2 = self.call("merge_data", left="demo/merge_left.csv", right="demo/merge_right_dup.csv",
                       on=["firm_id", "year"], how="left", validate="m:1")
        self.assertFalse(r2["ok"])
        self.assertEqual(r2["error"]["type"], "merge_validation_failed")
        self.assertEqual(r2["error"]["details"]["diagnostics"]["right_duplicate_keys"], 2)
        # 不声明 validate 时：允许但必须警告 fan-out
        r3 = self.call("merge_data", left="demo/merge_left.csv", right="demo/merge_right_dup.csv",
                       on=["firm_id", "year"], how="left")
        self.assertTrue(r3["ok"])
        self.assertTrue(r3["data"]["diagnostics"]["fan_out"])
        self.assertEqual(r3["data"]["diagnostics"]["merged_rows"], 62)
        self.assertTrue(any("膨胀" in w for w in r3["warnings"]))

    def test_build_indicator(self):
        r = self.call("build_indicator", path="demo/firm_panel.csv", output="ind_test.csv",
                      lags=[{"column": "roa", "by": "firm_id", "order_by": "year", "periods": 1}],
                      indicators=[{"name": "policy2", "expr": "df['treated'] * df['post']"},
                                  {"name": "roa_diff", "expr": "df['roa'] - df['roa_lag1']"}])
        self.assertTrue(r["ok"], r.get("error"))
        out = pd.read_csv(os.path.join(self.ctx.derived_dir, "ind_test.csv"))
        self.assertEqual(len(out), 360)
        self.assertTrue(np.allclose(out["policy2"], out["policy"]))
        self.assertEqual(int(out["roa_lag1"].isna().sum()), 60)  # 每家公司首年无滞后
        merged = out.dropna(subset=["roa_lag1"])
        self.assertTrue(np.allclose(merged["roa_diff"], merged["roa"] - merged["roa_lag1"]))

    # ---------- DID ----------
    def test_did_2x2(self):
        r = self.call("did_estimate", path="demo/did_demo.csv", y="y", entity="firm", time="post",
                      treat="treated", post="post")
        self.assertTrue(r["ok"], r.get("error"))
        d = r["data"]
        cm = d["cell_means"]
        self.assertEqual((cm["control_pre"], cm["control_post"]), (9.0, 10.0))
        self.assertEqual((cm["treated_pre"], cm["treated_post"]), (11.0, 14.0))
        self.assertAlmostEqual(d["did_cell"], 2.0, places=9)
        self.assertAlmostEqual(d["estimate"], 2.0, places=6)
        self.assertEqual(d["n"], 8)
        self.assertEqual(d["n_treated_entities"], 2)
        self.assertEqual(d["n_control_entities"], 2)
        # 两期数据必须提示无法检验事前趋势
        self.assertTrue(any("平行趋势" in w for w in r["warnings"]))
        self.assertTrue(any("2 期" in w or "一期" in w for w in r["warnings"]))

    def test_did_dynamic_event_study(self):
        r = self.call("did_estimate", path="demo/city_panel.csv", y="y", entity="city_id", time="year",
                      treat="treated", event_time="event_time", dynamic=True)
        self.assertTrue(r["ok"], r.get("error"))
        d = r["data"]
        self.assertEqual(d["n"], 400)  # 从未处理组保留为对照，不能被 dropna 丢掉
        self.assertEqual(d["n_entities"], 40)
        self.assertFalse(d["pre_trend_test"]["reject_parallel_trend_at_5pct"])
        ev = {e["event_time"]: e for e in d["event_coefs"]}
        self.assertIn(-1, [int(k) for k in ev] + [-1])  # 基准期不出现在系数表中
        self.assertNotIn(-1, ev)
        # 数据生成的真实处理效应为 0.4*(k+1)：k=0 → 0.4, k=2 → 1.2
        self.assertAlmostEqual(ev[0]["coef"], 0.4, delta=0.25)
        self.assertAlmostEqual(ev[2]["coef"], 1.2, delta=0.3)
        self.assertGreater(ev[0]["coef"], 0)
        self.assertGreater(ev[1]["coef"], ev[0]["coef"] - 1e-9)

    # ---------- 面板模型 ----------
    def test_panel_fe_matches_lsdv(self):
        r = self.call("panel_model", path="demo/firm_panel.csv", y="roa", x=["policy", "size", "lev"],
                      entity="firm_id", time="year", model="fe", cluster="entity", tests=True)
        self.assertTrue(r["ok"], r.get("error"))
        d = r["data"]
        # 独立参考：LSDV（显式个体+时间虚拟变量）OLS，按公司聚类
        import statsmodels.formula.api as smf
        df = pd.read_csv(os.path.join(WS, "demo", "firm_panel.csv"))
        ref = smf.ols("roa ~ policy + size + lev + C(firm_id) + C(year)", data=df).fit()
        tool = {c["variable"]: c for c in d["coef_table"]}
        for v in ["policy", "size", "lev"]:
            self.assertAlmostEqual(tool[v]["coef"], float(ref.params[v]), places=7)
        self.assertEqual(d["n"], 360)
        self.assertEqual(d["n_entities"], 60)
        self.assertEqual(d["n_periods"], 6)
        self.assertTrue(d["balanced"])
        # 模型检验存在且方向合理：个体效应显著
        tests = d["tests"]
        self.assertIn("f_pooled_vs_fe", tests)
        self.assertIn("bp_lm_pooled_vs_re", tests)
        self.assertIn("hausman_fe_vs_re", tests)
        self.assertLess(tests["f_pooled_vs_fe"]["p"], 0.05)
        self.assertLess(tests["bp_lm_pooled_vs_re"]["p"], 0.05)
        self.assertGreaterEqual(tests["hausman_fe_vs_re"]["stat"], 0.0)
        # 真实效应 0.02，FE 估计应接近
        self.assertAlmostEqual(tool["policy"]["coef"], 0.02, delta=0.01)

    def test_panel_duplicate_key_rejected(self):
        bad = os.path.join(self.ctx.derived_dir, "dup_panel.csv")
        df = pd.read_csv(os.path.join(WS, "demo", "firm_panel.csv"))
        pd.concat([df, df.iloc[[0]]]).to_csv(bad, index=False, encoding="utf-8-sig")
        r = self.call("panel_model", path=bad, y="roa", x=["policy"], entity="firm_id", time="year")
        self.assertFalse(r["ok"])
        self.assertIn("主键", r["error"]["message"])

    def test_ols_matches_statsmodels(self):
        r = self.call("ols_regression", path="demo/firm_panel.csv", y="roa", x=["policy", "size", "lev"],
                      cluster="firm_id")
        self.assertTrue(r["ok"], r.get("error"))
        import statsmodels.api as sm
        df = pd.read_csv(os.path.join(WS, "demo", "firm_panel.csv"))
        X = sm.add_constant(df[["policy", "size", "lev"]])
        ref = sm.OLS(df["roa"], X).fit(cov_type="cluster", cov_kwds={"groups": df["firm_id"]})
        tool = {c["variable"]: c for c in r["data"]["coef_table"]}
        for v in ["const", "policy", "size", "lev"]:
            self.assertAlmostEqual(tool[v]["coef"], float(ref.params[v]), places=8)
            self.assertAlmostEqual(tool[v]["se"], float(ref.bse[v]), places=8)

    # ---------- IV ----------
    def test_iv_2sls(self):
        r = self.call("iv_2sls", path="demo/iv_demo.csv", y="y", endog=["x"],
                      instruments=["z1", "z2"], exog=["w"], cov_type="robust")
        self.assertTrue(r["ok"], r.get("error"))
        d = r["data"]
        coef = {c["variable"]: c for c in d["coef_table"]}
        # 数据生成真实系数 1.5；OLS 因内生性有偏
        self.assertAlmostEqual(coef["x"]["coef"], 1.5, delta=0.15)
        self.assertAlmostEqual(coef["w"]["coef"], 0.6, delta=0.15)
        fs = d["first_stage"][0]
        self.assertGreater(fs["f_stat"], 100)
        self.assertFalse(fs["weak_instrument"])
        self.assertEqual(len(fs["instruments"]), 2)
        # 构造上 u 与 x 相关：DWH 应拒绝外生
        self.assertIsNotNone(d["endogeneity_test"])
        self.assertLess(d["endogeneity_test"]["p"], 0.05)
        self.assertEqual(d["overid_test"]["df"], 1)
        self.assertGreater(d["overid_test"]["p"], 0.05)

    # ---------- PSM ----------
    def test_psm(self):
        r = self.call("psm_match", path="demo/psm_demo.csv", treat="treat",
                      covariates=["size", "lev", "roa"], outcome="y", caliper=0.05)
        self.assertTrue(r["ok"], r.get("error"))
        d = r["data"]
        self.assertGreater(d["n_matched_treated"], 100)
        self.assertEqual(d["n_matched_treated"] + d["n_unmatched_treated"], d["n_treated_total"])
        self.assertAlmostEqual(d["att"], 1.2, delta=0.35)
        self.assertIsNotNone(d["att_p"])
        self.assertLess(d["att_p"], 0.01)
        for b in d["balance"]:
            self.assertLess(abs(b["std_diff_after"]), 0.1, b)
        # 匹配前 size 明显不平衡，匹配后应改善
        size_b = next(b for b in d["balance"] if b["covariate"] == "size")
        self.assertGreater(abs(size_b["std_diff_before"]), abs(size_b["std_diff_after"]))

    # ---------- 盈余管理 ----------
    def test_discretionary_accruals(self):
        r = self.call("estimate_discretionary_accruals", path="demo/earnings_demo.csv",
                      firm="firm_id", year="year", industry="industry", assets="assets",
                      net_income="ni", cfo="cfo", revenue="revenue", receivables="rec", ppe="ppe")
        self.assertTrue(r["ok"], r.get("error"))
        d = r["data"]
        self.assertEqual(d["n_used"], 180)          # 36 家 × 5 个可用年度（首年无期初资产）
        self.assertEqual(d["n_groups_used"], 15)     # 3 行业 × 5 年度
        self.assertAlmostEqual(d["da_summary"]["mean"], 0.0, places=6)  # OLS 残差均值≈0
        self.assertGreater(d["da_summary"]["mean_absDA"], 0)
        out = pd.read_csv(os.path.join(self.ctx.derived_dir, "discretionary_accruals.csv"))
        self.assertIn("DA", out.columns)
        self.assertEqual(len(out), 180)

    # ---------- 异常处理与契约 ----------
    def test_contract_errors(self):
        r = self.call("describe", path="demo/did_demo.csv", wrong_arg=1)
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["type"], "invalid_args")
        self.assertIn("未知参数", r["error"]["message"])
        r = self.call("no_such_tool")
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["type"], "unknown_tool")
        r = self.call("describe", path="demo/nope.csv")
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["type"], "file_not_found")
        r = self.call("build_indicator", path="demo/did_demo.csv", output="x.csv",
                      indicators=[{"name": "bad", "expr": "df['missing'] + 1"}])
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["type"], "computation_error")

    def test_registry_has_all_tools(self):
        expected = {"list_files", "inspect_data", "describe", "correlation", "merge_data", "build_indicator",
                    "ols_regression", "panel_model", "did_estimate", "iv_2sls", "psm_match",
                    "estimate_discretionary_accruals", "run_python", "load_knowledge"}
        self.assertTrue(expected.issubset(set(REGISTRY.keys())))


class TestVerifier(unittest.TestCase):
    def setUp(self):
        self.mem = RunMemory("r", "读取 did_demo 做双重差分", WS)
        self.mem.set_plan([{"id": 1, "step": "读数据", "tool": "inspect_data", "status": "done"},
                           {"id": 2, "step": "估计 DID", "tool": "did_estimate", "status": "done"}])
        self.records = [{
            "step": 2, "tool": "did_estimate", "ok": True, "args": {},
            "result": {"ok": True, "data": {"estimate": 2.0, "se": 0.5, "p": 0.01, "n": 8},
                       "summary": "DID 估计 = 2.0", "warnings": ["平行趋势假设需要检验"]},
        }]

    def test_grounded_finish_passes(self):
        args = {"answer": "DID 估计为 2.0，标准误 0.5，样本量 8；识别依赖平行趋势假设，且只有两期数据无法检验事前趋势，需谨慎。",
                "key_results": [{"name": "DID", "value": 2.0, "source": "step 2"},
                                {"name": "N", "value": 8, "source": "step 2"}],
                "assumptions": ["平行趋势假设"], "limitations": ["无法检验事前趋势"]}
        v = verify_finish(args, self.mem.question, self.records, self.mem)
        self.assertEqual(v["status"], "pass", v["errors"])
        self.assertEqual(v["score"], 100)

    def test_ungrounded_number_fails(self):
        args = {"answer": "DID 估计为 2.0，样本量 8。", "key_results": [{"name": "DID", "value": 3.7, "source": "step 2"}],
                "assumptions": ["平行趋势假设"], "limitations": []}
        v = verify_finish(args, self.mem.question, self.records, self.mem)
        self.assertEqual(v["status"], "fail")
        self.assertTrue(any(e["id"] == "C2" for e in v["errors"]))

    def test_missing_assumptions_fails_for_causal(self):
        args = {"answer": "DID 估计为 2.0，样本量 8。", "key_results": [{"name": "DID", "value": 2.0, "source": "step 2"}],
                "assumptions": [], "limitations": []}
        v = verify_finish(args, self.mem.question, self.records, self.mem)
        self.assertEqual(v["status"], "fail")
        self.assertTrue(any(e["id"] == "C6" for e in v["errors"]))

    def test_no_tool_for_compute_question_fails(self):
        args = {"answer": "DID 估计为 2.0。", "key_results": [{"name": "DID", "value": 2.0}],
                "assumptions": ["平行趋势"], "limitations": []}
        v = verify_finish(args, self.mem.question, [], self.mem)
        self.assertEqual(v["status"], "fail")
        self.assertTrue(any(e["id"] == "C4" for e in v["errors"]))

    def test_rounded_numbers_are_grounded(self):
        args = {"answer": "DID 估计为 2，N 为 8。", "key_results": [{"name": "DID", "value": 2.0, "source": "step 2"}],
                "assumptions": ["平行趋势假设"], "limitations": ["无法检验"]}
        v = verify_finish(args, self.mem.question, self.records, self.mem)
        self.assertNotEqual(v["status"], "fail")


class TestLLMParsing(unittest.TestCase):
    def test_parse_variants(self):
        obj, err = parse_json_reply('```json\n{"thought":"t","action":{"tool":"finish","args":{}}}\n```')
        self.assertIsNone(err)
        self.assertEqual(obj["action"]["tool"], "finish")
        obj, err = parse_json_reply('前缀文字 {"thought":"t","action":{"tool":"inspect_data","args":{"path":"a.csv"}}} 后缀')
        self.assertIsNone(err)
        self.assertEqual(obj["action"]["args"]["path"], "a.csv")
        obj, err = parse_json_reply('{"thought":"t","action":{"tool":"x","args":{},},}')
        self.assertIsNone(err)
        obj, err = parse_json_reply("这不是 JSON")
        self.assertIsNone(obj)
        self.assertIsNotNone(err)


class TestEndToEndMock(unittest.TestCase):
    """用 Mock 模型跑通完整链路：规划→工具→记忆→验证→修复→落盘→评分。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config()
        cls.cfg["provider"] = "mock"
        cls.cfg["model"] = "mock-demo"

    def _run(self, q):
        return run_agent(q, cfg=self.cfg)

    def test_describe_end_to_end(self):
        r = self._run("读取 sample_data/sales.csv，对 revenue 做描述性统计并总结分布。")
        self.assertEqual(r["status"], "done", r.get("answer"))
        self.assertEqual(r["verification"]["status"], "pass", r["verification"].get("errors"))
        self.assertEqual(r["verification"]["score"], 100)
        self.assertIn("10099", r["answer"].replace(",", ""))
        types = [e["type"] for e in r["events"]]
        for t in ("run_start", "plan", "llm", "tool_call", "tool_result", "verification", "final"):
            self.assertIn(t, types)
        # 落盘产物
        run_dir = os.path.join(ROOT, "runs", r["run_id"])
        for fn in ("run.json", "memory.json", "trace.jsonl", "answer.md", "result.json"):
            self.assertTrue(os.path.exists(os.path.join(run_dir, fn)), fn)
        mem = json.load(open(os.path.join(run_dir, "memory.json"), encoding="utf-8"))
        self.assertEqual(len(mem["facts"]), 4)
        self.assertTrue(all(i["status"] == "done" for i in mem["plan"]))
        self.assertIn("sample_data/sales.csv", mem["datasets"])
        self.assertTrue(os.path.isdir(os.path.join(run_dir, "steps")))
        # 每一步的模型原文与工具结果都在 trace.jsonl 中
        events = [json.loads(l) for l in open(os.path.join(run_dir, "trace.jsonl"), encoding="utf-8") if l.strip()]
        self.assertGreaterEqual(len([e for e in events if e["type"] == "tool_result"]), 2)

    def test_did_end_to_end_and_grader(self):
        r = self._run("读取 demo/did_demo.csv，做双重差分估计并解释平行趋势假设。")
        self.assertEqual(r["verification"]["status"], "pass", r["verification"].get("errors"))
        self.assertTrue(any(k["name"] == "DID估计量" and abs(float(k["value"]) - 2.0) < 1e-6 for k in r["key_results"]))
        run = load_run(os.path.join(ROOT, "runs", r["run_id"]))
        rubric = json.load(open(os.path.join(ROOT, "eval", "rubrics", "demo_did.json"), encoding="utf-8"))
        rep = grade(rubric, run)
        self.assertTrue(rep["fully_correct"], rep["items"])
        self.assertAlmostEqual(rep["score"], 1.0, places=6)
        # 证据来源应是关键结果/计算工具，而非原始数据预览
        r1 = next(i for i in rep["items"] if i["id"] == "R1")
        self.assertIn("key_results", r1["reason"])

    def test_grader_detects_wrong_answer(self):
        r = self._run("读取 demo/did_demo.csv，做双重差分估计并解释平行趋势假设。")
        run = load_run(os.path.join(ROOT, "runs", r["run_id"]))
        rubric = json.load(open(os.path.join(ROOT, "eval", "rubrics", "demo_did.json"), encoding="utf-8"))
        for item in rubric["items"]:
            if item["id"] == "R1":
                item["check"]["expected"] = 5.0
        rep = grade(rubric, run)
        self.assertFalse(rep["fully_correct"])
        self.assertLess(rep["score"], 1.0)
        r1 = next(i for i in rep["items"] if i["id"] == "R1")
        self.assertFalse(r1["passed"])
        self.assertEqual(r1["earned"], 0.0)

    def test_repair_loop_on_ungrounded_number(self):
        """模型第一次 finish 编造数字 → 验证层拦截 → 修复回合 → 第二次正确提交。"""
        import agent.orchestrator as orch
        from agent.llm import parse_json_reply as _p  # noqa: F401
        calls = {"n": 0}
        orig = orch.chat

        def fake_chat(messages, cfg):
            calls["n"] += 1
            n_obs = sum(1 for m in messages if m.get("role") == "user" and str(m.get("content", "")).startswith("【工具结果"))
            if n_obs == 0:
                content = json.dumps({"thought": "先读数据", "plan": [
                    {"id": 1, "step": "读数据", "tool": "inspect_data"},
                    {"id": 2, "step": "描述统计", "tool": "describe"},
                    {"id": 3, "step": "提交", "tool": "finish"}],
                    "action": {"tool": "inspect_data", "args": {"path": "sample_data/sales.csv"}}}, ensure_ascii=False)
            elif n_obs == 1:
                content = json.dumps({"thought": "做描述统计",
                                      "action": {"tool": "describe", "args": {"path": "sample_data/sales.csv", "columns": ["revenue"]}}}, ensure_ascii=False)
            elif "验证未通过" not in " ".join(str(m.get("content")) for m in messages):
                content = json.dumps({"thought": "先编一个数提交试试", "action": {"tool": "finish", "args": {
                    "answer": "revenue 均值约为 12345.67，样本量 36。", "key_results": [{"name": "均值", "value": 12345.67, "source": "step 2"}],
                    "assumptions": ["按非缺失观测计算"], "limitations": ["未缩尾"],
                    "plan_status": [{"id": 1, "status": "done"}, {"id": 2, "status": "done"}, {"id": 3, "status": "done"}]}}}, ensure_ascii=False)
            else:
                content = json.dumps({"thought": "按验证反馈改正数字", "action": {"tool": "finish", "args": {
                    "answer": "revenue 均值为 10099.5444，样本量 36。", "key_results": [{"name": "均值", "value": 10099.5444, "source": "step 2"}],
                    "assumptions": ["按非缺失观测计算"], "limitations": ["未缩尾"],
                    "plan_status": [{"id": 1, "status": "done"}, {"id": 2, "status": "done"}, {"id": 3, "status": "done"}]}}}, ensure_ascii=False)
            return {"content": content, "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
                    "cost": {"total": 0.0, "input": 0.0, "output": 0.0, "currency": "USD"}, "latency_ms": 1,
                    "model": "fake", "provider": "fake", "retry_count": 0}

        orch.chat = fake_chat
        try:
            r = orch.run_agent("读取 sample_data/sales.csv，对 revenue 做描述性统计。", cfg=self.cfg)
        finally:
            orch.chat = orig
        self.assertEqual(r["status"], "done")
        self.assertEqual(r["verification"]["status"], "pass", r["verification"].get("errors"))
        self.assertTrue(any(e["type"] == "repair" for e in r["events"]))
        self.assertEqual(len([e for e in r["events"] if e["type"] == "verification"]), 2)
        self.assertGreaterEqual(calls["n"], 4)  # inspect → describe → finish(被拦截) → finish(修正)


if __name__ == "__main__":
    unittest.main(verbosity=2)
