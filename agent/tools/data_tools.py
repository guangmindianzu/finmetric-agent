# -*- coding: utf-8 -*-
"""数据类工具：文件发现、数据体检、描述统计、数据合并、指标构造、相关系数。"""
import os

import numpy as np
import pandas as pd

from ..utils import (ensure_dir, fmt_num, resolve_input_path, safe_relpath,
                     sanitize_name, to_jsonable)
from . import Param, ToolError, ToolSpec, register

_CACHE = {}


# ----------------------------------------------------------------------------
# 基础读取
# ----------------------------------------------------------------------------
def read_table(abs_path, sheet=None, nrows=None):
    """读取 csv / xlsx / dta，自动尝试常见编码，并按 (路径, mtime) 缓存。"""
    if not os.path.exists(abs_path):
        raise FileNotFoundError(f"找不到文件：{abs_path}")
    st = os.stat(abs_path)
    key = (abs_path, st.st_mtime_ns, sheet, nrows)
    if key in _CACHE:
        return _CACHE[key].copy()
    ext = os.path.splitext(abs_path)[1].lower()
    if ext in (".xlsx", ".xls", ".xlsm"):
        df = pd.read_excel(abs_path, sheet_name=sheet if sheet is not None else 0, nrows=nrows)
    elif ext == ".dta":
        df = pd.read_stata(abs_path)
        if nrows:
            df = df.head(nrows)
    elif ext in (".parquet",):
        df = pd.read_parquet(abs_path)
        if nrows:
            df = df.head(nrows)
    else:
        last_err = None
        for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030", "latin1"):
            try:
                df = pd.read_csv(abs_path, encoding=enc, nrows=nrows)
                break
            except UnicodeDecodeError as e:
                last_err = e
            except Exception as e:  # 分隔符等错误直接抛出
                last_err = e
                break
        else:
            raise ToolError("data_error", f"无法读取 CSV（编码尝试失败）：{last_err}",
                            hint="确认文件是标准 CSV（逗号分隔），或另存为 UTF-8")
        if "df" not in locals():
            raise ToolError("data_error", f"无法读取文件：{last_err}")
    df.columns = [str(c).strip() for c in df.columns]
    if len(_CACHE) > 12:
        _CACHE.clear()
    _CACHE[key] = df.copy()
    return df


def load_df(ctx, path, sheet=None, nrows=None):
    abs_path = resolve_input_path(path, ctx.workspace)
    try:
        df = read_table(abs_path, sheet=sheet, nrows=nrows)
    except ToolError:
        raise
    except Exception as e:
        raise ToolError("data_error", f"读取 {path} 失败：{type(e).__name__}: {e}",
                        hint="支持 csv / xlsx / dta；检查表头、编码与工作表名")
    return df, abs_path


def _dtype_kind(s):
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        return "numeric"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "datetime"
    return "categorical"


def _note_dictionary(ctx, path, df, source="input"):
    if getattr(ctx, "memory", None) is not None:
        ctx.memory.note_dataset(path, df, source=source)


def _require_columns(df, cols, label="数据"):
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ToolError("invalid_args", f"{label}中不存在列：{missing}",
                        hint=f"可用列：{list(df.columns)}")


# ----------------------------------------------------------------------------
# list_files
# ----------------------------------------------------------------------------
def _list_files(ctx):
    ws = ctx.workspace
    rows = []
    for base, dirs, files in os.walk(ws):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".ipynb_checkpoints")]
        rel_base = os.path.relpath(base, ws)
        depth = 0 if rel_base == "." else rel_base.count(os.sep) + 1
        if depth > 2:
            dirs[:] = []
        for fn in files:
            p = os.path.join(base, fn)
            try:
                st = os.stat(p)
            except OSError:
                continue
            rel = os.path.relpath(p, ws).replace("\\", "/")
            rows.append({"path": rel, "size_kb": round(st.st_size / 1024, 1),
                         "modified": pd.Timestamp(st.st_mtime, unit="s").strftime("%Y-%m-%d %H:%M")})
    rows.sort(key=lambda r: r["path"])
    rows = rows[:150]
    data_files = [r["path"] for r in rows
                  if r["path"].lower().endswith((".csv", ".xlsx", ".xls", ".dta", ".parquet"))]
    return {"ok": True, "data": {"files": rows, "data_files": data_files},
            "summary": f"工作目录共 {len(rows)} 个文件，其中数据文件 {len(data_files)} 个：{data_files[:20]}"}


