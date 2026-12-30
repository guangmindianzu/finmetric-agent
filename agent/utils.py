# -*- coding: utf-8 -*-
"""通用工具：JSON 安全转换、路径解析、数值索引、文本截断。"""
import math
import os
import re
from datetime import datetime

import numpy as np


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def to_jsonable(obj, _depth=0):
    """把 numpy / pandas / NaN 等递归转换成可 JSON 序列化的结构。"""
    if _depth > 12:
        return str(obj)
    if obj is None or isinstance(obj, (bool, str, int)):
        return obj
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        v = float(obj)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(obj, np.ndarray):
        return [to_jsonable(x, _depth + 1) for x in obj.tolist()]
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v, _depth + 1) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(x, _depth + 1) for x in obj]
    # pandas 标量 / Timestamp
    try:
        import pandas as pd
        if obj is pd.NaT:
            return None
        if isinstance(obj, pd.Timestamp):
            return obj.isoformat()
        if hasattr(obj, "item"):
            return to_jsonable(obj.item(), _depth + 1)
        if hasattr(obj, "tolist"):
            return to_jsonable(obj.tolist(), _depth + 1)
    except Exception:
        pass
    return str(obj)


def fmt_num(x, digits=4):
    """把数字格式化成紧凑文本；非数字原样返回。"""
    if isinstance(x, bool) or x is None:
        return str(x)
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    if isinstance(x, (float, np.floating)):
        v = float(x)
        if math.isnan(v) or math.isinf(v):
            return "NA"
        if v == 0:
            return "0"
        av = abs(v)
        if av >= 1000:
            return f"{v:,.2f}"
        if av >= 1:
            return f"{v:.{digits}f}".rstrip("0").rstrip(".")
        return f"{v:.{max(digits, 4)}g}"
    return str(x)


def truncate(text, limit, suffix="\n…（内容过长已截断）"):
    text = str(text)
    if limit and len(text) > limit:
        return text[:limit] + suffix
    return text


def safe_float(s):
    try:
        return float(s)
    except Exception:
        return None


_NUM_RE = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][-+]?\d+)?")


def extract_numbers(text):
    """从文本中提取数字（用于最终答案的数值落地检查）。"""
    out = []
    for m in _NUM_RE.finditer(str(text)):
        s = m.group(0).replace(",", "")
        try:
            out.append(float(s))
        except ValueError:
            pass
    return out


def numbers_match(a, b, rel=1e-4, abs_tol=1e-6):
    a, b = float(a), float(b)
    return abs(a - b) <= max(abs_tol, rel * max(abs(a), abs(b)))


def collect_numbers(obj, path="", out=None, min_abs=0.0):
    """递归收集工具结果中的所有数字，返回 [(value, json_path)]。"""
    if out is None:
        out = []
    if isinstance(obj, bool) or obj is None or isinstance(obj, str):
        return out
    if isinstance(obj, (int, float)):
        if abs(float(obj)) >= min_abs:
            out.append((float(obj), path))
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            collect_numbers(v, f"{path}.{k}" if path else str(k), out, min_abs)
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            collect_numbers(v, f"{path}[{i}]", out, min_abs)
    return out


def resolve_input_path(path, workspace):
    """把相对路径解析到 workspace 目录下；也允许绝对路径。"""
    if isinstance(path, (list, tuple)):
        path = path[0] if path else ""
    p = str(path or "").strip().strip('"').strip("'")
    if not p:
        raise FileNotFoundError("未提供文件路径")
    if os.path.isabs(p):
        cand = p
    else:
        cand = os.path.join(workspace, p)
        if not os.path.exists(cand):
            alt = os.path.join(workspace, "workspace", p)
            if os.path.exists(alt):
                cand = alt
    if not os.path.exists(cand):
        raise FileNotFoundError(f"找不到文件：{path}（工作目录：{workspace}）")
    return os.path.abspath(cand)


def safe_relpath(path, workspace):
    p = os.path.abspath(path)
    ws = os.path.abspath(workspace)
    try:
        if os.path.commonpath([p, ws]) == ws:
            return os.path.relpath(p, ws).replace("\\", "/")
    except ValueError:
        pass
    return p


def sanitize_name(name, default="output"):
    name = re.sub(r"[^\w\-\.\u4e00-\u9fff]+", "_", str(name or default)).strip("._")
    return name[:80] or default


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path
