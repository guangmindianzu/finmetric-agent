# -*- coding: utf-8 -*-
"""模型适配层：DeepSeek / OpenAI 兼容 / Ollama / 离线 Mock，统一返回 content + usage。"""
import json
import re
import time
import urllib.error
import urllib.request

from .config import resolve_api_key

RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


class LLMError(Exception):
    def __init__(self, message, status=None, retryable=False, body=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.retryable = retryable
        self.body = body


def parse_json_reply(text):
    """从模型回复中稳健提取 JSON 对象：支持 ```json 围栏、前后说明文字、尾逗号。"""
    if text is None:
        return None, "模型返回为空"
    raw = str(text).strip()
    if not raw:
        return None, "模型返回为空"
    candidates = []
    m = re.search(r"```(?:json)?\s*(.*?)```", raw, re.S)
    if m:
        candidates.append(m.group(1).strip())
    candidates.append(raw)
    # 截取第一个 { 到最后一个 }
    if "{" in raw and "}" in raw:
        candidates.append(raw[raw.find("{"): raw.rfind("}") + 1])
    for cand in candidates:
        for attempt in (cand, re.sub(r",\s*([}\]])", r"\1", cand)):
            try:
                obj = json.loads(attempt)
                if isinstance(obj, dict):
                    return obj, None
            except Exception:
                continue
    return None, "无法把回复解析为 JSON 对象（需要只输出一个 JSON）"


def _openai_compatible(messages, cfg, use_json=True):
    base = (cfg.get("api_base") or "").strip().rstrip("/")
    if not base:
        raise LLMError("未配置 API Base", retryable=False)
    url = base + "/chat/completions"
    model = cfg.get("model") or "deepseek-chat"
    payload = {"model": model, "messages": messages, "stream": False}
    if cfg.get("max_tokens"):
        payload["max_tokens"] = int(cfg["max_tokens"])
    if "reasoner" not in str(model).lower():
        payload["temperature"] = float(cfg.get("temperature", 0.1))
    if use_json:
        payload["response_format"] = {"type": "json_object"}
    key = resolve_api_key(cfg)
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers)
    timeout = int(cfg.get("request_timeout", 180))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")[:800]
        except Exception:
            pass
        if e.code == 400 and use_json and "response_format" in body:
            return _openai_compatible(messages, cfg, use_json=False)
        msg = f"HTTP {e.code}"
        try:
            j = json.loads(body)
            err = j.get("error", {})
            msg += "：" + (err.get("message") if isinstance(err, dict) else str(err) or body)
        except Exception:
            msg += "：" + (body or e.reason)
        if e.code in (401, 403):
            msg += "（API Key 无效、未配置或无权限；请在设置中填写新的 DeepSeek Key 或设置环境变量 DEEPSEEK_API_KEY）"
        if e.code == 402:
            msg += "（账户余额不足）"
        raise LLMError(msg, status=e.code, retryable=e.code in RETRYABLE_STATUS, body=body)
    except urllib.error.URLError as e:
        raise LLMError(f"网络错误：{e.reason}（检查网络/代理/API Base：{base}）", retryable=True)
    except TimeoutError:
        raise LLMError(f"请求超时（>{timeout}s）", retryable=True)
    choices = data.get("choices") or []
    content = ""
    if choices:
        msg = choices[0].get("message") or {}
        content = msg.get("content") or ""
    usage = data.get("usage") or {}
    return {
        "content": content,
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
            "cache_hit_tokens": usage.get("prompt_cache_hit_tokens", 0),
        },
        "model": data.get("model") or model,
        "raw_finish_reason": (choices[0].get("finish_reason") if choices else None),
    }


