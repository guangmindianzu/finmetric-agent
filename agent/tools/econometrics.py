# -*- coding: utf-8 -*-
"""计量工具：OLS、面板模型(FE/RE/混合OLS+模型检验)、DID/TWFE/事件研究、IV-2SLS、PSM。"""
import warnings as _warnings

import numpy as np
import pandas as pd
from scipy import stats

from ..utils import resolve_input_path, safe_relpath, to_jsonable
from . import Param, ToolError, ToolSpec, register
from .data_tools import load_df

with _warnings.catch_warnings():
    _warnings.simplefilter("ignore")
    import statsmodels.api as sm


# ============================================================================
# 公共辅助
# ============================================================================
def _stars(p):
    if p is None or (isinstance(p, float) and np.isnan(p)):
        return ""
    return "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.1 else ""


def _as_list(v):
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    return list(v)


def _require_cols(df, cols, label="数据"):
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ToolError("invalid_args", f"{label}中缺少列 {missing}",
                        hint=f"可用列：{list(df.columns)}")


def _coef_table_from_series(params, bse, tstats, pvalues, conf):
    ci = {}
    try:
        if isinstance(conf, pd.DataFrame):
            cols = list(conf.columns)
            for name in params.index:
                if name in conf.index:
                    ci[name] = (float(conf.loc[name, cols[0]]), float(conf.loc[name, cols[-1]]))
    except Exception:
        pass
    rows = []
    for name in params.index:
        p = float(pvalues[name]) if name in pvalues.index else None
        lo, hi = ci.get(name, (None, None))
        rows.append(to_jsonable({
            "variable": str(name),
            "coef": float(params[name]),
            "se": float(bse[name]),
            "t": float(tstats[name]),
            "p": p,
            "ci_low": lo, "ci_high": hi,
            "stars": _stars(p),
        }))
    return rows


def _statsmodels_table(res):
    ci = res.conf_int()
    rows = []
    for name in res.params.index:
        p = float(res.pvalues[name])
        rows.append(to_jsonable({
            "variable": str(name), "coef": float(res.params[name]), "se": float(res.bse[name]),
            "t": float(res.tvalues[name]), "p": p,
            "ci_low": float(ci.loc[name, 0]), "ci_high": float(ci.loc[name, 1]),
            "stars": _stars(p),
        }))
    return rows


def _table_text(rows, limit=12):
    parts = []
    for r in rows[:limit]:
        parts.append(f"{r['variable']}={r['coef']:.4g}{r.get('stars','')} (se={r['se']:.4g}, p={r['p']:.4g})")
    return "；".join(parts)


def _prep_numeric(df, cols, warnings):
    for c in cols:
        if not pd.api.types.is_numeric_dtype(df[c]):
            converted = pd.to_numeric(df[c], errors="coerce")
            n_bad = int((converted.isna() & df[c].notna()).sum())
            if n_bad:
                warnings.append(f"列 {c} 有 {n_bad} 个非数值内容，已转为缺失")
            df[c] = converted
    return df


def _load_frame(ctx, path, need_cols, warnings, numeric_cols=None):
    df, abs_path = load_df(ctx, path)
    need_cols = [c for c in need_cols if c]
    _require_cols(df, need_cols)
    df = df.copy()
    if numeric_cols:
        df = _prep_numeric(df, [c for c in numeric_cols if c in df.columns], warnings)
    before = len(df)
    df = df.dropna(subset=need_cols)
    dropped = before - len(df)
    return df, abs_path, dropped


def _wald_joint(params, cov, names):
    """联合显著性 Wald 检验：b' V^{-1} b ~ chi2(q)。"""
    names = [n for n in names if n in params.index]
    if not names:
        return None
    b = np.asarray([float(params[n]) for n in names])
    V = np.asarray(cov.loc[names, names], dtype=float)
    try:
        stat = float(b @ np.linalg.pinv(V) @ b)
    except Exception:
        return None
    q = len(names)
    p = float(stats.chi2.sf(max(stat, 0.0), q))
    return {"stat": stat, "df": q, "p": p}


# ============================================================================
# 1. OLS
# ============================================================================
def _ols_regression(ctx, path, y, x, cluster=None, cov_type="HC1", add_constant=True, nw_lags=None):
    warnings = []
    x = _as_list(x)
    if not x:
        raise ToolError("invalid_args", "x 至少需要一个解释变量", hint="例如 x=[\"treated\",\"post\",\"did\"]")
    need = [y] + x + ([cluster] if cluster else [])
    df, abs_path, dropped = _load_frame(ctx, path, need, warnings, numeric_cols=[y] + x)
    if len(df) < len(x) + 2:
        raise ToolError("data_error", f"有效样本仅 {len(df)} 行，不足以估计 {len(x)} 个解释变量",
                        hint="检查缺失值、筛选条件与样本量")
    if dropped:
        warnings.append(f"因关键变量缺失剔除 {dropped} 行，有效样本 {len(df)} 行")
    X = df[x].copy()
    if add_constant:
        X = sm.add_constant(X, has_constant="add")
    yv = df[y]
    model = sm.OLS(yv, X)
    if cluster:
        groups = df[cluster]
        if groups.nunique() < 2:
            raise ToolError("data_error", f"聚类变量 {cluster} 只有 {groups.nunique()} 个取值",
                            hint="检查聚类层级列是否正确")
        fit_kw = {"cov_type": "cluster", "cov_kwds": {"groups": groups}}
        used_cov = f"cluster({cluster})"
        if groups.nunique() < 30:
            warnings.append(f"聚类数仅 {groups.nunique()} 个（<30），聚类稳健标准误可能偏小，推断需谨慎")
    elif cov_type == "HAC":
        lags = int(nw_lags) if nw_lags is not None else int(np.floor(4 * (len(df) / 100.0) ** (2.0 / 9.0)))
        lags = max(lags, 1)
        fit_kw = {"cov_type": "HAC", "cov_kwds": {"maxlags": lags}}
        used_cov = f"HAC({lags})"
    else:
        fit_kw = {"cov_type": cov_type if cov_type in ("HC0", "HC1", "HC2", "HC3", "nonrobust") else "HC1"}
        used_cov = fit_kw["cov_type"]
    res = model.fit(**fit_kw)

    # VIF（不含常数）
    vif = []
    try:
        from statsmodels.stats.outliers_influence import variance_inflation_factor
        Xv = sm.add_constant(df[x], has_constant="add")
        for i, c in enumerate(Xv.columns):
            if c == "const":
                continue
            v = variance_inflation_factor(Xv.values, i)
            vif.append({"variable": c, "vif": float(v) if np.isfinite(v) else None})
        high_vif = [v["variable"] for v in vif if v["vif"] and v["vif"] > 10]
        if high_vif:
            warnings.append(f"VIF>10 的变量：{high_vif}，存在较严重多重共线性")
    except Exception:
        pass

    table = _statsmodels_table(res)
    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "y": y, "x": x,
        "n": int(res.nobs), "n_dropped": int(dropped),
        "cov_type": used_cov, "r2": float(res.rsquared),
        "adj_r2": float(res.rsquared_adj), "f_stat": float(res.fvalue) if res.fvalue is not None else None,
        "f_p": float(res.f_pvalue) if res.f_pvalue is not None else None,
        "rmse": float(np.sqrt(res.mse_resid)), "coef_table": table, "vif": vif,
        "fitted_form": f"{y} = " + " + ".join(
            f"{r['coef']:.4f}*{r['variable']}" for r in table),
    }
    summary = (f"OLS（{y} 对 {', '.join(x)}，标准误={used_cov}）：N={int(res.nobs)}，"
               f"R²={res.rsquared:.4f}，调整R²={res.rsquared_adj:.4f}；" + _table_text(table))
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="ols_regression",
    description="普通最小二乘回归（可加稳健标准误 HC1/HC3 或聚类标准误 cluster），返回系数表、标准误、t、p、置信区间、R²、F 统计量与 VIF。",
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("y", "string", "被解释变量列名", required=True),
        Param("x", "array", "解释变量列名数组", required=True),
        Param("cluster", "string", "聚类变量列名（如 firm_id；可选）"),
        Param("cov_type", "string", "无聚类时的协方差类型：HC1/HC0/HC2/HC3/nonrobust/HAC", default="HC1",
              enum=["HC1", "HC0", "HC2", "HC3", "nonrobust", "HAC"]),
        Param("nw_lags", "integer", "HAC(Newey-West) 滞后阶数（默认自动 4*(N/100)^(2/9)）"),
        Param("add_constant", "boolean", "是否自动加入常数项", default=True),
    ],
    handler=_ols_regression,
    tags=["econometrics"],
    output="{path,y,x,n,n_dropped,cov_type,r2,adj_r2,f_stat,f_p,rmse,coef_table:[{variable,coef,se,t,p,ci_low,ci_high,stars}],vif,fitted_form}",
))


