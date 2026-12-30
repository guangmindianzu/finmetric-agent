# -*- coding: utf-8 -*-
"""文本资料读取工具：读取论文证据卡、数据说明等文本文件，可按关键词检索段落。"""
import os
import re

from ..utils import resolve_input_path, safe_relpath, truncate
from . import Param, ToolError, ToolSpec, register


def _read_text(ctx, path, query=None, max_chars=6000, start=0):
    abs_path = resolve_input_path(path, ctx.workspace)
    if os.path.isdir(abs_path):
        raise ToolError("invalid_args", f"{path} 是目录，请用 list_files")
    raw = None
    for enc in ("utf-8-sig", "utf-8", "gbk", "latin1"):
        try:
            with open(abs_path, encoding=enc) as f:
                raw = f.read()
            break
        except UnicodeDecodeError:
            continue
    if raw is None:
        raise ToolError("data_error", f"无法解码文本文件：{path}")
    rel = safe_relpath(abs_path, ctx.workspace)
    max_chars = max(500, min(int(max_chars or 6000), 20000))
    if query:
        terms = [t for t in re.split(r"[\s,，;；]+", str(query).strip()) if t]
        lines = raw.splitlines()
        hits = []
        for i, line in enumerate(lines, start=1):
            low = line.lower()
            if any(t.lower() in low for t in terms):
                hits.append({"line_no": i, "text": truncate(line.strip(), 600)})
            if len(hits) >= 40:
                break
        data = {"path": rel, "query": query, "total_chars": len(raw), "total_lines": len(lines),
                "matches": hits, "n_matches": len(hits)}
        summary = f"在 {rel} 中检索 {terms}：命中 {len(hits)} 行（全文 {len(raw)} 字 / {len(lines)} 行）"
        return {"ok": True, "data": data, "summary": summary, "warnings": []}
    start = max(0, int(start or 0))
    content = raw[start:start + max_chars]
    data = {"path": rel, "total_chars": len(raw), "start": start, "returned_chars": len(content),
            "truncated": bool(start + max_chars < len(raw)), "content": content}
    summary = f"读取 {rel}：{start}–{start + len(content)} / {len(raw)} 字符" + ("（已截断，可继续 start）" if data["truncated"] else "")
    return {"ok": True, "data": data, "summary": summary, "warnings": []}


register(ToolSpec(
    name="read_text",
    description="读取工作目录中的文本资料（md/txt/csv 等）；可用 query 按关键词检索命中行（适合查阅论文证据卡、数据说明），或用 start/max_chars 分段读取。",
    params=[
        Param("path", "string", "文本文件路径", required=True),
        Param("query", "string", "关键词（空格分隔多个，任一命中即返回该行与行号；可选）"),
        Param("max_chars", "integer", "未提供 query 时最多返回字符数（默认 6000）", default=6000),
        Param("start", "integer", "未提供 query 时的起始字符偏移", default=0),
    ],
    handler=_read_text,
    tags=["data"],
    output="{path,total_chars,total_lines,matches:[{line_no,text}]} 或 {content,start,returned_chars,truncated}",
))