register(ToolSpec(
    name="list_files",
    description="列出当前工作目录中的文件（含数据文件列表），用于确认可用数据文件名。",
    params=[],
    handler=_list_files,
    tags=["data"],
    output="{files:[{path,size_kb,modified}], data_files:[str]}",
))


# ----------------------------------------------------------------------------
# inspect_data
# ----------------------------------------------------------------------------
def _inspect_data(ctx, path, nrows=5, sheet=None):
    df, abs_path = load_df(ctx, path, sheet=sheet)
    cols = []
    for c in df.columns:
        s = df[c]
        nn = int(s.notna().sum())
        missing = int(s.isna().sum())
        uniq = int(s.nunique(dropna=True))
        sample = s.dropna().drop_duplicates().head(3).tolist()
        cols.append({
            "name": str(c),
            "dtype": str(s.dtype),
            "kind": _dtype_kind(s),
            "non_null": nn,
            "missing": missing,
            "missing_rate": round(missing / max(len(df), 1), 4),
            "nunique": uniq,
            "sample_values": to_jsonable(sample),
        })
    dup_rows = int(df.duplicated().sum())
    warnings = []
    if dup_rows:
        warnings.append(f"存在 {dup_rows} 行完全重复的记录，做样本筛选前需确认是否应去重")
    high_missing = [c["name"] for c in cols if c["missing_rate"] >= 0.2]
    if high_missing:
        warnings.append(f"缺失率>=20% 的列：{high_missing}，使用前需确认缺失机制与处理方式")
    if df.columns.duplicated().any():
        warnings.append("列名存在重复：" + str(df.columns[df.columns.duplicated()].tolist()))
    head = to_jsonable(df.head(int(nrows)).to_dict(orient="records"))
    rel = safe_relpath(abs_path, ctx.workspace)
    _note_dictionary(ctx, rel, df, source="inspect")
    data = {
        "path": rel, "sheet": sheet, "shape": [int(df.shape[0]), int(df.shape[1])],
        "columns": cols, "duplicate_rows": dup_rows, "head": head,
    }
    summary = (f"{rel}: {df.shape[0]} 行 × {df.shape[1]} 列；列类型: "
               + ", ".join(f"{c['name']}({c['kind']})" for c in cols))
    return {"ok": True, "data": data, "summary": summary, "warnings": warnings, "artifacts": []}


register(ToolSpec(
    name="inspect_data",
    description="数据体检：读取数据文件，返回行列数、每列类型/缺失/唯一值/样例、重复行数。后续分析前应先调用。",
    params=[
        Param("path", "string", "数据文件路径（相对工作目录，如 demo/did_demo.csv）", required=True),
        Param("nrows", "integer", "预览行数", default=5),
        Param("sheet", "string", "Excel 工作表名（可选，默认第一个）"),
    ],
    handler=_inspect_data,
    tags=["data"],
    output="{path, shape:[n,k], columns:[{name,dtype,kind,non_null,missing,missing_rate,nunique,sample_values}], duplicate_rows, head:[record]}",
))