# ============================================================================
# 2. 面板模型 FE / RE / Pooled + 模型检验
# ============================================================================
def _panel_fit(kind, dep, exog, entity_effects=True, time_effects=True, cov="unadjusted", cluster=None, clusters=None):
    from linearmodels.panel import PanelOLS, PooledOLS, RandomEffects
    with _warnings.catch_warnings():
        _warnings.simplefilter("ignore")
        if kind == "fe":
            mod = PanelOLS(dep, exog, entity_effects=entity_effects, time_effects=time_effects,
                           drop_absorbed=True)
        elif kind == "re":
            mod = RandomEffects(dep, exog)
        else:
            mod = PooledOLS(dep, exog)
        if clusters is not None:
            return mod.fit(cov_type="clustered", clusters=clusters)
        if cov == "clustered":
            if cluster == "entity":
                return mod.fit(cov_type="clustered", cluster_entity=True)
            if cluster == "time":
                return mod.fit(cov_type="clustered", cluster_time=True)
            if cluster == "both":
                return mod.fit(cov_type="clustered", cluster_entity=True, cluster_time=True)
        if cov == "robust":
            return mod.fit(cov_type="robust")
        return mod.fit(cov_type="unadjusted")


def _panel_model(ctx, path, y, x, entity, time, model="fe", entity_effects=True,
                 time_effects=True, cluster="entity", tests=True, cluster_col=None, add_constant=True):
    warnings = []
    x = _as_list(x)
    if not x:
        raise ToolError("invalid_args", "x 至少需要一个解释变量")
    need = [y, entity, time] + x + ([cluster_col] if cluster_col else [])
    df, abs_path, dropped = _load_frame(ctx, path, need, warnings, numeric_cols=[y] + x)
    if dropped:
        warnings.append(f"因关键变量缺失剔除 {dropped} 行，有效样本 {len(df)} 行")
    dup_mask = df.duplicated(subset=[entity, time], keep=False)
    if dup_mask.any():
        dups = df.loc[dup_mask, [entity, time]].drop_duplicates().head(5).to_dict(orient="records")
        raise ToolError("data_error",
                        f"面板主键 ({entity}, {time}) 不唯一：有 {int(dup_mask.sum())} 行重复（示例 {dups}）",
                        hint="先确认重复原因：用 merge_data 的 validate 检查，或去重/加总后再做面板回归")
    n_entities = int(df[entity].nunique())
    n_periods = int(df[time].nunique())
    if n_entities < 2 or n_periods < 2:
        raise ToolError("data_error", f"面板维度不足：实体数={n_entities}，时期数={n_periods}",
                        hint="至少需要 2 个实体和 2 个时期；单一横截面请用 ols_regression")
    pdata = df.set_index([entity, time]).sort_index()
    dep = pd.to_numeric(pdata[y], errors="coerce").astype(float)
    X = pdata[x].astype(float)
    Xc = sm.add_constant(X, has_constant="add") if add_constant else X.copy()

    # 主模型
    cl_groups = None
    if cluster_col:
        if cluster_col not in pdata.columns:
            raise ToolError("invalid_args", f"cluster_col={cluster_col!r} 不在数据列中", hint=f"可用列：{list(df.columns)[:40]}")
        cl_groups = pdata[cluster_col].astype(str).values.reshape(-1)
        n_cl = int(pdata[cluster_col].nunique())
        if n_cl < 30:
            warnings.append(f"按 {cluster_col} 聚类只有 {n_cl} 个簇（<30），聚类标准误可能偏小")
        cluster = f"col:{cluster_col}"
    if model == "fe":
        exog_main = X.copy() if entity_effects else Xc.copy()
        if cl_groups is not None:
            res = _panel_fit("fe", dep, exog_main, entity_effects, time_effects, "clustered", clusters=cl_groups)
        else:
            res = _panel_fit("fe", dep, exog_main, entity_effects, time_effects,
                             "clustered" if cluster in ("entity", "time", "both") else ("robust" if cluster == "robust" else "unadjusted"),
                             cluster)
    elif model == "re":
        if cl_groups is not None:
            res = _panel_fit("re", dep, Xc, cov="clustered", clusters=cl_groups)
        else:
            res = _panel_fit("re", dep, Xc,
                             cov="clustered" if cluster in ("entity",) else ("robust" if cluster == "robust" else "unadjusted"),
                             cluster=cluster)
        if cluster not in (None, "none", "entity", "robust") and cl_groups is None:
            warnings.append(f"RandomEffects 不支持 cluster={cluster}，已改用普通标准误")
    elif model == "pooled":
        if cl_groups is not None:
            res = _panel_fit("pooled", dep, Xc, cov="clustered", clusters=cl_groups)
        else:
            res = _panel_fit("pooled", dep, Xc,
                             cov="clustered" if cluster in ("entity", "time", "both") else ("robust" if cluster == "robust" else "unadjusted"),
                             cluster=cluster)
    else:
        raise ToolError("invalid_args", f"model={model!r} 不支持", hint="model 可选 fe / re / pooled")

    table = _coef_table_from_series(res.params, res.std_errors, res.tstats, res.pvalues, res.conf_int())
    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "y": y, "x": x, "model": model,
        "entity": entity, "time": time,
        "entity_effects": bool(entity_effects) if model == "fe" else False,
        "time_effects": bool(time_effects) if model == "fe" else False,
        "cov_type": ("clustered:" + str(cluster)) if cluster_col else (("clustered:" + str(cluster)) if cluster in ("entity", "time", "both") else (cluster or "unadjusted")),
        "n": int(res.nobs), "n_dropped": int(dropped),
        "n_entities": n_entities, "n_periods": n_periods,
        "cluster_col": cluster_col,
        "balanced": bool(len(df) == n_entities * n_periods),
        "r2": float(getattr(res, "rsquared", np.nan)),
        "r2_within": float(getattr(res, "rsquared_within", np.nan)) if model == "fe" else None,
        "r2_overall": float(getattr(res, "rsquared_overall", np.nan)) if hasattr(res, "rsquared_overall") else None,
        "coef_table": table,
    }
    if cluster in ("entity",) and n_entities < 30:
        warnings.append(f"聚类实体数仅 {n_entities} 个（<30），聚类稳健标准误与 t 检验可能失真，建议谨慎解释或做 wild bootstrap")
    absorbed = [c for c in x if c not in set(res.params.index)]
    if absorbed:
        warnings.append(f"以下变量被固定效应完全吸收或共线而剔除：{absorbed}")

    # ---------------- 模型检验（经典非稳健协方差，使用同一估计样本） ----------------
    if tests and model in ("fe", "re", "pooled"):
        try:
            tests_out = {}
            res_pool_nr = _panel_fit("pooled", dep, Xc, cov="unadjusted")
            res_fe_nr = _panel_fit("fe", dep, X, entity_effects=True, time_effects=False, cov="unadjusted")
            res_re_nr = _panel_fit("re", dep, Xc if add_constant else X, cov="unadjusted")
            n = int(res_pool_nr.nobs)
            # (1) F 检验：混合 OLS vs 个体固定效应
            rss_p = float(np.sum(np.asarray(res_pool_nr.resids) ** 2))
            rss_fe = float(np.sum(np.asarray(res_fe_nr.resids) ** 2))
            q = n_entities - 1
            df_den = n - n_entities - len(x)
            if df_den > 0 and rss_fe > 0:
                f_stat = ((rss_p - rss_fe) / q) / (rss_fe / df_den)
                f_p = float(stats.f.sf(f_stat, q, df_den))
                tests_out["f_pooled_vs_fe"] = {
                    "stat": float(f_stat), "df1": q, "df2": df_den, "p": f_p,
                    "null": "个体效应全部为 0（混合 OLS 足够）",
                    "conclusion": "拒绝原假设：存在个体效应，混合 OLS 不合适，优先 FE/RE" if f_p < 0.05
                                  else "不能拒绝原假设：没有证据表明存在个体效应"}
            # (2) Breusch-Pagan LM 检验：混合 OLS vs 随机效应
            e = np.asarray(res_pool_nr.resids).reshape(-1)
            idx_ent = pdata.index.get_level_values(0)
            grp_sum = pd.Series(e).groupby(idx_ent).sum()
            N = len(grp_sum)
            T = n / N
            if abs(T - 1) > 1e-9:
                lm = (n / (2.0 * (T - 1.0))) * ((float((grp_sum ** 2).sum()) / float((e ** 2).sum())) - 1.0) ** 2
                lm_p = float(stats.chi2.sf(max(lm, 0.0), 1))
                tests_out["bp_lm_pooled_vs_re"] = {
                    "stat": float(lm), "df": 1, "p": lm_p,
                    "null": "个体随机效应方差为 0（混合 OLS 足够）",
                    "conclusion": "拒绝原假设：存在个体随机效应，混合 OLS 不合适" if lm_p < 0.05
                                  else "不能拒绝原假设：混合 OLS 可接受",
                    "note": "非平衡面板时使用平均 T 的近似公式" if len(df) != n_entities * n_periods else "",
                }
            # (3) Hausman 检验：FE vs RE
            common = [c for c in x if c in res_fe_nr.params.index and c in res_re_nr.params.index]
            if common:
                b_fe = res_fe_nr.params[common].astype(float)
                b_re = res_re_nr.params[common].astype(float)
                V = res_fe_nr.cov.loc[common, common].astype(float).values - \
                    res_re_nr.cov.loc[common, common].astype(float).values
                diff = (b_fe - b_re).values
                eig = np.linalg.eigvalsh((V + V.T) / 2)
                note = ""
                if eig.min() < -1e-10:
                    note = "方差差矩阵非正定（常见于小样本），Hausman 统计量按广义逆计算，结论仅供参考"
                    warnings.append(note)
                raw_stat = float(diff @ np.linalg.pinv(V) @ diff)
                if raw_stat < 0:
                    note = (note + "；" if note else "") + f"原始 Hausman 统计量为负（{raw_stat:.3f}），按 0 处理，视为不拒绝 RE"
                stat = max(raw_stat, 0.0)
                dfh = len(common)
                hp = float(stats.chi2.sf(stat, dfh))
                tests_out["hausman_fe_vs_re"] = {
                    "stat": stat, "df": dfh, "p": hp,
                    "null": "个体效应与解释变量不相关（RE 一致且有效）",
                    "conclusion": "拒绝原假设：应选固定效应 FE（RE 估计有偏）" if hp < 0.05
                                  else "不能拒绝原假设：RE 更有效，可优先 RE（仍可报告 FE 作稳健性）",
                    "note": note,
                }
            data["tests"] = to_jsonable(tests_out)
            # 自动选择建议
            rej = lambda k: k in tests_out and tests_out[k].get("p") is not None and tests_out[k]["p"] < 0.05
            rec = []
            if "f_pooled_vs_fe" in tests_out:
                rec.append("混合OLS vs FE：" + ("拒绝混合OLS→存在个体效应" if rej("f_pooled_vs_fe") else "不拒绝混合OLS"))
            if "bp_lm_pooled_vs_re" in tests_out:
                rec.append("混合OLS vs RE：" + ("拒绝混合OLS→存在随机效应" if rej("bp_lm_pooled_vs_re") else "不拒绝混合OLS"))
            if "hausman_fe_vs_re" in tests_out:
                rec.append("FE vs RE(Hausman)：" + ("拒绝RE→选FE" if rej("hausman_fe_vs_re") else "不拒绝RE→RE更有效"))
            data["selection_advice"] = "；".join(rec) + "。最终选择还需结合研究问题（是否需要估计时不变变量、是否允许效应与解释变量相关）。"
        except Exception as e:  # 检验失败不影响主回归输出
            warnings.append(f"模型检验计算失败：{type(e).__name__}: {e}")

    summary = (f"{model.upper()} 面板回归（{y} ~ {', '.join(x)}，实体={entity}，时间={time}，"
               f"标准误={data['cov_type']}）：N={data['n']}，实体={n_entities}，时期={n_periods}；"
               + _table_text(table))
    if data.get("selection_advice"):
        summary += "；" + data["selection_advice"]
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="panel_model",
    description=("面板数据回归：支持固定效应 fe（可设 entity_effects/time_effects）、随机效应 re、混合 OLS pooled；"
                 "可选聚类标准误（entity/time/both/robust/none）。默认同时输出模型检验：F 检验(混合 vs FE)、"
                 "Breusch-Pagan LM(混合 vs RE)、Hausman(FE vs RE) 及选择建议。要求 (entity,time) 唯一。"),
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("y", "string", "被解释变量", required=True),
        Param("x", "array", "解释变量数组", required=True),
        Param("entity", "string", "个体标识列（如 firm_id）", required=True),
        Param("time", "string", "时间标识列（如 year）", required=True),
        Param("model", "string", "模型：fe / re / pooled", default="fe", enum=["fe", "re", "pooled"]),
        Param("entity_effects", "boolean", "FE 是否包含个体效应", default=True),
        Param("time_effects", "boolean", "FE 是否包含时间效应", default=True),
        Param("cluster", "string", "标准误类型：entity/time/both/robust/none", default="entity",
              enum=["entity", "time", "both", "robust", "none"]),
        Param("cluster_col", "string", "按指定列聚类（如行业 sic2；提供时优先于 cluster）"),
        Param("tests", "boolean", "是否输出模型选择检验", default=True),
        Param("add_constant", "boolean", "RE/Pooled 是否另加常数项（默认 True；设为 False 时随机效应不含截距，常数并入个体效应）", default=True),
    ],
    handler=_panel_model,
    tags=["econometrics"],
    output="{path,y,x,model,n,n_entities,n_periods,balanced,r2,r2_within,coef_table, tests:{f_pooled_vs_fe,bp_lm_pooled_vs_re,hausman_fe_vs_re}, selection_advice}",
))