def _ollama(messages, cfg):
    base = (cfg.get("api_base") or "http://localhost:11434").strip().rstrip("/")
    url = base + "/api/chat"
    payload = {
        "model": cfg.get("model") or "qwen2.5:7b",
        "messages": messages, "stream": False, "format": "json",
        "options": {"temperature": float(cfg.get("temperature", 0.1)),
                    "num_predict": int(cfg.get("max_tokens", 4096))},
    }
    req = urllib.request.Request(url, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 {"Content-Type": "application/json"})
    timeout = int(cfg.get("request_timeout", 300))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")[:500]
        except Exception:
            pass
        raise LLMError(f"Ollama HTTP {e.code}：{body}", status=e.code, retryable=e.code in RETRYABLE_STATUS)
    except urllib.error.URLError as e:
        raise LLMError(f"无法连接本地 Ollama（{base}）：{e.reason}。请确认 Ollama 已启动", retryable=True)
    content = (data.get("message") or {}).get("content") or ""
    return {
        "content": content,
        "usage": {"prompt_tokens": data.get("prompt_eval_count", 0),
                  "completion_tokens": data.get("eval_count", 0),
                  "total_tokens": int(data.get("prompt_eval_count", 0)) + int(data.get("eval_count", 0)),
                  "cache_hit_tokens": 0},
        "model": data.get("model") or payload["model"],
        "raw_finish_reason": data.get("done_reason"),
    }


# ============================================================================
# 离线 Mock：无需 API Key 即可跑通演示题，展示完整链路（不是真实模型能力）
# ============================================================================
_PATH_RE = re.compile(r"([A-Za-z0-9_\-\u4e00-\u9fff./\\]+\.(?:csv|xlsx|xls|dta|parquet))", re.I)
_OBS_RE = re.compile(r"^【工具结果 · step (\d+) · ([\w]+)】\nok=(true|false)\n(.*)$", re.S)


def _mock_extract(messages):
    question = ""
    obs = []
    for m in messages:
        c = m.get("content") or ""
        if m.get("role") == "user" and c.startswith("【问题】"):
            question = c.replace("【问题】", "", 1).strip()
        elif m.get("role") == "user" and c.startswith("【工具结果"):
            body = c.split("\n\n【当前记忆快照】")[0]
            mm = _OBS_RE.match(body)
            if mm:
                try:
                    res = json.loads(mm.group(4))
                except Exception:
                    res = {"ok": mm.group(3) == "true"}
                obs.append({"step": int(mm.group(1)), "tool": mm.group(2),
                            "ok": mm.group(3) == "true", "result": res})
    return question, obs


def _mock_paths(question):
    paths = [p.replace("\\", "/") for p in _PATH_RE.findall(question)]
    seen, out = set(), []
    for p in paths:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def _mock_reply(thought, plan=None, tool=None, args=None, finish=None):
    obj = {"thought": thought}
    if plan is not None:
        obj["plan"] = plan
    if finish is not None:
        obj["action"] = {"tool": "finish", "args": finish}
    else:
        obj["action"] = {"tool": tool, "args": args or {}}
    return json.dumps(obj, ensure_ascii=False)


def _mock_finish_from(question, obs, key_results, answer, assumptions, limitations):
    return _mock_reply("已获得所需结果，整理最终答案。", finish={
        "answer": answer, "key_results": key_results, "assumptions": assumptions,
        "limitations": limitations,
        "plan_status": [{"id": 1, "status": "done"}, {"id": 2, "status": "done"}, {"id": 3, "status": "done"}],
    })