# ----------------------------------------------------------------------------
# describe
# ----------------------------------------------------------------------------
def _stat_row(var, s, group=None):
    s = pd.to_numeric(s, errors="coerce")
    nn = s.dropna()
    row = {
        "variable": var,
        "n": int(nn.count()),
        "missing": int(s.isna().sum()),
        "mean": nn.mean() if len(nn) else None,
        "sd": nn.std(ddof=1) if len(nn) >= 2 else None,
        "min": nn.min() if len(nn) else None,
        "p25": nn.quantile(0.25) if len(nn) else None,
        "median": nn.median() if len(nn) else None,
        "p75": nn.quantile(0.75) if len(nn) else None,
        "max": nn.max() if len(nn) else None,
        "skew": nn.skew() if len(nn) >= 3 else None,
        "kurtosis": nn.kurt() if len(nn) >= 4 else None,
    }
    if group is not None:
        row = {"group": to_jsonable(group), **row}
    return to_jsonable(row)


def _describe(ctx, path, columns=None, by=None, sheet=None):
    df, abs_path = load_df(ctx, path, sheet=sheet)
    if columns:
        if isinstance(columns, str):
            columns = [columns]
        _require_columns(df, columns)
        num_cols = [c for c in columns]
    else:
        num_cols = [c for c in df.columns if _dtype_kind(df[c]) == "numeric"]
    if not num_cols:
        raise ToolError("data_error", "没有可做描述统计的数值列",
                        hint=f"请通过 columns 指定列；现有列：{list(df.columns)}")
    warnings = []
    records, frequencies = [], {}
    if by:
        _require_columns(df, [by])
        for c in num_cols:
            if _dtype_kind(df[c]) != "numeric":
                warnings.append(f"列 {c} 不是数值型，按数值强制转换（无法解析的记为缺失）")
        work = df.dropna(subset=[by])
        if len(work) < len(df):
            warnings.append(f"分组变量 {by} 有 {len(df) - len(work)} 行缺失，已从分组统计中剔除")
        sizes = work.groupby(by, dropna=True).size().to_dict()
        for g, sub in work.groupby(by, dropna=True, sort=True):
            for c in num_cols:
                records.append(_stat_row(c, sub[c], group=g))
        data = {"path": safe_relpath(abs_path, ctx.workspace), "by": by, "columns": num_cols,
                "group_sizes": to_jsonable(sizes), "records": records}
        # 分组均值摘要
        means = {}
        for r in records:
            means.setdefault(r["group"], {})[r["variable"]] = r["mean"]
        data["group_means"] = to_jsonable(means)
        summary = f"按 {by} 分组描述统计（列 {num_cols}），共 {len(records)} 行结果"
    else:
        for c in num_cols:
            if _dtype_kind(df[c]) == "numeric":
                records.append(_stat_row(c, df[c]))
            else:
                vc = df[c].value_counts(dropna=False).head(10)
                frequencies[c] = {"unique": int(df[c].nunique(dropna=True)),
                                  "top": to_jsonable([{"value": k, "count": int(v)} for k, v in vc.items()])}
                warnings.append(f"列 {c} 不是数值型，返回频数分布而非均值/标准差")
        data = {"path": safe_relpath(abs_path, ctx.workspace), "columns": num_cols,
                "records": records, "frequencies": frequencies}
        parts = []
        for r in records[:6]:
            parts.append(f"{r['variable']}: n={r['n']}, mean={fmt_num(r['mean'])}, sd={fmt_num(r['sd'])}, "
                         f"median={fmt_num(r['median'])}, min={fmt_num(r['min'])}, max={fmt_num(r['max'])}")
        summary = f"{len(df)} 行样本的描述统计；" + "；".join(parts)
    _note_dictionary(ctx, safe_relpath(abs_path, ctx.workspace), df, source="describe")
    return {"ok": True, "data": data, "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="describe",
    description="描述性统计：对数值列输出 n、缺失数、均值、样本标准差(ddof=1)、最小值、P25、中位数、P75、最大值、偏度；也可按分组变量(by)输出分组统计与组均值。",
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("columns", "array", "要统计的列名数组；默认全部数值列"),
        Param("by", "string", "分组变量（可选，如 treated、region）"),
        Param("sheet", "string", "Excel 工作表名（可选）"),
    ],
    handler=_describe,
    tags=["data"],
    output="{path, columns, records:[{variable,group?,n,missing,mean,sd,min,p25,median,p75,max,skew}], group_sizes?, group_means?, frequencies?}",
))


