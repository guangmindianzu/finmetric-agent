# -*- coding: utf-8 -*-
"""工具契约层：集中注册、参数校验、统一返回结构与错误分类。

设计原则（对应老师说的「工具契约」）：
- 每个工具都有显式 schema：参数名、类型、是否必填、默认值、枚举值。
- 返回值统一为 {ok, data, summary, warnings, artifacts} 或 {ok: false, error}。
- 参数不合法时返回 invalid_args 并给出可用参数列表，模型可据此自我修正。
"""
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional


class ToolError(Exception):
    def __init__(self, type_: str, message: str, hint: str = "", details: Any = None):
        super().__init__(message)
        self.type = type_
        self.message = message
        self.hint = hint
        self.details = details

    def to_dict(self):
        d = {"type": self.type, "message": self.message}
        if self.hint:
            d["hint"] = self.hint
        if self.details is not None:
            d["details"] = self.details
        return d


@dataclass
class Param:
    name: str
    type: str                      # string | integer | number | boolean | array | object | any
    desc: str = ""
    required: bool = False
    default: Any = None
    enum: Optional[List[Any]] = None


@dataclass
class ToolSpec:
    name: str
    description: str
    params: List[Param]
    handler: Callable
    tags: List[str] = field(default_factory=list)
    output: str = ""


REGISTRY: Dict[str, ToolSpec] = {}


def register(spec: ToolSpec):
    REGISTRY[spec.name] = spec
    return spec


def get_spec(name):
    return REGISTRY.get(name)


def list_tools():
    return list(REGISTRY.values())


def signature_text(spec: ToolSpec) -> str:
    parts = []
    for p in spec.params:
        t = p.type
        if p.enum:
            t = "|".join(str(x) for x in p.enum)
        token = f"{p.name}: {t}"
        if not p.required:
            token += "?"
            if p.default is not None:
                token += f"={p.default!r}"
        parts.append(token)
    return f"{spec.name}({', '.join(parts)})"


def _coerce(value, p: Param):
    t = p.type
    if value is None:
        return None
    if t == "any":
        return value
    if t == "string":
        if isinstance(value, (dict, list)):
            raise ValueError(f"参数 {p.name} 需要字符串，收到 {type(value).__name__}")
        return str(value)
    if t == "integer":
        if isinstance(value, bool):
            raise ValueError(f"参数 {p.name} 需要整数，收到布尔值")
        if isinstance(value, str):
            value = value.strip()
        try:
            f = float(value)
        except Exception:
            raise ValueError(f"参数 {p.name} 需要整数，收到 {value!r}")
        if abs(f - round(f)) > 1e-9:
            raise ValueError(f"参数 {p.name} 需要整数，收到 {value!r}")
        return int(round(f))
    if t == "number":
        if isinstance(value, bool):
            raise ValueError(f"参数 {p.name} 需要数字，收到布尔值")
        try:
            return float(value)
        except Exception:
            raise ValueError(f"参数 {p.name} 需要数字，收到 {value!r}")
    if t == "boolean":
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            low = value.strip().lower()
            if low in ("true", "1", "yes", "y"):
                return True
            if low in ("false", "0", "no", "n"):
                return False
        raise ValueError(f"参数 {p.name} 需要布尔值，收到 {value!r}")
    if t == "array":
        if isinstance(value, (list, tuple)):
            return list(value)
        raise ValueError(f"参数 {p.name} 需要数组，收到 {type(value).__name__}")
    if t == "object":
        if isinstance(value, dict):
            return value
        raise ValueError(f"参数 {p.name} 需要对象，收到 {type(value).__name__}")
    return value


def validate_args(spec: ToolSpec, args) -> Dict[str, Any]:
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ToolError("invalid_args", f"args 必须是 JSON 对象，收到 {type(args).__name__}",
                        hint="例如 {\"path\": \"demo/a.csv\"}")
    names = {p.name for p in spec.params}
    unknown = [k for k in args if k not in names]
    if unknown:
        raise ToolError(
            "invalid_args",
            f"未知参数：{unknown}；{spec.name} 只接受 {sorted(names)}",
            hint=f"正确签名：{signature_text(spec)}",
        )
    out = {}
    for p in spec.params:
        if p.name in args and args[p.name] is not None:
            try:
                v = _coerce(args[p.name], p)
            except ValueError as e:
                raise ToolError("invalid_args", str(e), hint=f"正确签名：{signature_text(spec)}")
            if p.enum is not None and v not in p.enum:
                raise ToolError("invalid_args", f"参数 {p.name}={v!r} 不在允许取值 {p.enum} 中",
                                hint=f"正确签名：{signature_text(spec)}")
            out[p.name] = v
        elif p.required:
            raise ToolError("invalid_args", f"缺少必填参数：{p.name}",
                            hint=f"正确签名：{signature_text(spec)}")
        elif p.default is not None:
            out[p.name] = p.default
        else:
            out[p.name] = None
    return out


def execute_tool(name: str, args, ctx) -> dict:
    """执行工具并把所有异常转成统一契约。"""
    spec = REGISTRY.get(name)
    if spec is None:
        return {
            "ok": False,
            "error": {
                "type": "unknown_tool",
                "message": f"不存在名为 {name!r} 的工具",
                "hint": "可用工具：" + ", ".join(sorted(REGISTRY)),
            },
        }
    try:
        parsed = validate_args(spec, args)
        result = spec.handler(ctx, **parsed)
        if not isinstance(result, dict) or "ok" not in result:
            result = {"ok": True, "data": result}
        result.setdefault("data", {})
        result.setdefault("warnings", [])
        result.setdefault("artifacts", [])
        if "summary" not in result:
            result["summary"] = f"{name} 执行成功"
        return result
    except ToolError as e:
        return {"ok": False, "error": e.to_dict()}
    except FileNotFoundError as e:
        return {"ok": False, "error": {"type": "file_not_found", "message": str(e),
                                       "hint": "先用 list_files 查看工作目录里有哪些文件"}}
    except (KeyboardInterrupt, SystemExit):
        raise
    except Exception as e:  # noqa: BLE001
        msg = str(e) or type(e).__name__
        return {"ok": False, "error": {"type": "computation_error", "message": f"{type(e).__name__}: {msg}",
                                       "hint": "检查列名、数据类型、样本量是否满足该方法要求"}}


def tools_prompt_text() -> str:
    """生成给模型看的工具契约说明。"""
    blocks = []
    for spec in REGISTRY.values():
        blocks.append(f"### {spec.name}\n{spec.description}\n签名：`{signature_text(spec)}`"
                      + (f"\n返回：{spec.output}" if spec.output else ""))
    return "\n\n".join(blocks)


# 导入即注册
from . import data_tools  # noqa: E402,F401
from . import econometrics  # noqa: E402,F401
from . import earnings_management  # noqa: E402,F401
from . import new_question_tools  # noqa: E402,F401
from . import asset_pricing  # noqa: E402,F401
from . import timeseries  # noqa: E402,F401
from . import causal  # noqa: E402,F401
from . import text_tool  # noqa: E402,F401
from . import python_tool  # noqa: E402,F401
from . import knowledge_tool  # noqa: E402,F401