def _mock_chat(messages, cfg):
    q, obs = _mock_extract(messages)
    paths = _mock_paths(q)
    last = obs[-1] if obs else None
    n = len(obs)

    def ok(o):
        return bool(o and o["ok"])

    # 上一步失败：给出诚实的诊断性收尾
    if last and not last["ok"] and n >= 1:
        err = (last["result"].get("error") or {}).get("message", "工具执行失败")
        return _mock_finish_from(q, obs, [], f"离线 Mock 演示在调用 {last['tool']} 时失败：{err}。请检查数据与参数后重试。",
                                 ["当前为离线 Mock 演示模式"], ["未调用真实大模型，仅用于展示链路"])

    # ---------- 场景 A：DID ----------
    if ("did_demo" in q) or (("DID" in q or "双重差分" in q) and not paths):
        path = paths[0] if paths else "demo/did_demo.csv"
        if n == 0:
            return _mock_reply("读取 did_demo.csv 检查结构与主键。", plan=[
                {"id": 1, "step": "读取并体检 did_demo.csv（行数、列类型、主键）", "tool": "inspect_data"},
                {"id": 2, "step": "计算四格均值与 TWFE-DID 估计量", "tool": "did_estimate"},
                {"id": 3, "step": "总结结果并说明平行趋势假设与数据限制", "tool": "finish"},
            ], tool="inspect_data", args={"path": path})
        if n == 1:
            return _mock_reply("数据为 firm×post 面板，运行二值 DID。", tool="did_estimate",
                               args={"path": path, "y": "y", "entity": "firm", "time": "post",
                                     "treat": "treated", "post": "post"})
        if n >= 2 and ok(last):
            d = last["result"].get("data", {})
            est, se, p = d.get("estimate"), d.get("se"), d.get("p")
            did_cell, nn = d.get("did_cell"), d.get("n")
            cm = d.get("cell_means", {})
            est_r = round(float(est), 4)
            ans = (f"对 {path} 做双重差分估计，结果如下：\n\n"
                   f"- 对照组：政策前均值 {cm.get('control_pre')}，政策后均值 {cm.get('control_post')}；\n"
                   f"- 处理组：政策前均值 {cm.get('treated_pre')}，政策后均值 {cm.get('treated_post')}；\n"
                   f"- 四格 DID = ({cm.get('treated_post')} - {cm.get('treated_pre')}) - "
                   f"({cm.get('control_post')} - {cm.get('control_pre')}) = {did_cell}；\n"
                   f"- 双向固定效应回归的 DID 系数为 {est_r}，聚类到 firm 的标准误 {se:.4g}，p = {p:.4g}，样本量 N = {nn}。\n\n"
                   "识别上，DID 需要平行趋势假设：若没有政策，处理组与对照组的结果本应具有相同的变化趋势；"
                   "同时要求处理期内没有其他同时发生的冲击。本题只有政策前 1 期数据，无法用事件研究检验事前趋势，"
                   "只能依赖该假设，因此因果解释需谨慎。")
            return _mock_finish_from(q, obs, [
                {"name": "DID估计量", "value": est_r, "source": f"step {last['step']}", "note": "TWFE 回归系数"},
                {"name": "四格DID", "value": did_cell, "source": f"step {last['step']}"},
                {"name": "样本量N", "value": nn, "source": f"step {last['step']}"},
            ], ans, ["平行趋势假设：若无政策，处理组与对照组结果变化趋势相同",
                     "处理期内不存在其他同时发生的冲击（无混淆政策）"],
                ["只有一期政策前数据，无法检验事前趋势", "样本量很小（模拟数据），仅用于演示流程"])

    # ---------- 场景 B：面板 FE / RE / Hausman ----------
    if ("firm_panel" in q) or ("固定效应" in q) or ("Hausman" in q) or ("hausman" in q) or ("随机效应" in q):
        path = paths[0] if paths else "demo/firm_panel.csv"
        if n == 0:
            return _mock_reply("读取面板数据并确认主键 (firm_id, year) 唯一。", plan=[
                {"id": 1, "step": "读取并体检面板数据", "tool": "inspect_data"},
                {"id": 2, "step": "估计双向固定效应模型并做 F/LM/Hausman 检验", "tool": "panel_model"},
                {"id": 3, "step": "总结系数、检验结论与模型选择", "tool": "finish"},
            ], tool="inspect_data", args={"path": path})
        if n == 1:
            return _mock_reply("数据结构为 firm-year 面板，运行 FE 回归与模型检验。", tool="panel_model",
                               args={"path": path, "y": "roa", "x": ["policy", "size", "lev"],
                                     "entity": "firm_id", "time": "year", "model": "fe",
                                     "entity_effects": True, "time_effects": True, "cluster": "entity", "tests": True})
        if n >= 2 and ok(last):
            d = last["result"].get("data", {})
            tbl = d.get("coef_table") or []
            main = next((r for r in tbl if r["variable"] == "policy"), tbl[0] if tbl else {})
            tests = d.get("tests") or {}
            adv = d.get("selection_advice", "")
            ans = (f"面板回归结果（{d.get('model','').upper()}，双向固定效应，聚类到个体）：\n\n"
                   f"- 核心变量 {main.get('variable')} 的系数为 {main.get('coef'):.4f}（聚类标准误 {main.get('se'):.4f}，"
                   f"t = {main.get('t'):.4f}，p = {main.get('p'):.3g}）；\n"
                   f"- 样本量 N = {d.get('n')}，实体数 {d.get('n_entities')}，时期数 {d.get('n_periods')}。\n\n"
                   f"模型检验与选择：{adv}\n\n"
                   "注意：固定效应吸收了不随时间变化的个体特征与共同时间冲击；聚类数较少时标准误可能偏小，推断需谨慎。")
            return _mock_finish_from(q, obs, [
                {"name": f"{main.get('variable')}系数", "value": round(float(main.get("coef")), 4), "source": f"step {last['step']}"},
                {"name": "系数标准误", "value": round(float(main.get("se")), 4), "source": f"step {last['step']}"},
                {"name": "样本量N", "value": d.get("n"), "source": f"step {last['step']}"},
            ], ans, ["个体固定效应与解释变量可能相关，因此优先固定效应模型",
                     "使用个体层面聚类标准误处理组内序列相关"],
                ["聚类实体数若少于 30，聚类标准误可能偏小", "观测数据无法完全排除时变遗漏变量"])

    # ---------- 场景 C：描述统计 ----------
    if ("描述" in q) or ("describe" in q.lower()) or ("sales.csv" in q.lower()):
        path = paths[0] if paths else "sample_data/sales.csv"
        col = "revenue"
        m = re.search(r"对\s*([A-Za-z_][\w]*)\s*(?:列|做|进行|的)", q)
        if m:
            col = m.group(1)
        if n == 0:
            return _mock_reply(f"先体检 {path} 的字段与样本量。", plan=[
                {"id": 1, "step": f"读取并体检 {path}", "tool": "inspect_data"},
                {"id": 2, "step": f"对 {col} 做描述性统计", "tool": "describe"},
                {"id": 3, "step": "总结分布特征", "tool": "finish"},
            ], tool="inspect_data", args={"path": path})
        if n == 1:
            return _mock_reply(f"对数值列 {col} 计算描述统计。", tool="describe",
                               args={"path": path, "columns": [col]})
        if n >= 2 and ok(last):
            d = last["result"].get("data", {})
            recs = d.get("records") or []
            if recs:
                r = recs[0]
                ans = (f"对 {path} 的 {col} 列做描述性统计（N = {r['n']}）：\n\n"
                       f"- 均值 {r['mean']:.4f}，样本标准差 {r['sd']:.4f}，中位数 {r['median']:.4f}；\n"
                       f"- 最小值 {r['min']:.4f}，P25 {r['p25']:.4f}，P75 {r['p75']:.4f}，最大值 {r['max']:.4f}；\n"
                       f"- 偏度 {r['skew']:.4f}（均值 {'>' if r['mean'] > r['median'] else '<='} 中位数）。\n\n"
                       f"中间 50% 的观测约落在 {r['p25']:.2f} 到 {r['p75']:.2f} 之间。"
                       + ("均值明显高于中位数，分布呈右偏。" if r['mean'] > r['median'] else "均值不高于中位数，右偏不明显。"))
                kr = [
                    {"name": f"{col}均值", "value": r["mean"], "source": f"step {last['step']}"},
                    {"name": f"{col}样本标准差", "value": r["sd"], "source": f"step {last['step']}"},
                    {"name": f"{col}中位数", "value": r["median"], "source": f"step {last['step']}"},
                    {"name": "样本量N", "value": r["n"], "source": f"step {last['step']}"},
                ]
                return _mock_finish_from(q, obs, kr, ans,
                                         ["按列中实际非缺失观测计算，标准差使用样本口径 ddof=1"],
                                         ["未对极端值做缩尾；若需与文献口径对齐应先确认缩尾规则"])
            else:
                return _mock_finish_from(q, obs, [], f"{path} 中没有找到数值列 {col}，请检查列名。",
                                         ["按问题指定列名读取"], ["列名可能不匹配"])

    # ---------- 场景 D：IV / 2SLS ----------
    if ("iv_demo" in q) or ("工具变量" in q) or ("2SLS" in q) or ("IV" in q and "DID" not in q):
        path = paths[0] if paths else "demo/iv_demo.csv"
        if n == 0:
            return _mock_reply("读取数据并体检。", plan=[
                {"id": 1, "step": "读取并体检 IV 数据", "tool": "inspect_data"},
                {"id": 2, "step": "估计 2SLS 并做弱工具/内生性/过度识别检验", "tool": "iv_2sls"},
                {"id": 3, "step": "总结结果与识别假设", "tool": "finish"},
            ], tool="inspect_data", args={"path": path})
        if n == 1:
            return _mock_reply("运行 2SLS。", tool="iv_2sls",
                               args={"path": path, "y": "y", "endog": ["x"], "instruments": ["z1", "z2"],
                                     "exog": ["w"], "cov_type": "robust"})
        if n >= 2 and ok(last):
            d = last["result"].get("data", {})
            tbl = d.get("coef_table") or []
            main = next((r for r in tbl if r["variable"] == "x"), tbl[0] if tbl else {})
            fs = (d.get("first_stage") or [{}])[0]
            ans = (f"2SLS 估计结果（N = {d.get('n')}）：\n\n"
                   f"- 内生变量 x 的系数为 {main.get('coef'):.4f}（稳健标准误 {main.get('se'):.4f}，p = {main.get('p'):.3g}）；\n"
                   f"- 第一阶段偏 F = {fs.get('f_stat'):.2f}，工具变量 z1、z2 联合显著；\n"
                   f"- 识别假设：相关性（第一阶段可检验）与排除性约束（需理论论证，不可直接检验）。"
                   "工具只通过内生变量影响结果，否则 2SLS 仍有偏。")
            return _mock_finish_from(q, obs, [
                {"name": "2SLS_x系数", "value": round(float(main.get("coef")), 4), "source": f"step {last['step']}"},
                {"name": "第一阶段F", "value": round(float(fs.get("f_stat")), 2), "source": f"step {last['step']}"},
                {"name": "样本量N", "value": d.get("n"), "source": f"step {last['step']}"},
            ], ans, ["排除性约束：工具变量只通过内生变量影响 y", "线性模型与同质处理效应（否则解释为 LATE）"],
                ["排除性约束无法用数据直接检验，依赖制度背景论证"])

    # ---------- 场景 E：PSM ----------
    if ("psm_demo" in q) or ("倾向得分" in q) or ("PSM" in q) or ("psm" in q):
        path = paths[0] if paths else "demo/psm_demo.csv"
        if n == 0:
            return _mock_reply("读取数据并体检。", plan=[
                {"id": 1, "step": "读取并体检 PSM 数据", "tool": "inspect_data"},
                {"id": 2, "step": "估计倾向得分并做卡尺最近邻匹配与平衡性检验", "tool": "psm_match"},
                {"id": 3, "step": "总结 ATT 与匹配质量", "tool": "finish"},
            ], tool="inspect_data", args={"path": path})
        if n == 1:
            return _mock_reply("运行 PSM 匹配并估计 ATT。", tool="psm_match",
                               args={"path": path, "treat": "treat", "covariates": ["size", "lev", "roa"],
                                     "outcome": "y", "caliper": 0.05})
        if n >= 2 and ok(last):
            d = last["result"].get("data", {})
            bal = d.get("balance") or []
            bad = [b["covariate"] for b in bal if not b.get("balanced_after")]
            ans = (f"PSM 匹配结果：\n\n"
                   f"- 处理组 {d.get('n_treated_total')} 个、对照组 {d.get('n_control_total')} 个；"
                   f"成功匹配处理组 {d.get('n_matched_treated')} 个，未匹配 {d.get('n_unmatched_treated')} 个；\n"
                   f"- ATT = {d.get('att'):.4f}（配对 t 检验标准误 {d.get('att_se'):.4f}，p = {d.get('att_p'):.3g}）；\n"
                   f"- 匹配后平衡性：{'全部协变量 |SMD|<=0.1' if not bad else '以下协变量仍不平衡：' + ', '.join(bad)}。\n\n"
                   "PSM 依赖条件独立假设（给定协变量处理分配与潜在结果独立），只能处理可观测混淆，"
                   "不能解决不可观测因素导致的内生性。")
            return _mock_finish_from(q, obs, [
                {"name": "ATT", "value": round(float(d.get("att")), 4), "source": f"step {last['step']}"},
                {"name": "匹配成功处理组数", "value": d.get("n_matched_treated"), "source": f"step {last['step']}"},
            ], ans, ["条件独立假设（CIA）：给定协变量，处理分配与潜在结果独立",
                     "共同支撑：只比较倾向得分重叠区域内的样本"],
                ["无法排除不可观测混淆", "未计入倾向得分估计本身的不确定性"])

    # ---------- 场景 F：合并 ----------
    if ("merge" in q.lower()) or ("合并" in q):
        if n == 0:
            if len(paths) >= 2:
                keys = ["firm_id", "year"]
                mk = re.search(r"按\s*([A-Za-z_][\w]*(?:\s*[和,，、]\s*[A-Za-z_][\w]*)*)\s*合并", q)
                if mk:
                    ks = [k for k in re.split(r"\s*[和,，、]\s*", mk.group(1)) if k]
                    if ks:
                        keys = ks
                return _mock_reply("先查看两张表的行数与键结构，再按声明的主键做 m:1 合并并检查匹配率与膨胀。", plan=[
                    {"id": 1, "step": "体检左右两张表", "tool": "inspect_data"},
                    {"id": 2, "step": f"按 {keys} 合并并做键唯一性/匹配率诊断", "tool": "merge_data"},
                    {"id": 3, "step": "总结匹配率与行数变化", "tool": "finish"},
                ], tool="merge_data", args={"left": paths[0], "right": paths[1], "on": keys,
                                            "how": "left", "validate": "m:1"})
            return _mock_reply("先列出工作目录里的数据文件。", plan=[{"id": 1, "step": "列出数据文件", "tool": "list_files"}],
                               tool="list_files", args={})
        if n >= 1 and ok(last) and last["tool"] == "merge_data":
            d = last["result"].get("data", {})
            dg = d.get("diagnostics", {})
            ans = (f"合并结果（{d.get('how')}，键 {d.get('on')}）：\n\n"
                   f"- 左表 {dg.get('left_rows')} 行、右表 {dg.get('right_rows')} 行 → 合并后 {dg.get('merged_rows')} 行；\n"
                   f"- 左表匹配率 {dg.get('left_match_rate')}，右表匹配率 {dg.get('right_match_rate')}；\n"
                   f"- 左表重复键 {dg.get('left_duplicate_keys')} 个，右表重复键 {dg.get('right_duplicate_keys')} 个，"
                   f"是否发生行数膨胀(fan-out)：{dg.get('fan_out')}。\n\n"
                   "合并前应显式声明键的唯一性（1:1 / m:1）并核对匹配率；若右表存在重复键，连接后样本会膨胀，"
                   "导致回归样本量、权重与显著性失真。")
            return _mock_finish_from(q, obs, [
                {"name": "合并后行数", "value": dg.get("merged_rows"), "source": f"step {last['step']}"},
                {"name": "左表匹配率", "value": dg.get("left_match_rate"), "source": f"step {last['step']}"},
                {"name": "右表重复键个数", "value": dg.get("right_duplicate_keys"), "source": f"step {last['step']}"},
            ], ans, ["以左表为主表做左连接，保留全部左表样本"], ["若右表有重复键，需先去重或聚合再合并"])

    # ---------- 场景 G：盈余管理 / Jones 模型 ----------
    if ("盈余管理" in q) or ("jones" in q.lower()) or ("可操控应计" in q) or ("应计" in q):
        path = paths[0] if paths else "demo/earnings_demo.csv"
        if n == 0:
            return _mock_reply("读取数据并体检字段。", plan=[
                {"id": 1, "step": "读取并体检盈余管理数据", "tool": "inspect_data"},
                {"id": 2, "step": "按行业×年度估计修正 Jones 模型并计算可操控应计 DA", "tool": "estimate_discretionary_accruals"},
                {"id": 3, "step": "总结 DA 分布与模型局限", "tool": "finish"},
            ], tool="inspect_data", args={"path": path})
        if n == 1:
            return _mock_reply("按行业×年度估计修正 Jones 模型。", tool="estimate_discretionary_accruals",
                               args={"path": path, "firm": "firm_id", "year": "year", "industry": "industry",
                                     "assets": "assets", "net_income": "ni", "cfo": "cfo",
                                     "revenue": "revenue", "receivables": "rec", "ppe": "ppe",
                                     "variant": "modified_jones"})
        if n >= 2 and ok(last):
            d = last["result"].get("data", {})
            s = d.get("da_summary", {})
            ans = (f"按行业×年度估计修正 Jones 模型（总应计 TA = 净利润 - 经营现金流，除以年初总资产）：\n\n"
                   f"- 有效样本 {s.get('n')} 个公司-年度，有效行业-年度组 {d.get('n_groups_used')} 个；\n"
                   f"- 可操控应计 DA 均值 {s.get('mean'):.4f}，中位数 {s.get('median'):.4f}，标准差 {s.get('sd'):.4f}；\n"
                   f"- DA>0 的观测 {s.get('n_positive')} 个，DA<0 的 {s.get('n_negative')} 个，|DA| 均值 {s.get('mean_absDA'):.4f}。\n\n"
                   "注意：DA 是模型残差估计而非直接观测；应计模型对行业-年度样本量、变量口径（期初资产、是否剔除应收变动）敏感，"
                   "解释为盈余管理程度时需谨慎，并配合稳健性检验（Jones vs 修正 Jones、业绩匹配等）。")
            return _mock_finish_from(q, obs, [
                {"name": "DA均值", "value": round(float(s.get("mean")), 4), "source": f"step {last['step']}"},
                {"name": "DA中位数", "value": round(float(s.get("median")), 4), "source": f"step {last['step']}"},
                {"name": "有效样本数", "value": s.get("n"), "source": f"step {last['step']}"},
            ], ans, ["总应计采用净利润减经营现金流的口径，并用上一年度期末总资产缩放",
                     "按行业×年度分别估计修正 Jones 模型，残差视为可操控应计"],
                ["DA 是估计量而非直接观测，模型口径变化会影响结论", "样本为模拟数据，仅用于演示流程"])

    # ---------- 通用兜底：Mock 模式能力有限 ----------
    if n == 0:
        return _mock_reply("先查看工作目录中有哪些数据文件。", plan=[
            {"id": 1, "step": "列出工作目录文件", "tool": "list_files"},
            {"id": 2, "step": "说明离线 Mock 模式的能力边界", "tool": "finish"},
        ], tool="list_files", args={})
    return _mock_finish_from(
        q, obs, [],
        "当前运行在离线 Mock 演示模式（未配置真实大模型 API Key）。"
        "Mock 模式仅内置了 6 类演示题（描述统计、DID、面板 FE/Hausman、IV-2SLS、PSM、数据合并）的固定脚本，"
        "无法真正理解这个问题。请在右上角「设置」中选择 DeepSeek 并填写新的 API Key（或设置环境变量 DEEPSEEK_API_KEY），"
        "即可让真实模型驱动本 Agent 回答任意金融计量问题。",
        ["当前离线 Mock 模式不调用任何大模型"],
        ["未完成真实推理与计算，本回答不构成结论"])