# ----------------------------------------------------------------------------
# correlation
# ----------------------------------------------------------------------------
def _correlation(ctx, path, columns=None, method="pearson"):
    df, abs_path = load_df(ctx, path)
    if columns:
        _require_columns(df, columns)
        cols = columns
    else:
        cols = [c for c in df.columns if _dtype_kind(df[c]) == "numeric"]
    if len(cols) < 2:
        raise ToolError("data_error", "至少需要两个数值列才能计算相关系数",
                        hint=f"可用数值列：{cols}")
    sub = df[cols].apply(pd.to_numeric, errors="coerce")
    corr = sub.corr(method=method)
    pairs = []
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            v = corr.iloc[i, j]
            if pd.notna(v):
                pairs.append({"a": cols[i], "b": cols[j], "corr": float(v)})
    pairs.sort(key=lambda x: abs(x["corr"]), reverse=True)
    data = {"path": safe_relpath(abs_path, ctx.workspace), "method": method,
            "columns": cols, "matrix": to_jsonable(corr.round(6).to_dict()),
            "top_pairs": to_jsonable([{**p, "corr": round(p["corr"], 4)} for p in pairs[:8]]),
            "n": int(len(sub))}
    summary = f"{method} 相关系数矩阵（{len(cols)} 列）；最强相关对：" + \
              "，".join(f"{p['a']}-{p['b']}={p['corr']:.3f}" for p in pairs[:3])
    return {"ok": True, "data": data, "summary": summary, "warnings": []}


register(ToolSpec(
    name="correlation",
    description="计算数值列之间的相关系数矩阵（pearson 或 spearman），并返回相关性最强的前几对变量。",
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("columns", "array", "参与计算的列名数组（默认全部数值列）"),
        Param("method", "string", "相关系数类型", default="pearson", enum=["pearson", "spearman"]),
    ],
    handler=_correlation,
    tags=["data"],
    output="{path, method, columns, matrix, top_pairs:[{a,b,corr}], n}",
))


# ----------------------------------------------------------------------------
# merge_data
# ----------------------------------------------------------------------------
def _key_series(df, on):
    if len(on) == 1:
        return df[on[0]].astype(str)
    return df[on].astype(str).agg("||".join, axis=1)