# ============================================================================
# 3. DID / TWFE / 事件研究
# ============================================================================
def _did_estimate(ctx, path, y, entity, time, treat, post=None, x=None, cluster="entity",
                  event_time=None, dynamic=False, baseline=-1):
    warnings = []
    x = _as_list(x)
    # event_time 允许缺失（从未处理组留空，作为对照保留），因此不放入 dropna 列表
    need = [y, entity, time, treat] + ([post] if post else []) + x
    if not (dynamic or event_time):
        need = need + ([event_time] if event_time else [])
    df, abs_path, dropped = _load_frame(ctx, path, need, warnings, numeric_cols=[y, treat] + ([post] if post else []) + x)
    if dropped:
        warnings.append(f"因关键变量缺失剔除 {dropped} 行，有效样本 {len(df)} 行")
    dup_mask = df.duplicated(subset=[entity, time], keep=False)
    if dup_mask.any():
        raise ToolError("data_error",
                        f"面板主键 ({entity}, {time}) 不唯一：{int(dup_mask.sum())} 行重复",
                        hint="DID 回归要求每个个体每期只有一行；先检查重复记录")
    n_entities = int(df[entity].nunique())
    n_periods = int(df[time].nunique())
    pdata = df.set_index([entity, time]).sort_index()
    dep = pd.to_numeric(pdata[y], errors="coerce").astype(float)

    cov = "clustered" if cluster in ("entity", "time", "both") else ("robust" if cluster == "robust" else "unadjusted")

    # ------------- 动态效应 / 事件研究 -------------
    if dynamic or event_time:
        if not event_time:
            raise ToolError("invalid_args", "dynamic=true 时必须提供 event_time（相对政策时点的期数，政策当期=0，事前为负）",
                            hint="例如 year - first_treat_year；从未处理组请留空(NaN)")
        if event_time not in df.columns:
            raise ToolError("invalid_args", f"数据中不存在 event_time 列 {event_time!r}",
                            hint=f"可用列：{list(df.columns)}")
        et = pd.to_numeric(pdata[event_time], errors="coerce")
        n_never = int(et.isna().sum())
        if n_never:
            warnings.append(f"event_time 有 {n_never} 行为空，按其作为从未处理/未进入处理期的对照观测保留（所有事件期虚拟变量=0）")
        ks = sorted(et.dropna().astype(int).unique().tolist())
        if baseline not in ks:
            raise ToolError("data_error", f"基准期 {baseline} 不在 event_time 取值中（现有：{ks}）",
                            hint="通常以政策前一期 -1 为基准；检查 event_time 计算（从未处理组留空）")
        if not any(k < baseline for k in ks):
            raise ToolError("data_error", "没有政策前（k<0）的期数，无法估计动态效应或做平行趋势检验",
                            hint="检查 event_time 定义；若只有处理后数据，只能做 2x2 DID 并声明无法检验事前趋势")
        dyn = []
        for k in ks:
            if k == baseline:
                continue
            nm = f"ev_m{-k}" if k < 0 else f"ev_p{k}"
            dyn.append((k, nm))
        # 若所有单位最终都被处理（没有从未处理组），完全饱和的事件期虚拟变量与双向固定效应存在共线，
        # 需要额外剔除一个处理后期作为归一化。
        all_treated = (n_never == 0)
        if all_treated:
            post_ks = [k for k, _ in dyn if k > baseline]
            if post_ks:
                drop_k = max(post_ks)
                dyn = [(k, nm) for k, nm in dyn if k != drop_k]
                warnings.append(f"样本中没有从未处理组（所有单位最终都被处理）：为避免事件期虚拟变量与双向固定效应完全共线，"
                                f"额外剔除了 k={drop_k} 的虚拟变量作为归一化；该设定依赖同质性处理效应假设，"
                                "更稳健的做法是使用 Callaway–Sant'Anna 或 Sun–Abraham 估计量")
            else:
                raise ToolError("data_error", "没有处理后（k>0）的期数，且不存在从未处理组，无法识别动态效应")
        eti = et.fillna(-99999).astype(int)
        Xdyn = pd.DataFrame({nm: (eti == k).astype(float) for k, nm in dyn}, index=pdata.index)
        if x:
            Xdyn = pd.concat([Xdyn, pdata[x].astype(float)], axis=1)
        res = _panel_fit("fe", dep, Xdyn, True, True, cov, cluster)
        table = _coef_table_from_series(res.params, res.std_errors, res.tstats, res.pvalues, res.conf_int())
        tmap = {r["variable"]: r for r in table}
        event_coefs = []
        for k, nm in dyn:
            r = tmap.get(nm)
            if r:
                event_coefs.append({"event_time": int(k), "variable": nm, "coef": r["coef"], "se": r["se"],
                                    "t": r["t"], "p": r["p"], "ci_low": r["ci_low"], "ci_high": r["ci_high"],
                                    "stars": r["stars"]})
        pre_names = [nm for k, nm in dyn if k < baseline]
        wald = _wald_joint(res.params, res.cov, pre_names) if pre_names else None
        pre_reject = bool(wald and wald["p"] < 0.05)
        post_rows = [r for r in event_coefs if r["event_time"] > baseline]
        avg_post = float(np.mean([r["coef"] for r in post_rows])) if post_rows else None
        data = {
            "path": safe_relpath(abs_path, ctx.workspace), "mode": "dynamic", "y": y,
            "entity": entity, "time": time, "event_time": event_time, "baseline": baseline,
            "cov_type": ("clustered:" + str(cluster)) if cov == "clustered" else (cluster or "unadjusted"),
            "n": int(res.nobs), "n_entities": n_entities, "n_periods": n_periods,
            "event_coefs": to_jsonable(event_coefs),
            "n_pre_periods": len([k for k in ks if k < baseline]),
            "n_post_periods": len([k for k in ks if k > baseline]),
            "pre_trend_test": to_jsonable({**wald, "reject_parallel_trend_at_5pct": pre_reject,
                                           "null": "所有政策前相对期系数联合为 0（平行趋势成立）"}) if wald else None,
            "avg_post_effect": avg_post,
            "coef_table": table,
            "full_coef_table": table,
        }
        if wald:
            if pre_reject:
                warnings.append(f"政策前系数联合检验在 5% 水平显著（p={wald['p']:.4f}）：平行趋势假设受到质疑，"
                                "DID 估计的因果解释不成立，需要检查事前趋势、预期效应或处理组选择")
            else:
                warnings.append("未能拒绝政策前系数联合为 0，但这只是“未发现显著违背”，"
                                "不能证明平行趋势成立；低功效或只有少数事前时期时尤其如此")
        if data["n_pre_periods"] < 2:
            warnings.append("政策前只有 1 期，无法评估事前趋势形态，平行趋势假设无法检验")
        if n_entities < 30 and cov == "clustered":
            warnings.append(f"聚类实体数仅 {n_entities} 个（<30），聚类标准误可能偏小")
        summary = (f"动态 DID / 事件研究（基准期 k={baseline}，N={data['n']}，实体={n_entities}）："
                   + "；".join(f"k={r['event_time']}: {r['coef']:.4f}{r['stars']} (se={r['se']:.4f})"
                              for r in event_coefs[:10])
                   + (f"；事前趋势联合检验 p={wald['p']:.4f}" if wald else "；无事前系数可检验"))
        return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}

    # ------------- 二值 DID / 多期 TWFE -------------
    if post is None:
        raise ToolError("invalid_args", "二值 DID 需要提供 post（0/1 政策后指示变量）；"
                        "若是分批实施且已构造好政策后指示变量，可直接传 post；"
                        "动态效应请传 event_time 且 dynamic=true",
                        hint="先用 build_indicator 生成 treat*post 或 post 列，再调用 did_estimate")
    if treat == entity:
        raise ToolError("invalid_args", "treat 与 entity 不能是同一列", hint="treat 应为 0/1 处理组指示变量")
    treat_s = pd.to_numeric(pdata[treat], errors="coerce")
    if post == time:
        # 允许直接用 0/1 时期列同时作为 time 与 post（例如 did_demo 中只有 pre/post 两期）
        post_s = pd.Series(pd.to_numeric(pdata.index.get_level_values(1), errors="coerce"), index=pdata.index)
    else:
        post_s = pd.to_numeric(pdata[post], errors="coerce")
    if treat_s.isna().any() or post_s.isna().any():
        raise ToolError("data_error", f"{treat} 或 {post} 存在非 0/1 取值/缺失",
                        hint="treat 与 post 需为 0/1 数值变量")
    tv = set(treat_s.unique().tolist())
    pv = set(post_s.unique().tolist())
    if not tv.issubset({0, 1}) or not pv.issubset({0, 1}):
        raise ToolError("data_error", f"treat 取值 {sorted(tv)}，post 取值 {sorted(pv)}；二值 DID 要求均为 0/1",
                        hint="若是分批实施，请生成 post 指示（处理时点之后=1）并确保 treat 为是否曾被处理")
    if len(tv) < 2:
        raise ToolError("data_error", f"{treat} 没有变异（取值 {sorted(tv)}），无法区分处理组与对照组")
    if len(pv) < 2:
        raise ToolError("data_error", f"{post} 没有变异（取值 {sorted(pv)}），没有处理后观测")
    did = treat_s * post_s

    # 四格均值
    yv = dep
    def cell_mean(t, p):
        m = (treat_s == t) & (post_s == p)
        return float(yv[m].mean()) if m.any() else None, int(m.sum())
    c0, n00 = cell_mean(0, 0); c1, n01 = cell_mean(0, 1)
    t0, n10 = cell_mean(1, 0); t1, n11 = cell_mean(1, 1)
    did_cell = None
    if None not in (c0, c1, t0, t1):
        did_cell = (t1 - t0) - (c1 - c0)

    Xreg = pd.DataFrame({"did": did.astype(float)}, index=pdata.index)
    if x:
        Xreg = pd.concat([Xreg, pdata[x].astype(float)], axis=1)
    res = _panel_fit("fe", dep, Xreg, True, True, cov, cluster)
    table = _coef_table_from_series(res.params, res.std_errors, res.tstats, res.pvalues, res.conf_int())
    main = next((r for r in table if r["variable"] == "did"), None)
    if main is None:
        raise ToolError("data_error", "did 项被固定效应吸收，无法识别（可能处理在所有个体/时期完全相同）",
                        hint="检查 treat、post 是否有变异，以及处理是否只发生在单一横截面")
    n_treat_ent = int(treat_s.groupby(level=0).max().sum())
    n_ctrl_ent = n_entities - n_treat_ent
    warnings.append("DID 的核心识别假设是平行趋势（若无处理，两组结果变化趋势相同）；回归只给出数值，不检验该假设")
    if n_periods == 2:
        warnings.append(f"只有 2 期数据（1 期事前、1 期事后）：无法检验事前平行趋势，因果解释完全依赖假设")
    elif pdata.index.get_level_values(1).nunique() > 2:
        warnings.append("数据超过 2 期：请确认用 event_time + dynamic=true 检查各期动态效应与事前趋势，"
                        "而不仅是二值 DID；若处理时点分批，TWFE 可能存在异质性处理效应偏误"
                        "（Goodman-Bacon 分解、负权重），需谨慎")
    if n_entities < 30 and cov == "clustered":
        warnings.append(f"聚类实体数仅 {n_entities} 个（<30），聚类标准误可能偏小")
    ci = (main["ci_low"], main["ci_high"])
    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "mode": "binary", "y": y,
        "entity": entity, "time": time, "treat": treat, "post": post,
        "cov_type": ("clustered:" + str(cluster)) if cov == "clustered" else (cluster or "unadjusted"),
        "estimate": main["coef"], "se": main["se"], "t": main["t"], "p": main["p"],
        "ci_low": ci[0], "ci_high": ci[1], "stars": main["stars"],
        "did_cell": did_cell,
        "cell_means": to_jsonable({
            "control_pre": c0, "control_post": c1, "treated_pre": t0, "treated_post": t1,
            "n_control_pre": n00, "n_control_post": n01, "n_treated_pre": n10, "n_treated_post": n11,
        }),
        "n": int(res.nobs), "n_entities": n_entities, "n_periods": n_periods,
        "n_treated_entities": n_treat_ent, "n_control_entities": n_ctrl_ent,
        "r2_within": float(getattr(res, "rsquared_within", np.nan)),
        "coef_table": table, "full_coef_table": table,
        "identifying_assumption": "平行趋势假设：若无政策，处理组与对照组结果本应具有相同变化趋势；"
                                  "且处理期内没有同时发生的其他冲击。",
    }
    summary = (f"TWFE-DID（{y}，treat={treat}，post={post}，实体+时间固定效应，标准误={data['cov_type']}）："
               f"DID 估计 = {main['coef']:.4f}{main['stars']}，se={main['se']:.4f}，t={main['t']:.3f}，p={main['p']:.4f}，"
               f"95%CI=[{ci[0]:.4f}, {ci[1]:.4f}]，N={data['n']}（处理实体 {n_treat_ent}，对照实体 {n_ctrl_ent}）"
               + (f"；四格 DID={did_cell:.4f}" if did_cell is not None else ""))
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="did_estimate",
    description=("双重差分估计。二值设计：传 treat(0/1) 与 post(0/1)，返回四格均值、TWFE 估计量、聚类标准误与显著性；"
                 "动态设计：传 event_time（相对政策期，政策前为负，政策当期 0）且 dynamic=true，返回各相对期系数与事前趋势联合检验。"),
    params=[
        Param("path", "string", "面板数据路径", required=True),
        Param("y", "string", "结果变量列名", required=True),
        Param("entity", "string", "个体标识列（如 firm_id / city_id）", required=True),
        Param("time", "string", "时期标识列（如 year）", required=True),
        Param("treat", "string", "处理组指示列（0/1，曾受处理=1）", required=True),
        Param("post", "string", "政策后指示列（0/1，二值 DID 必填）"),
        Param("x", "array", "额外控制变量数组（可选）"),
        Param("cluster", "string", "标准误：entity/time/both/robust/none", default="entity",
              enum=["entity", "time", "both", "robust", "none"]),
        Param("event_time", "string", "相对政策期列（动态效应/事件研究用，政策前为负）"),
        Param("dynamic", "boolean", "是否做动态效应/事件研究", default=False),
        Param("baseline", "integer", "动态效应基准期（默认 -1）", default=-1),
    ],
    handler=_did_estimate,
    tags=["econometrics"],
    output="二值：{estimate,se,t,p,ci_low,ci_high,did_cell,cell_means,n,n_treated_entities,n_control_entities,coef_table,...}；动态：{event_coefs:[{event_time,coef,se,t,p,...}],pre_trend_test:{stat,df,p,reject_parallel_trend_at_5pct},avg_post_effect,...}",
))