def _estimate_cost(usage, cfg):
    pricing = cfg.get("pricing") or {}
    pin = float(pricing.get("input_per_m", 0) or 0)
    pout = float(pricing.get("output_per_m", 0) or 0)
    pt = int((usage or {}).get("prompt_tokens", 0) or 0)
    ct = int((usage or {}).get("completion_tokens", 0) or 0)
    cost_in = pt / 1_000_000 * pin
    cost_out = ct / 1_000_000 * pout
    return {"input": round(cost_in, 6), "output": round(cost_out, 6), "total": round(cost_in + cost_out, 6),
            "currency": "USD"}


def chat(messages, cfg, max_retries=3):
    """统一模型调用入口。返回 {content, usage, latency_ms, model, provider, cost, retry_count}。"""
    provider = (cfg.get("provider") or "deepseek").lower()
    t0 = time.time()
    attempt = 0
    last_err = None
    while attempt < max_retries:
        attempt += 1
        try:
            if provider == "mock":
                content = _mock_chat(messages, cfg)
                usage = {"prompt_tokens": sum(len(str(m.get("content", ""))) for m in messages) // 3,
                         "completion_tokens": len(content) // 2,
                         "total_tokens": 0, "cache_hit_tokens": 0}
                usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
                res = {"content": content, "usage": usage, "model": "mock-demo", "raw_finish_reason": "stop"}
            elif provider == "ollama":
                res = _ollama(messages, cfg)
            else:
                res = _openai_compatible(messages, cfg)
            latency = round((time.time() - t0) * 1000)
            res["latency_ms"] = latency
            res["provider"] = provider
            res["cost"] = _estimate_cost(res.get("usage"), cfg) if provider != "mock" else {"total": 0.0, "input": 0.0, "output": 0.0, "currency": "USD"}
            res["retry_count"] = attempt - 1
            return res
        except LLMError as e:
            last_err = e
            if not e.retryable or attempt >= max_retries:
                raise
            time.sleep(min(2 ** attempt, 6))
        except Exception as e:  # noqa: BLE001
            last_err = LLMError(f"{type(e).__name__}: {e}", retryable=True)
            if attempt >= max_retries:
                raise last_err
            time.sleep(min(2 ** attempt, 6))
    raise last_err