def _merge_data(ctx, left, right, on, how="inner", validate="none",
                suffixes=None, output=None, save=True):
    if isinstance(on, str):
        on = [on]
    if suffixes is None:
        suffixes = ["_x", "_y"]
    if len(suffixes) != 2:
        raise ToolError("invalid_args", "suffixes 必须是长度为 2 的数组", hint='例如 ["_left","_right"]')
    ldf, lpath = load_df(ctx, left)
    rdf, rpath = load_df(ctx, right)
    _require_columns(ldf, on, "左表")
    _require_columns(rdf, on, "右表")

    lk = _key_series(ldf, on)
    rk = _key_series(rdf, on)
    l_dup_mask = lk.duplicated(keep=False)
    r_dup_mask = rk.duplicated(keep=False)
    l_dup_keys = sorted(lk[l_dup_mask].unique().tolist())
    r_dup_keys = sorted(rk[r_dup_mask].unique().tolist())
    l_keyset, r_keyset = set(lk), set(rk)
    overlap = l_keyset & r_keyset
    diag = {
        "left_rows": int(len(ldf)), "right_rows": int(len(rdf)),
        "left_unique_keys": len(l_keyset), "right_unique_keys": len(r_keyset),
        "left_duplicate_keys": len(l_dup_keys), "right_duplicate_keys": len(r_dup_keys),
        "left_duplicate_keys_sample": l_dup_keys[:5], "right_duplicate_keys_sample": r_dup_keys[:5],
        "left_keys_with_multiple_rows": int((lk.value_counts() > 1).sum()),
        "right_keys_with_multiple_rows": int((rk.value_counts() > 1).sum()),
        "overlap_keys": len(overlap),
        "left_rows_matched": int(lk.isin(r_keyset).sum()),
        "right_rows_matched": int(rk.isin(l_keyset).sum()),
        "left_unmatched_rows": int((~lk.isin(r_keyset)).sum()),
        "right_unmatched_rows": int((~rk.isin(l_keyset)).sum()),
    }
    diag["left_match_rate"] = round(diag["left_rows_matched"] / max(len(ldf), 1), 4)
    diag["right_match_rate"] = round(diag["right_rows_matched"] / max(len(rdf), 1), 4)

    warnings = []
    # 键唯一性校验
    if validate == "1:1" and (diag["left_keys_with_multiple_rows"] or diag["right_keys_with_multiple_rows"]):
        return _merge_fail("1:1", diag, "1:1 要求两表键均唯一")
    if validate == "1:m" and diag["left_keys_with_multiple_rows"]:
        return _merge_fail("1:m", diag, "1:m 要求左表键唯一")
    if validate == "m:1" and diag["right_keys_with_multiple_rows"]:
        return _merge_fail("m:1", diag, "m:1 要求右表键唯一")
    if diag["left_keys_with_multiple_rows"]:
        warnings.append(f"左表有 {diag['left_keys_with_multiple_rows']} 个键对应多行（样本：{l_dup_keys[:3]}）")
    if diag["right_keys_with_multiple_rows"]:
        warnings.append(f"右表有 {diag['right_keys_with_multiple_rows']} 个键对应多行（样本：{r_dup_keys[:3]}）")
    if diag["left_unmatched_rows"]:
        warnings.append(f"左表有 {diag['left_unmatched_rows']} 行未匹配（匹配率 {diag['left_match_rate']:.2%}）")
    if diag["right_unmatched_rows"]:
        warnings.append(f"右表有 {diag['right_unmatched_rows']} 行未匹配（右表匹配率 {diag['right_match_rate']:.2%}）")

    merged = pd.merge(ldf, rdf, on=on, how=how, suffixes=tuple(suffixes), indicator="_merge_flag")
    fan_out = (how == "left" and len(merged) > len(ldf)) or \
              (how == "inner" and len(merged) > max(len(ldf), len(rdf))) or \
              (how == "right" and len(merged) > len(rdf))
    if fan_out:
        warnings.append(
            f"行数膨胀：左表 {len(ldf)} 行 + 右表 {len(rdf)} 行 → 合并后 {len(merged)} 行"
            f"（{'左' if how == 'left' else '内' if how == 'inner' else how}连接），"
            "疑似多对多连接导致样本被重复计数，请用 validate 或先去重")
    merge_counts = merged["_merge_flag"].value_counts().to_dict()
    merged = merged.drop(columns=["_merge_flag"])
    diag["merged_rows"] = int(len(merged))
    diag["merge_indicator_counts"] = to_jsonable({str(k): int(v) for k, v in merge_counts.items()})
    diag["fan_out"] = bool(fan_out)

    out_rel = None
    if save:
        stem_l = os.path.splitext(os.path.basename(lpath))[0]
        stem_r = os.path.splitext(os.path.basename(rpath))[0]
        fname = sanitize_name(output or f"merged_{stem_l}_{stem_r}", "merged") + ".csv"
        ensure_dir(ctx.derived_dir)
        out_abs = os.path.join(ctx.derived_dir, fname)
        merged.to_csv(out_abs, index=False, encoding="utf-8-sig")
        out_rel = safe_relpath(out_abs, ctx.workspace)
        if getattr(ctx, "memory", None) is not None:
            ctx.memory.note_dataset(out_rel, merged, source="merge")
            ctx.memory.note_intermediate("merged_dataset", out_rel, step=getattr(ctx, "current_step", None))

    data = {"left": safe_relpath(lpath, ctx.workspace), "right": safe_relpath(rpath, ctx.workspace),
            "on": on, "how": how, "validate": validate, "diagnostics": diag,
            "output_path": out_rel, "columns": [str(c) for c in merged.columns],
            "preview": to_jsonable(merged.head(5).to_dict(orient="records"))}
    summary = (f"{how} 合并（键 {on}）：{len(ldf)}+{len(rdf)} → {len(merged)} 行；"
               f"左表匹配率 {diag['left_match_rate']:.2%}，右表匹配率 {diag['right_match_rate']:.2%}；"
               f"左重复键 {diag['left_duplicate_keys']} 个，右重复键 {diag['right_duplicate_keys']} 个"
               + (f"；已保存到 {out_rel}" if out_rel else ""))
    return {"ok": True, "data": data, "summary": summary, "warnings": warnings,
            "artifacts": [out_rel] if out_rel else []}