# ============================================================================
# 4. IV / 2SLS
# ============================================================================
def _iv_2sls(ctx, path, y, endog, instruments, exog=None, cluster=None, cov_type="robust"):
    warnings = []
    endog = _as_list(endog)
    instruments = _as_list(instruments)
    exog = _as_list(exog)
    if not endog or not instruments:
        raise ToolError("invalid_args", "endog 与 instruments 都不能为空",
                        hint="例如 endog=[\"x\"], instruments=[\"z1\",\"z2\"]")
    if len(instruments) < len(endog):
        raise ToolError("data_error",
                        f"识别不足：内生变量 {len(endog)} 个，排除性工具 {len(instruments)} 个（秩序条件不满足）",
                        hint="工具变量个数至少不少于内生变量个数；否则模型不可识别")
    need = [y] + endog + instruments + exog + ([cluster] if cluster else [])
    df, abs_path, dropped = _load_frame(ctx, path, need, warnings,
                                        numeric_cols=[y] + endog + instruments + exog)
    if dropped:
        warnings.append(f"因关键变量缺失剔除 {dropped} 行，有效样本 {len(df)} 行")
    if len(df) <= len(endog) + len(instruments) + len(exog) + 2:
        raise ToolError("data_error", f"有效样本 {len(df)} 行过少，无法估计 IV 模型")

    from linearmodels.iv import IV2SLS
    Y = df[y].astype(float)
    Ex = sm.add_constant(df[exog].astype(float), has_constant="add") if exog else \
        pd.DataFrame({"const": np.ones(len(df))}, index=df.index)
    En = df[endog].astype(float)
    Iv = df[instruments].astype(float)
    mod = IV2SLS(Y, Ex, En, Iv)
    cov = cov_type if cov_type in ("robust", "unadjusted", "clustered") else "robust"
    if cov == "clustered":
        if not cluster:
            raise ToolError("invalid_args", "cov_type=clustered 时必须提供 cluster 列")
        groups = df[cluster]
        if groups.nunique() < 30:
            warnings.append(f"聚类数仅 {groups.nunique()} 个（<30），聚类稳健标准误可能偏小")
        res = mod.fit(cov_type="clustered", clusters=groups)
    else:
        res = mod.fit(cov_type=cov)
    table = _coef_table_from_series(res.params, res.std_errors, res.tstats, res.pvalues, res.conf_int())

    # ---- 第一阶段（逐内生变量，OLS + 工具联合检验） ----
    first_stage = []
    v_resids = {}
    for e in endog:
        X1 = pd.concat([Ex, Iv], axis=1)
        fs = sm.OLS(En[e], X1).fit()
        if cov == "clustered":
            fs_test = sm.OLS(En[e], X1).fit(cov_type="cluster", cov_kwds={"groups": df[cluster]})
        else:
            fs_test = sm.OLS(En[e], X1).fit(cov_type="HC1")
        fs_table = _statsmodels_table(fs_test)
        tmap = {r["variable"]: r for r in fs_table}
        # 经典偏 F（对应 linearmodels first_stage f.stat）
        try:
            f_test = fs.f_test(" = 0, ".join(instruments) + " = 0")
            f_stat = float(np.squeeze(f_test.fvalue))
            f_p = float(np.squeeze(f_test.pvalue))
        except Exception:
            f_stat, f_p = None, None
        wald = None
        try:
            b = fs_test.params[instruments].values.astype(float)
            V = fs_test.cov_params().loc[instruments, instruments].values.astype(float)
            wstat = float(b @ np.linalg.pinv(V) @ b)
            wald = {"stat": wstat, "df": len(instruments), "p": float(stats.chi2.sf(max(wstat, 0), len(instruments)))}
        except Exception:
            pass
        fs_r2 = float(fs.rsquared)
        first_stage.append(to_jsonable({
            "endog": e, "n": int(fs.nobs), "r2": fs_r2,
            "instruments": [{"variable": i, **{k: tmap[i][k] for k in ("coef", "se", "t", "p", "stars")}} for i in instruments if i in tmap],
            "f_stat": f_stat, "f_p": f_p,
            "f_robust_wald": wald["stat"] if wald else None,
            "f_robust_wald_p": wald["p"] if wald else None,
            "weak_instrument": bool((f_stat is not None and f_stat < 10) or
                                    (wald is not None and wald["stat"] < 10)),
        }))
        v_resids[f"dwh_v_{e}"] = fs.resid
        if f_stat is not None and f_stat < 10:
            warnings.append(f"内生变量 {e} 的第一阶段偏 F={f_stat:.3f} < 10，存在弱工具变量风险"
                            "（Staiger-Stock 经验法则）；弱工具会使 2SLS 有偏且 t 推断失真")
        if wald is not None and wald["stat"] < 10:
            warnings.append(f"内生变量 {e} 的稳健 Wald 联合检验={wald['stat']:.3f} < 10，工具变量可能较弱")

    # ---- 内生性检验（DWH / Wu-Hausman 回归形式） ----
    dwh = None
    try:
        Vdf = pd.DataFrame(v_resids)
        Xd = pd.concat([Ex, En, Vdf], axis=1)
        dwh_fit = sm.OLS(Y, Xd).fit(cov_type="cluster", cov_kwds={"groups": df[cluster]}) if cov == "clustered" \
            else sm.OLS(Y, Xd).fit(cov_type="HC1")
        vnames = list(Vdf.columns)
        if cov == "clustered":
            b = dwh_fit.params[vnames].values.astype(float)
            V = dwh_fit.cov_params().loc[vnames, vnames].values.astype(float)
            w = float(b @ np.linalg.pinv(V) @ b)
            wp = float(stats.chi2.sf(max(w, 0), len(vnames)))
            dwh = {"stat": w, "df": len(vnames), "p": wp, "type": "Wald (cluster-robust) regression-based",
                   "null": "内生变量外生（OLS 与 2SLS 无系统差异）"}
        else:
            pnames = list(dwh_fit.params.index)
            R = np.zeros((len(vnames), len(pnames)))
            for j, nm in enumerate(vnames):
                R[j, pnames.index(nm)] = 1.0
            ft = dwh_fit.f_test(R)
            dwh = {"stat": float(np.squeeze(ft.fvalue)), "df": len(vnames), "p": float(np.squeeze(ft.pvalue)),
                   "type": "F (HC1 regression-based Wu-Hausman)",
                   "null": "内生变量外生（OLS 与 2SLS 无系统差异）"}
        dwh["reject_exogeneity_at_5pct"] = bool(dwh["p"] < 0.05)
        if dwh["p"] >= 0.05:
            warnings.append("内生性检验未拒绝外生性（p>=0.05）：但 OLS 与 2SLS 接近不能证明变量外生，"
                            "尤其在使用弱工具或检验功效低时；应结合理论判断")
    except Exception as e:
        warnings.append(f"内生性检验失败：{e}")

    # ---- 过度识别检验（Sargan） ----
    overid = None
    q_ov = len(instruments) - len(endog)
    if q_ov > 0:
        try:
            u = np.asarray(res.resids).reshape(-1)
            Xu = pd.concat([Ex, Iv], axis=1)
            aux = sm.OLS(u, Xu).fit()
            sargan = float(len(df) * aux.rsquared)
            sp = float(stats.chi2.sf(max(sargan, 0), q_ov))
            overid = {"sargan_stat": sargan, "df": q_ov, "p": sp,
                      "note": "Sargan 检验假设同方差；异方差下应参考 Hansen J 统计量",
                      "null": "所有工具变量外生（过度识别约束成立）"}
            if sp < 0.05:
                warnings.append(f"过度识别检验拒绝原假设（Sargan p={sp:.4f}）：至少部分工具变量不满足外生性，"
                                "排除性约束可能不成立")
        except Exception as e:
            warnings.append(f"过度识别检验失败：{e}")
    else:
        overid = {"note": "恰好识别（工具数=内生变量数），无法检验排除性约束；只能依赖理论论证"}

    # ---- 弱工具稳健推断：LIML 与 Anderson-Rubin 置信区间（单内生变量） ----
    weak_robust = None
    if len(endog) == 1:
        try:
            e0 = endog[0]
            liml_info = None
            try:
                from linearmodels.iv import IVLIML
                liml_mod = IVLIML(Y, Ex, En, Iv)
                liml_fit = liml_mod.fit(cov_type="clustered", clusters=df[cluster]) if cov == "clustered" \
                    else liml_mod.fit(cov_type=cov)
                liml_info = {"coef": float(liml_fit.params[e0]), "se": float(liml_fit.std_errors[e0]),
                             "t": float(liml_fit.tstats[e0]), "p": float(liml_fit.pvalues[e0]),
                             "kappa": float(getattr(liml_fit, "kappa", float("nan")))}
            except Exception as e:  # noqa: BLE001
                liml_info = {"error": str(e)}
            yv = Y.values.astype(float)
            xv = En[e0].values.astype(float)
            Xz = np.column_stack([Ex.values.astype(float), Iv.values.astype(float)])
            q_iv = len(instruments)
            crit = float(stats.chi2.ppf(0.95, q_iv))

            def _ar_wald(b0, robust):
                u = yv - b0 * xv
                fit = sm.OLS(u, Xz).fit(cov_type="HC1") if robust else sm.OLS(u, Xz).fit()
                b = fit.params[-q_iv:]
                V = fit.cov_params()[-q_iv:, -q_iv:]
                return float(b @ np.linalg.pinv(V) @ b)

            b2s = float(res.params[e0])
            half = max(20.0 * float(res.std_errors[e0]), 5.0)
            grid = np.linspace(b2s - half, b2s + half, 2001)

            def _ci(robust):
                stats_g = np.array([_ar_wald(float(b0), robust) for b0 in grid])
                inside = grid[stats_g <= crit]
                if len(inside) == 0:
                    return None
                return [round(float(inside.min()), 4), round(float(inside.max()), 4)]

            ci_class = _ci(False)
            ci_rob = _ci(True)
            weak_robust = {
                "note": ("AR(β0) 统计量 = 将 (y−β0·x) 对 [常数, 外生控制, 工具] 回归后工具联合 Wald 统计量（~χ²(q)），"
                         "置信区间由网格反演得到；经典（同方差）AR 区间为主口径，HC1 稳健 AR 区间作附注。"
                         "恰好识别下 LIML 点估计应等于 2SLS（κ≈1）。"),
                "liml": liml_info,
                "ar_crit_chi2_95": crit,
                "ar_ci95_classical": ci_class,
                "ar_p_beta0_classical": round(float(stats.chi2.sf(_ar_wald(0.0, False), q_iv)), 4),
                "ar_p_beta_2sls_classical": round(float(stats.chi2.sf(_ar_wald(b2s, False), q_iv)), 4),
                "ar_ci95_robust_hc1": ci_rob,
                "ar_p_beta0_robust_hc1": round(float(stats.chi2.sf(_ar_wald(0.0, True), q_iv)), 4),
            }
            if ci_class is None:
                warnings.append("AR 置信区间网格内未找到接受域，可能需要扩大网格范围")
        except Exception as e:  # noqa: BLE001
            warnings.append(f"弱工具稳健推断（LIML/AR）计算失败：{e}")

    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "y": y, "endog": endog,
        "instruments": instruments, "exog": exog,
        "cov_type": ("clustered:" + str(cluster)) if cov == "clustered" else cov,
        "n": int(res.nobs), "n_dropped": int(dropped),
        "r2": float(res.rsquared),
        "coef_table": table,
        "first_stage": first_stage,
        "endogeneity_test": dwh,
        "overid_test": overid,
        "weak_iv_robust": weak_robust,
        "identifying_assumptions": "相关性（工具与内生变量相关，第一阶段可检验）与排除性约束"
                                   "（工具只通过内生变量影响 y，不能直接检验，需理论/制度论证）",
    }
    sec = [r for r in table if r["variable"] in endog]
    _wr_txt = ""
    if weak_robust:
        _ci = weak_robust.get("ar_ci95_classical")
        _lm = weak_robust.get("liml") or {}
        if _ci:
            _wr_txt += f"；AR 95%CI(经典)=[{_ci[0]}, {_ci[1]}]（p(β=0)={weak_robust.get('ar_p_beta0_classical')}）"
        if _lm.get("coef") is not None:
            _wr_txt += f"；LIML β={_lm['coef']:.4f}（κ={_lm.get('kappa', float('nan')):.4f}）"
    summary = (f"IV-2SLS（{y}，内生={endog}，工具={instruments}，N={data['n']}）："
               + _table_text(sec + [r for r in table if r["variable"] in exog])
               + "；第一阶段：" + "；".join(f"{f['endog']}: F={f['f_stat'] if f['f_stat'] is not None else 'NA'}"
                                          for f in first_stage)
               + (f"；DWH 内生性检验 p={dwh['p']:.4f}" if dwh else "")
               + (f"；Sargan p={overid['p']:.4f}" if overid and "p" in overid else "")
               + _wr_txt)
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="iv_2sls",
    description=("两阶段最小二乘（2SLS）。返回第二阶段系数表、第一阶段各内生变量的工具系数与偏 F 统计量（弱工具诊断）、"
                 "DWH 内生性检验、过度识别 Sargan 检验；单内生变量时另返回 weak_iv_robust："
                 "LIML 估计（κ）与 Anderson-Rubin 95% 置信区间（经典同方差主口径 + HC1 稳健附注）及其 p(β=0)。"),
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("y", "string", "被解释变量", required=True),
        Param("endog", "array", "内生解释变量数组", required=True),
        Param("instruments", "array", "排除性工具变量数组", required=True),
        Param("exog", "array", "外生控制变量数组（可选）"),
        Param("cluster", "string", "聚类变量列（可选，如 firm_id）"),
        Param("cov_type", "string", "标准误：robust / unadjusted / clustered", default="robust",
              enum=["robust", "unadjusted", "clustered"]),
    ],
    handler=_iv_2sls,
    tags=["econometrics"],
    output="{y,endog,instruments,exog,n,r2,coef_table,first_stage:[{endog,instruments,f_stat,f_p,f_robust_wald,weak_instrument}],endogeneity_test,endogeneity_test,overid_test}",
))