def _merge_fail(expected, diag, msg):
    return {"ok": False, "error": {
        "type": "merge_validation_failed",
        "message": f"{msg}；实际键重复情况：左表 {diag['left_duplicate_keys']} 个重复键、右表 {diag['right_duplicate_keys']} 个重复键",
        "hint": "先检查重复键来源（去重/汇总/换键），再决定连接方式；不要直接用多对多合并放大样本",
        "details": {"expected_validate": expected, "diagnostics": diag},
    }}


register(ToolSpec(
    name="merge_data",
    description="按关键字段合并两张表，返回键唯一性诊断、左右匹配率、行数是否膨胀（fan-out），并保存合并结果供后续工具使用。",
    params=[
        Param("left", "string", "左表路径", required=True),
        Param("right", "string", "右表路径", required=True),
        Param("on", "array", "连接键列名数组，如 [\"firm_id\",\"year\"]", required=True),
        Param("how", "string", "连接方式", default="inner", enum=["inner", "left", "right", "outer"]),
        Param("validate", "string", "键唯一性要求：none/1:1/1:m/m:1", default="none",
              enum=["none", "1:1", "1:m", "m:1"]),
        Param("suffixes", "array", "重名列后缀", default=["_x", "_y"]),
        Param("output", "string", "输出文件名（不含扩展名，可选）"),
        Param("save", "boolean", "是否保存合并结果到 derived 目录", default=True),
    ],
    handler=_merge_data,
    tags=["data"],
    output="{left,right,on,how,diagnostics:{left_rows,right_rows,merged_rows,left_match_rate,right_match_rate,left_duplicate_keys,right_duplicate_keys,fan_out,...},output_path,columns,preview}",
))


# ----------------------------------------------------------------------------
# build_indicator
# ----------------------------------------------------------------------------
def _eval_expr(df, expr):
    env = {
        "__builtins__": {},
        "df": df, "np": np, "pd": pd,
        "abs": np.abs, "log": np.log, "ln": np.log, "sqrt": np.sqrt, "exp": np.exp,
        "where": np.where, "minimum": np.minimum, "maximum": np.maximum, "clip": np.clip,
        "sign": np.sign,
    }
    for c in df.columns:
        if isinstance(c, str) and c.isidentifier() and c not in env:
            env[c] = df[c]
    try:
        res = eval(str(expr), env, {})
    except Exception as e:
        raise ToolError("computation_error", f"表达式 `{expr}` 计算失败：{type(e).__name__}: {e}",
                        hint="用 df['列名'] 或列名引用变量，支持 np/pd/abs/log/sqrt/where；避免赋值语句")
    if isinstance(res, pd.DataFrame):
        raise ToolError("computation_error", f"表达式 `{expr}` 返回了 DataFrame，应返回一列",
                        hint="例如 df['profit'] / df['assets']")
    if np.isscalar(res):
        res = pd.Series(res, index=df.index)
    if not isinstance(res, pd.Series):
        res = pd.Series(res, index=df.index)
    return res


def _build_indicator(ctx, path, output, indicators, filters=None, winsorize=None, lags=None, save=True):
    if not isinstance(indicators, list) or not indicators:
        raise ToolError("invalid_args", "indicators 必须是非空数组，如 [{\"name\":\"roa\",\"expr\":\"df['ni']/df['assets']\"}]",
                        hint="每项包含 name 与 expr")
    df, abs_path = load_df(ctx, path)
    warnings = []

    def ident(name, label):
        name = str(name)
        if not name or not all(ch.isalnum() or ch in "_." for ch in name) or name[0].isdigit():
            raise ToolError("invalid_args", f"{label} 不是合法列名：{name!r}", hint="使用字母/数字/下划线，且不以数字开头")
        return name

    for it in indicators:
        if not isinstance(it, dict) or "name" not in it or "expr" not in it:
            raise ToolError("invalid_args", "indicators 每项必须是 {\"name\":..., \"expr\":...} 对象",
                            hint="例如 [{\"name\":\"roa\",\"expr\":\"df['ni']/df['assets']\"}]")
        ident(it["name"], "指标名")
        if it["name"] in df.columns:
            warnings.append(f"指标 {it['name']} 覆盖了原有同名列")

    work = df.copy()
    if filters:
        try:
            work = work.query(str(filters))
        except Exception as e:
            raise ToolError("invalid_args", f"filters 筛选失败：{e}",
                            hint="使用 pandas query 语法，如 \"year >= 2015 and y.notna()\"")
        if len(work) == 0:
            raise ToolError("data_error", f"筛选条件 `{filters}` 后没有剩余样本",
                            hint="检查条件与列名")

    new_cols = []
    # 1) 滞后项
    for lg in (lags or []):
        if not isinstance(lg, dict) or "column" not in lg:
            raise ToolError("invalid_args", "lags 每项需要 column，另可选 name/by/order_by/periods",
                            hint='例：{"column":"roa","by":"firm_id","order_by":"year","periods":1}')
        col = lg["column"]
        _require_columns(work, [col], "当前数据")
        periods = int(lg.get("periods", 1))
        name = ident(lg.get("name") or f"{col}_lag{periods}", "滞后变量名")
        if lg.get("order_by"):
            _require_columns(work, [lg["order_by"]], "当前数据")
            work = work.sort_values([lg["by"], lg["order_by"]] if lg.get("by") else [lg["order_by"]])
        if lg.get("by"):
            _require_columns(work, [lg["by"]], "当前数据")
            work[name] = work.groupby(lg["by"], dropna=False)[col].shift(periods)
        else:
            work[name] = work[col].shift(periods)
        new_cols.append(name)

    # 2) 指标表达式
    for it in indicators:
        work[it["name"]] = _eval_expr(work, it["expr"])
        new_cols.append(it["name"])

    # 3) 缩尾
    clip_counts = {}
    if winsorize:
        if not isinstance(winsorize, dict):
            raise ToolError("invalid_args", "winsorize 需为对象，如 {\"columns\":[\"roa\"],\"lower\":0.01,\"upper\":0.99}",
                            hint="lower/upper 为分位数（0~0.5 / 0.5~1）")
        wcols = winsorize.get("columns") or new_cols
        lower = float(winsorize.get("lower", 0.01))
        upper = float(winsorize.get("upper", 0.99))
        by = winsorize.get("by")
        if not (0 <= lower < 0.5 and 0.5 < upper <= 1):
            raise ToolError("invalid_args", "winsorize 的 lower 应在 [0,0.5)，upper 应在 (0.5,1]",
                            hint='例如 lower=0.01, upper=0.99')
        _require_columns(work, wcols, "当前数据")
        if by:
            _require_columns(work, [by], "当前数据")
        for c in wcols:
            s = pd.to_numeric(work[c], errors="coerce")
            if by:
                lo = s.groupby(work[by]).transform(lambda x: x.quantile(lower))
                hi = s.groupby(work[by]).transform(lambda x: x.quantile(upper))
            else:
                lo = s.quantile(lower)
                hi = s.quantile(upper)
            clipped = ((s < lo) | (s > hi)).sum()
            clip_counts[c] = int(clipped)
            work[c] = s.clip(lower=lo, upper=hi)
        if sum(clip_counts.values()):
            warnings.append(f"缩尾处理：{clip_counts}")

    stat_cols = new_cols
    stats = []
    for c in stat_cols:
        s = work[c]
        if _dtype_kind(s) == "numeric":
            stats.append(to_jsonable({
                "name": c, "n": int(s.notna().sum()), "missing": int(s.isna().sum()),
                "mean": s.mean(), "sd": s.std(ddof=1) if s.notna().sum() >= 2 else None,
                "min": s.min(), "p25": s.quantile(0.25), "median": s.median(),
                "p75": s.quantile(0.75), "max": s.max(),
            }))
        else:
            stats.append({"name": c, "n": int(s.notna().sum()), "missing": int(s.isna().sum()),
                          "kind": _dtype_kind(s)})
    for st_ in stats:
        if st_.get("n", 0) == 0:
            warnings.append(f"新列 {st_['name']} 全部为缺失，请检查表达式")

    out_rel = None
    if save:
        fname = sanitize_name(output, "indicator") + ("" if str(output).lower().endswith(".csv") else ".csv")
        ensure_dir(ctx.derived_dir)
        out_abs = os.path.join(ctx.derived_dir, fname)
        work.to_csv(out_abs, index=False, encoding="utf-8-sig")
        out_rel = safe_relpath(out_abs, ctx.workspace)
        if getattr(ctx, "memory", None) is not None:
            ctx.memory.note_dataset(out_rel, work, source="indicator")
            ctx.memory.note_intermediate(f"indicator:{output}", out_rel, step=getattr(ctx, "current_step", None))

    data = {"path": safe_relpath(abs_path, ctx.workspace), "output_path": out_rel,
            "n_rows": int(len(work)), "n_rows_input": int(len(df)),
            "new_columns": new_cols, "column_stats": stats, "clip_counts": clip_counts,
            "columns": [str(c) for c in work.columns],
            "preview": to_jsonable(work.head(5).to_dict(orient="records"))}
    summary = (f"已构造指标 {new_cols}（{len(work)} 行，原 {len(df)} 行）"
               + (f"，保存到 {out_rel}" if out_rel else ""))
    return {"ok": True, "data": data, "summary": summary, "warnings": warnings,
            "artifacts": [out_rel] if out_rel else []}


register(ToolSpec(
    name="build_indicator",
    description="构造新指标并保存为派生数据。支持表达式计算（df['a']/df['b']）、条件筛选、分组滞后项(lags)、缩尾(winsorize)，并返回新列描述统计。执行顺序：filters→lags→indicators→winsorize。",
    params=[
        Param("path", "string", "输入数据路径", required=True),
        Param("output", "string", "输出文件名（不含路径，自动保存到本次运行的 derived 目录）", required=True),
        Param("indicators", "array", "新指标数组：[{\"name\":\"roa\",\"expr\":\"df['ni']/df['assets']\"}]", required=True),
        Param("filters", "string", "样本筛选条件（pandas query 语法，可选）"),
        Param("winsorize", "object", "缩尾设置 {columns?,lower?,upper?,by?}，可选"),
        Param("lags", "array", "滞后项数组 [{column,by?,order_by?,periods?,name?}]，可选"),
        Param("save", "boolean", "是否保存结果", default=True),
    ],
    handler=_build_indicator,
    tags=["data"],
    output="{path,output_path,n_rows,n_rows_input,new_columns,column_stats:[{name,n,missing,mean,sd,min,p25,median,p75,max}],clip_counts,columns,preview}",
))