# ============================================================================
# 5. PSM
# ============================================================================
def _psm_match(ctx, path, treat, covariates, outcome=None, caliper=0.05, k=1,
               replace=False, seed=42):
    warnings = []
    covariates = _as_list(covariates)
    if not covariates:
        raise ToolError("invalid_args", "covariates 至少需要一个协变量", hint="例如 covariates=[\"size\",\"lev\",\"roa\"]")
    if k < 1:
        raise ToolError("invalid_args", "k 必须 >= 1")
    need = [treat] + covariates + ([outcome] if outcome else [])
    df, abs_path, dropped = _load_frame(ctx, path, need, warnings,
                                        numeric_cols=[treat] + covariates + ([outcome] if outcome else []))
    if dropped:
        warnings.append(f"因关键变量缺失剔除 {dropped} 行，有效样本 {len(df)} 行")
    t = pd.to_numeric(df[treat], errors="coerce")
    if t.isna().any() or not set(t.unique()).issubset({0, 1}):
        raise ToolError("data_error", f"{treat} 必须是 0/1 处理变量（当前取值 {sorted(t.dropna().unique())[:8]}）",
                        hint="把处理组设为 1、对照组设为 0")
    n_t, n_c = int((t == 1).sum()), int((t == 0).sum())
    if n_t < 5 or n_c < 5:
        raise ToolError("data_error", f"处理组 {n_t} 个、对照组 {n_c} 个，样本太少无法做 PSM")

    X = sm.add_constant(df[covariates].astype(float), has_constant="add")
    try:
        with _warnings.catch_warnings():
            _warnings.simplefilter("ignore")
            logit = sm.Logit(t.astype(float), X).fit(disp=0, maxiter=200)
    except Exception as e:
        raise ToolError("computation_error", f"倾向得分 Logit 估计失败：{e}",
                        hint="检查协变量是否存在完全分离/极端值，或先对连续变量缩尾")
    ps = pd.Series(np.asarray(logit.predict(X)), index=df.index)
    lr_stat = 2 * (logit.llf - logit.llnull)
    lr_p = float(stats.chi2.sf(max(lr_stat, 0), len(covariates)))
    data_pos = ps[t == 1]
    data_neg = ps[t == 0]

    # 共同支撑
    lo, hi = max(data_pos.min(), data_neg.min()), min(data_pos.max(), data_neg.max())
    in_support = (ps >= lo) & (ps <= hi)
    if in_support[t == 1].sum() < n_t:
        warnings.append(f"有 {n_t - int(in_support[t == 1].sum())} 个处理组样本落在共同支撑区间外，将被剔除")

    cal = float(caliper) if caliper and caliper > 0 else None
    treated_idx = df.index[t == 1].tolist()
    control_idx = df.index[t == 0].tolist()
    ps_arr = ps.to_dict()
    # 处理组按倾向得分从高到低匹配
    treated_sorted = sorted(treated_idx, key=lambda i: -ps_arr[i])
    available = set(control_idx)
    match_of = {}
    used_controls = []
    for ti in treated_sorted:
        if not (lo <= ps_arr[ti] <= hi):
            continue
        cands = [ci for ci in (control_idx if replace else available)
                 if lo <= ps_arr[ci] <= hi and (cal is None or abs(ps_arr[ci] - ps_arr[ti]) <= cal + 1e-12)]
        if not cands:
            continue
        cands.sort(key=lambda ci: (abs(ps_arr[ci] - ps_arr[ti]), ci))
        chosen = cands[:k] if replace else cands[:k]
        if not replace:
            if len(chosen) < k:
                # 不足 k 个时有多少用多少（至少 1 个）
                pass
            for ci in chosen:
                available.discard(ci)
        match_of[ti] = chosen
        used_controls.extend(chosen)
    n_matched = len(match_of)
    if n_matched == 0:
        raise ToolError("data_error", "没有处理组样本能匹配到对照组（caliper 过严或共同支撑为空）",
                        hint="放宽 caliper 或检查协变量分布；也可报告无共同支撑的结论")
    unmatched = n_t - n_matched
    if unmatched:
        warnings.append(f"有 {unmatched} 个处理组观测未匹配成功（caliper={cal}，共同支撑=[{lo:.4f},{hi:.4f}]）")

    # 平衡性检验
    def std_diff(a, b):
        if len(a) < 2 or len(b) < 2:
            return None
        va, vb = np.var(a, ddof=1), np.var(b, ddof=1)
        denom = np.sqrt((va + vb) / 2.0)
        return float((np.mean(a) - np.mean(b)) / denom) if denom > 0 else None

    matched_t_idx = list(match_of.keys())
    matched_c_idx = [ci for cis in match_of.values() for ci in cis]
    balance = []
    for cov in covariates:
        all_t = df.loc[t == 1, cov].astype(float).values
        all_c = df.loc[t == 0, cov].astype(float).values
        mt = df.loc[matched_t_idx, cov].astype(float).values
        mc = df.loc[matched_c_idx, cov].astype(float).values
        sd_before = std_diff(all_t, all_c)
        sd_after = std_diff(mt, mc)
        balance.append(to_jsonable({
            "covariate": cov,
            "mean_treated_all": float(np.mean(all_t)), "mean_control_all": float(np.mean(all_c)),
            "std_diff_before": sd_before,
            "mean_treated_matched": float(np.mean(mt)) if len(mt) else None,
            "mean_control_matched": float(np.mean(mc)) if len(mc) else None,
            "std_diff_after": sd_after,
            "balanced_after": bool(sd_after is not None and abs(sd_after) <= 0.1),
        }))
    bad_balance = [b["covariate"] for b in balance if b["std_diff_after"] is not None and abs(b["std_diff_after"]) > 0.1]
    if bad_balance:
        warnings.append(f"匹配后仍有协变量标准化均值差 |SMD|>0.1：{bad_balance}，平衡性不足，ATT 估计可信度下降")

    att = att_se = att_t = att_p = None
    if outcome:
        yv = df[outcome].astype(float)
        diffs = []
        for ti, cis in match_of.items():
            if not cis:
                continue
            diffs.append(float(yv.loc[ti] - np.mean(yv.loc[cis].values)))
        if diffs:
            d = np.asarray(diffs)
            att = float(d.mean())
            att_se = float(d.std(ddof=1) / np.sqrt(len(d))) if len(d) >= 2 else None
            if att_se and att_se > 0:
                att_t = att / att_se
                att_p = float(2 * stats.t.sf(abs(att_t), len(d) - 1))
    ps_summary = {
        "treated": {"n": n_t, "mean": float(data_pos.mean()), "min": float(data_pos.min()), "max": float(data_pos.max())},
        "control": {"n": n_c, "mean": float(data_neg.mean()), "min": float(data_neg.min()), "max": float(data_neg.max())},
    }
    pairs_preview = [{"treated_ps": round(float(ps_arr[ti]), 4),
                      "control_ps": round(float(ps_arr[cis[0]]), 4) if cis else None}
                     for ti, cis in list(match_of.items())[:8]]
    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "treat": treat, "covariates": covariates,
        "outcome": outcome, "caliper": cal, "k": k, "replace": bool(replace),
        "ps_model": {"type": "logit", "pseudo_r2": float(1 - logit.llf / logit.llnull) if logit.llnull else None,
                     "lr_stat": float(lr_stat), "lr_p": lr_p,
                     "coef_table": _statsmodels_table(logit)},
        "n_treated_total": n_t, "n_control_total": n_c,
        "n_matched_treated": n_matched, "n_unmatched_treated": unmatched,
        "n_controls_used": len(set(used_controls)),
        "common_support": [float(lo), float(hi)],
        "ps_summary": ps_summary,
        "balance": balance,
        "att": att, "att_se": att_se, "att_t": att_t, "att_p": att_p,
        "se_method": "匹配后配对差值均值 t 检验（未计入倾向得分估计不确定性）" if att is not None else None,
        "pairs_preview": pairs_preview,
    }
    summary = (f"PSM（treat={treat}，协变量={covariates}，caliper={cal}，k={k}，有放回={bool(replace)}）："
               f"处理组 {n_t}，对照组 {n_c}，成功匹配处理组 {n_matched}，未匹配 {unmatched}；"
               + (f"ATT={att:.4f}（se={att_se:.4f}，t={att_t:.3f}，p={att_p:.4f}）" if att is not None
                  else "未提供 outcome，只做匹配与平衡性检验")
               + (f"；匹配后 |SMD|>0.1 的协变量：{bad_balance}" if bad_balance else "；匹配后各协变量 |SMD|<=0.1"))
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="psm_match",
    description=("倾向得分匹配（PSM）：Logit 估计倾向得分，按卡尺最近邻匹配（可 k 近邻、有/无放回），"
                 "返回共同支撑、匹配前后平衡性（标准化均值差 SMD）、匹配成功数；若给出 outcome 则返回 ATT 及检验。"),
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("treat", "string", "处理变量（0/1）", required=True),
        Param("covariates", "array", "匹配协变量数组", required=True),
        Param("outcome", "string", "结果变量（可选；提供则估计 ATT）"),
        Param("caliper", "number", "卡尺（倾向得分距离上限，默认 0.05；<=0 表示不限）", default=0.05),
        Param("k", "integer", "最近邻个数", default=1),
        Param("replace", "boolean", "对照组是否可重复使用", default=False),
    ],
    handler=_psm_match,
    tags=["econometrics"],
    output="{n_treated_total,n_control_total,n_matched_treated,n_unmatched_treated,common_support,balance:[{covariate,std_diff_before,std_diff_after,balanced_after}],att,att_se,att_t,att_p,ps_model,pairs_preview}",
))
